import pytest

from migrations.runner import VERSION, migrate, ready

pytestmark = pytest.mark.asyncio


async def test_ready_rechecks_actual_indexes(db):
    assert not await ready(db)
    assert await migrate(db)
    assert await ready(db)
    assert not await migrate(db)
    await db.sessions.drop_index("token_digest_1")
    assert not await ready(db)
    with pytest.raises(RuntimeError):
        await migrate(db)


@pytest.mark.parametrize("options", [{"unique": True}, {"expireAfterSeconds": 60}])
async def test_unexpected_index_constraints_block_readiness_and_migration(db, options):
    await migrate(db)
    await db.sessions.drop_index("user_id_1")
    await db.sessions.create_index("user_id", **options)
    assert not await ready(db)
    with pytest.raises(RuntimeError, match="indexes"):
        await migrate(db)


async def test_untracked_data_never_adopted(db):
    await db.users.insert_one({"username_key": "existing"})
    with pytest.raises(RuntimeError):
        await migrate(db)
    assert not await ready(db)


async def test_checksum_mismatch_blocks_migration(db):
    await migrate(db)
    await db.schema_migrations.update_one({}, {"$set": {"checksum": "unknown"}})
    with pytest.raises(RuntimeError):
        await migrate(db)
    assert not await ready(db)


@pytest.mark.parametrize("version", [0, VERSION + 1])
async def test_future_migration_blocks_readiness_and_migration(app, db, version):
    from conftest import browser

    from product.worker import Worker

    await db.schema_migrations.insert_one({"_id": "future", "version": version, "checksum": "foreign"})
    assert not await ready(db)
    async with browser(app) as client:
        assert (await client.get("/health/ready")).status_code == 503
    with pytest.raises(RuntimeError, match="history"):
        await migrate(db)
    with pytest.raises(RuntimeError, match="history"):
        await Worker(db, app.state.settings, app.state.storage).once()


async def test_gaps_in_history_cannot_be_filled_by_old_code(db):
    await migrate(db)
    await db.schema_migrations.delete_one({"_id": "collaboration"})
    with pytest.raises(RuntimeError, match="history"):
        await migrate(db)
    assert not await db.schema_migrations.find_one({"_id": "collaboration"})


async def test_v4_upgrade_preserves_existing_jobs_and_fences_old_workers(db, monkeypatch):
    from migrations import runner
    from zeroone_delivery.jobs.queue import enqueue

    with monkeypatch.context() as old:
        old.setattr(runner, "STEPS", runner.STEPS[:4])
        await migrate(db)
        await enqueue(db, None, "cleanup", "pending")
    assert not await ready(db)
    assert await migrate(db)
    assert await ready(db)
    assert (await db.jobs.find_one({}))["state"] == "queued"
    with monkeypatch.context() as old:
        old.setattr(runner, "STEPS", runner.STEPS[:4])
        assert not await runner.compatible_history(db)
        with pytest.raises(RuntimeError):
            await migrate(db)
