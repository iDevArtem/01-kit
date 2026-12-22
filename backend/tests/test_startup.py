import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from test_operations import environment

from migrations import runner
from product import startup
from product.runtime import server_settings
from zeroone_delivery.storage import local


@pytest.fixture
def cfg(reference_profiles):
    return server_settings(environment())


@pytest.mark.asyncio
async def test_first_deploy_race_worker_and_redeploy(db, cfg, monkeypatch):
    calls = []
    old = runner.v002_collaboration.backfill

    async def backfill(*args):
        calls.append(1)
        await asyncio.sleep(0.1)
        return await old(*args)

    monkeypatch.setattr(runner.v002_collaboration, "backfill", backfill)
    worker = asyncio.create_task(startup.prepare(db, cfg, worker=True))
    await asyncio.sleep(0.05)
    assert not await db.list_collection_names()
    await asyncio.gather(worker, startup.prepare(db, cfg), startup.prepare(db, cfg))
    assert await runner.ready(db)
    states = await db.schema_migrations.find().sort("version").to_list()
    assert len(states) == runner.VERSION and "startup" not in states[0]
    await db.users.insert_one({"_id": "existing", "username_key": "existing"})
    await startup.prepare(db, cfg)
    assert await db.users.find_one({"_id": "existing"})
    assert calls == [1]
    assert states == await db.schema_migrations.find().sort("version").to_list()


@pytest.mark.asyncio
async def test_startup_checks_lease_expiry_and_review_before_upgrade(db, cfg, monkeypatch):
    with monkeypatch.context() as previous:
        previous.setattr(runner, "STEPS", runner.STEPS[:4])
        await runner.migrate(db)
    with monkeypatch.context() as blocked:
        blocked.setattr(runner, "AUTOMATIC", runner.AUTOMATIC - {runner.v005_jobs})
        with pytest.raises(RuntimeError, match="approval"):
            await startup.prepare(db, cfg)
    assert not await db.schema_migrations.find_one({"_id": "jobs"})
    owner = await startup.claim(db)
    assert owner
    with monkeypatch.context() as short:
        short.setattr(startup, "WAIT_SECONDS", 0)
        for worker in (True, False):
            with pytest.raises(RuntimeError, match="timed out"):
                await startup.prepare(db, cfg, worker=worker)
    await db.schema_migrations.update_one(
        {"startup.owner": owner}, {"$set": {"startup.until": datetime.now(UTC) - timedelta(minutes=1)}}
    )
    await startup.prepare(db, cfg)
    assert await runner.ready(db)


@pytest.mark.asyncio
async def test_unknown_history_and_data_never_adopted(db, cfg):
    await db.users.insert_one({"_id": "existing"})
    with pytest.raises(RuntimeError, match="untracked"):
        await startup.prepare(db, cfg)
    assert not await db.schema_migrations.find_one({})
    await db.schema_migrations.insert_one({"_id": "restore_in_progress"})
    for worker in (True, False):
        with pytest.raises(RuntimeError, match="history"):
            await startup.prepare(db, cfg, worker=worker)
    assert await db.schema_migrations.count_documents({}) == 1


@pytest.mark.asyncio
async def test_missing_indexes_and_conflicts(db, cfg):
    await startup.prepare(db, cfg)
    await db.sessions.drop_index("token_digest_1")
    await db.workers.drop()
    await startup.prepare(db, cfg)
    assert await runner.ready(db)
    await db.sessions.drop_index("user_id_1")
    await db.sessions.create_index("user_id", unique=True)
    with pytest.raises(RuntimeError, match="indexes"):
        await startup.prepare(db, cfg)
    assert (await db.sessions.index_information())["user_id_1"]["unique"]


@pytest.mark.asyncio
async def test_no_new_expiry_for_existing_records(db, cfg):
    await startup.prepare(db, cfg)
    await db.sessions.drop_index("expires_at_1")
    await db.sessions.insert_one({"expires_at": datetime.now(UTC)})
    with pytest.raises(RuntimeError, match="TTL"):
        await startup.prepare(db, cfg)
    assert "expires_at_1" not in await db.sessions.index_information()


@pytest.mark.asyncio
async def test_pending_step_cannot_enable_expiration_on_existing_data(db, cfg, monkeypatch):
    with monkeypatch.context() as previous:
        previous.setattr(runner, "STEPS", runner.STEPS[:1])
        await runner.migrate(db)
    await db.invitations.insert_one({"expires_at": datetime.now(UTC)})
    with pytest.raises(RuntimeError, match="TTL"):
        await startup.prepare(db, cfg)
    assert not await db.schema_migrations.find_one({"_id": "collaboration"})
    assert await db.invitations.count_documents({}) == 1


@pytest.mark.asyncio
async def test_blank_mount_only_for_initial_schema(db, reference_profiles, tmp_path, monkeypatch):
    identity = uuid4().hex
    cfg = server_settings(environment() | {"KIT_PROFILE": "team", "KIT_OBJECT_VOLUME_ID": identity})
    root = tmp_path / "objects"
    root.mkdir()
    cfg = cfg.model_copy(update={"object_folder": root})
    mount = tmp_path / "mountinfo"
    mount.write_text(f"20 1 0:10 / {root} rw - ext4 /dev/test rw\n")
    monkeypatch.setattr(local, "MOUNTINFO", mount)
    foreign = root / "unknown"
    foreign.touch()
    with pytest.raises(OSError, match="identity"):
        await startup.prepare(db, cfg)
    marker = root / ".kit-volume"
    assert not marker.exists()
    foreign.unlink()
    await startup.prepare(db, cfg)
    assert marker.read_text().strip() == identity
    await startup.prepare(db, cfg, worker=True)
    marker.unlink()
    with pytest.raises(OSError, match="identity"):
        await startup.prepare(db, cfg)
    assert not marker.exists()


def test_mount_requires_matching_service_and_database(reference_profiles, tmp_path, monkeypatch):
    monkeypatch.setattr(startup, "CLIENT", tmp_path)
    env = environment() | {"KIT_MONGO_HOST": "demo-mongo"}
    with pytest.raises(ValueError, match="single"):
        startup.connection_uri(env, False)
    del env["KIT_MONGO_URI"]
    (tmp_path / "identity").write_text("demo_app demo-mongo")
    (tmp_path / "api").write_text("a" * 64)
    assert "kit_api:" in startup.connection_uri(env, False)
    with pytest.raises(FileNotFoundError):
        startup.connection_uri(env, True)
    with pytest.raises(ValueError, match="volume"):
        startup.connection_uri(env | {"KIT_DATABASE": "other"}, False)
