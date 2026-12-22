import secrets
import socket
import time
from contextlib import nullcontext
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from conftest import browser, credentials, register
from cryptography.fernet import Fernet, InvalidToken
from pydantic import ValidationError
from test_files import info, reserve, upload
from test_teams import state

from product import backup, operations, runtime
from product.config import PRODUCT
from product.runtime import server_settings, trusted_proxy
from product.worker import Worker
from zeroone_delivery.storage import open_storage, require_binding
from zeroone_delivery.storage.local import LocalStorage


def environment():
    return {
        "KIT_ORIGIN": "https://demo.invalid",
        "KIT_DATABASE": "demo_app",
        "KIT_MONGO_URI": "mongodb://worker:fixture@mongo.invalid:27017/?replicaSet=rs0&tls=true",
        "KIT_SESSION_SECRET": secrets.token_urlsafe(48),
        "KIT_FACTOR_KEYS": secrets.token_urlsafe(48),
        "KIT_SMTP_HOST": "mail.invalid",
        "KIT_SMTP_USER": "test",
        "KIT_SMTP_PASSWORD": secrets.token_urlsafe(32),
        "KIT_SMTP_FROM": "sender@example.org",
        "KIT_PROFILE": "minimal",
    }


def test_container_is_explicit_and_fail_closed(reference_profiles):
    env = environment()
    cfg = server_settings(env)
    assert cfg.cookie_name.startswith("__Secure-") and cfg.registration == "closed"
    assert not cfg.smtp and cfg.account_smtp and not cfg.s3
    for k in ("KIT_SESSION_SECRET", "KIT_SMTP_PASSWORD", "KIT_MONGO_URI", "KIT_FACTOR_KEYS"):
        assert env[k] not in repr(cfg)
    for invalid in [
        {"KIT_ORIGIN": "http://127.0.0.1:3260"},
        {"KIT_MONGO_URI": env["KIT_MONGO_URI"].replace("tls=true", "tls=false")},
        {"KIT_MONGO_URI": env["KIT_MONGO_URI"] + "&tlsInsecure=true"},
        {"KIT_MONGO_URI": env["KIT_MONGO_URI"] + "&tls=false"},
        {"KIT_DATABASE": "kit_development"},
        {"KIT_DATABASE": "admin"},
        {"KIT_FACTOR_KEYS": "short"},
        {"KIT_SESSION_SECRET": ""},
    ]:
        with pytest.raises(ValidationError):
            server_settings(env | invalid)
    assert trusted_proxy("172.30.1.2") == "172.30.1.2/32"
    for bad in ["*", "0.0.0.0/0", "8.8.8.8"]:
        with pytest.raises(ValueError):
            trusted_proxy(bad)


def proxy_records(*addresses):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in addresses]


def test_api_discovers_one_proxy_before_starting(monkeypatch, reference_profiles):
    monkeypatch.setattr(runtime.os, "environ", environment())
    monkeypatch.setattr(runtime.os, "umask", Mock())
    monkeypatch.setattr("sys.argv", ["runtime", "api"])
    lookup = Mock(return_value=proxy_records("10.2.3.4", "10.2.3.4"))
    connect = Mock(side_effect=[ConnectionRefusedError(), nullcontext()])
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(socket, "create_connection", connect)
    startup, run = AsyncMock(), Mock()
    monkeypatch.setattr(runtime, "startup", startup)
    monkeypatch.setattr(runtime.uvicorn, "run", run)

    runtime.main()
    lookup.assert_called_once_with("coolify-proxy.", None, socket.AF_INET, socket.SOCK_STREAM)
    assert [call.args[0] for call in connect.call_args_list] == [("10.2.3.4", 443), ("10.2.3.4", 80)]
    assert run.call_args.kwargs["forwarded_allow_ips"] == "10.2.3.4/32"
    assert run.call_args.kwargs["proxy_headers"] is True

    lookup.side_effect = socket.gaierror("internal error")
    with pytest.raises(SystemExit, match="Cannot resolve coolify-proxy") as error:
        runtime.main()
    assert "internal error" not in str(error.value)
    startup.assert_awaited_once()
    run.assert_called_once()


@pytest.mark.parametrize(
    "addresses",
    [
        (),
        ("10.0.0.1", "10.0.0.2"),
        ("10.0.0.1", "8.8.8.8"),
        ("8.8.8.8",),
        ("127.0.0.1",),
        ("169.254.169.254",),
        ("0.0.0.0",),
        ("192.0.2.1",),
    ],
)
def test_discovery_rejects_unsafe_results(monkeypatch, addresses):
    monkeypatch.setattr(socket, "getaddrinfo", Mock(return_value=proxy_records(*addresses)))
    connect = Mock()
    monkeypatch.setattr(socket, "create_connection", connect)
    with pytest.raises(runtime.ConfigurationError, match="coolify-proxy"):
        trusted_proxy()
    connect.assert_not_called()


def test_proxy_override_never_falls_back_to_dns(monkeypatch):
    lookup = Mock(return_value=proxy_records("172.18.0.3"))
    connect = Mock(side_effect=TimeoutError())
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(socket, "create_connection", connect)
    assert trusted_proxy("192.168.3.0/28") == "192.168.3.0/28"
    for invalid in ("", "*", "8.8.8.8", "invalid-value"):
        with pytest.raises(runtime.ConfigurationError, match="KIT_PROXY_NETWORK") as error:
            trusted_proxy(invalid)
        assert "invalid-value" not in str(error.value)
    lookup.assert_not_called()
    connect.assert_not_called()
    with pytest.raises(runtime.ConfigurationError, match="Cannot reach coolify-proxy"):
        trusted_proxy()


@pytest.mark.parametrize(
    "name",
    [
        "KIT_DATABASE",
        "KIT_ORIGIN",
        "KIT_MONGO_URI",
        "KIT_SESSION_SECRET",
        "KIT_FACTOR_KEYS",
        "KIT_SMTP_PASSWORD",
        "KIT_OBJECT_VOLUME_ID",
    ],
)
def test_missing_runtime_setting_names_only(monkeypatch, reference_profiles, name):
    env = environment()
    if name == "KIT_OBJECT_VOLUME_ID":
        env["KIT_PROFILE"] = "team"
    env.pop(name, None)
    monkeypatch.setattr(runtime.os, "environ", env)
    monkeypatch.setattr(runtime.os, "umask", Mock())
    monkeypatch.setattr("sys.argv", ["runtime", "worker"])
    with pytest.raises(SystemExit) as error:
        runtime.main()
    assert name in str(error.value)
    assert not any(value in str(error.value) for value in env.values())


def test_server_requires_explicit_id_only_for_enabled_local_objects(reference_profiles):
    env = environment() | {"KIT_PROFILE": "standard", "KIT_STORAGE_DRIVER": "local"}
    with pytest.raises(ValueError):
        server_settings(env)
    with pytest.raises(ValueError):
        server_settings(env | {"KIT_OBJECT_VOLUME_ID": "unverified"})
    cfg = server_settings(env | {"KIT_OBJECT_VOLUME_ID": uuid4().hex})
    assert cfg.object_volume_id
    assert not server_settings(environment()).object_volume_id
    remote = server_settings(
        env
        | {
            "KIT_STORAGE_DRIVER": "s3",
            "KIT_S3_ENDPOINT": "https://storage.invalid",
            "KIT_S3_ACCESS_KEY_ID": "test",
            "KIT_S3_SECRET_ACCESS_KEY": "fixture",
            "KIT_S3_BUCKET": "private",
        }
    )
    assert remote.s3 and not remote.object_volume_id


@pytest.mark.asyncio
async def test_volume_checks_for_objects_and_backups(tmp_path, monkeypatch, reference_profiles):
    from zeroone_delivery.storage import local

    identity = uuid4().hex
    root = tmp_path / "objects"
    cfg = server_settings(
        environment()
        | {
            "KIT_PROFILE": "standard",
            "KIT_STORAGE_DRIVER": "local",
            "KIT_OBJECT_VOLUME_ID": identity,
        }
    ).model_copy(update={"object_folder": root})
    mounts = tmp_path / "mountinfo"
    monkeypatch.setattr(local, "MOUNTINFO", mounts, raising=False)
    mounts.write_text("")
    with pytest.raises(OSError):
        open_storage(cfg)
    assert not root.exists()
    root.mkdir()
    marker = root / ".kit-volume"
    marker.write_text(identity)
    with pytest.raises(OSError):
        open_storage(cfg)

    def mount(path, kind="ext4"):
        return f"20 1 0:10 / {path} rw - {kind} volume rw\n"

    mounts.write_text(mount(root, "tmpfs"))
    with pytest.raises(OSError):
        open_storage(cfg)
    mounts.write_text(mount(root))
    api = open_storage(cfg)
    worker = open_storage(cfg)
    ref = await api.put(b"shared", owner_id="fixture", mime="text/plain")
    assert await worker.get(ref) == b"shared"
    marker.write_text(uuid4().hex)
    with pytest.raises(OSError):
        await worker.delete(ref)
    with pytest.raises(OSError):
        await api.check()
    marker.write_text(identity + "\n")
    assert await api.get(ref) == b"shared"
    folder = tmp_path / "backups"
    folder.mkdir()
    monkeypatch.setenv("KIT_BACKUP_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("KIT_BACKUP_VOLUME_ID", uuid4().hex)
    with pytest.raises(OSError):
        await operations.operate("backup", None, cfg, folder)
    assert not list(folder.iterdir())


def newdb(db):
    return db.client["test_" + uuid4().hex]


def newstore(root):
    folder = root / uuid4().hex
    folder.mkdir()
    return LocalStorage(folder)


@pytest.mark.asyncio
async def test_encrypted_snapshot_recovery_and_monitor(app, db, tmp_path):
    cfg = app.state.settings
    folder = tmp_path / "backups"
    cipher = Fernet(Fernet.generate_key())
    driver = app.state.storage
    slug = PRODUCT["slug"]
    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        first = await upload(c, info(wid, b"private snapshot"), b"private snapshot")
        await upload(c, info(wid, b"version two", fileId=first["fileId"], baseVersion=1), b"version two")
    worker = Worker(db, cfg, driver)
    await worker.pulse()
    assert not (await operations.monitor(db, cfg, folder, cipher))["ok"]
    path = await backup.export(db, driver, folder, cipher, slug, keys=cfg)
    data = path.read_bytes()
    assert b"private snapshot" not in data and b"Test_User" not in data
    assert operations.freshness(folder, cipher, time.time()) == (True, True, False)
    restored = newdb(db)
    store = newstore(tmp_path)
    counts = await backup.restore(restored, store, path, cipher, slug, keys=cfg)
    assert counts["#objects"] == 2 and counts["file_versions"] == 2
    assert await restored.sessions.count_documents({}) == 0
    assert await restored.jobs.count_documents({"state": "uncertain"}) == 2
    assert {f.read_bytes() for f in store.root.iterdir() if f.name != ".kit-volume"} == {
        b"private snapshot",
        b"version two",
    }
    assert "storage_bindings" not in counts and store.target != driver.target
    await require_binding(restored, store)
    with pytest.raises(OSError, match="storage"):
        await require_binding(restored, driver)
    with pytest.raises(OSError, match="storage"):
        await backup.export(db, store, folder, cipher, slug, keys=cfg)
    operations.attest(path, cipher)
    report = await operations.monitor(db, cfg, folder, cipher)
    assert report["ok"] and report["worker"] and report["queue"]["queued"] >= 2
    assert operations.freshness(folder, cipher, time.time() + 8 * 86400) == (False, True, False)
    with pytest.raises(ValueError, match="empty"):
        await backup.restore(db, store, path, cipher, slug, keys=cfg)
    with pytest.raises(ValueError, match="Wrong product"):
        await backup.restore(newdb(db), store, path, cipher, "wrong", keys=cfg)
    with pytest.raises(InvalidToken):
        await backup.restore(newdb(db), store, path, Fernet(Fernet.generate_key()), slug, keys=cfg)
    lines = data.splitlines(keepends=True)
    for bad in [lines[:-1], [lines[0], lines[2], lines[1], *lines[3:]], [*lines, lines[-1]]]:
        damaged = tmp_path / "broken"
        damaged.write_bytes(b"".join(bad))
        target, objects = newdb(db), newstore(tmp_path)
        with pytest.raises(ValueError):
            await backup.restore(target, objects, damaged, cipher, slug, keys=cfg)
        assert not await target.list_collection_names()
        assert not list(objects.root.iterdir())
    await db.jobs.update_one({}, {"$set": {"state": "failed"}})
    assert not (await operations.monitor(db, cfg, folder, cipher))["ok"]
    await db.files.update_one({}, {"$inc": {"number": 1}})
    with pytest.raises(ValueError, match="Version totals"):
        await backup.export(db, driver, folder, cipher, slug, keys=cfg)
    assert operations.archives(folder) == [path]


@pytest.mark.asyncio
async def test_different_volume_heartbeat_is_not_healthy(app, db, tmp_path):
    cfg = app.state.settings
    worker = Worker(db, cfg, app.state.storage)
    await worker.pulse()
    await db.workers.update_one({"_id": worker.id}, {"$set": {"object_volume_id": uuid4().hex}})
    async with browser(app) as client:
        assert (await client.get("/health/worker")).status_code == 503
        assert not (await operations.monitor(db, cfg, tmp_path, None))["worker"]
        await worker.pulse()
        assert (await client.get("/health/worker")).is_success


@pytest.mark.asyncio
async def test_latest_snapshot_integrity_is_independent_of_prior_drill(app, db, tmp_path):
    cfg = app.state.settings
    await Worker(db, cfg, app.state.storage).pulse()
    folder = tmp_path / "backups"
    cipher = Fernet(Fernet.generate_key())
    previous = await backup.export(db, app.state.storage, folder, cipher, PRODUCT["slug"])
    operations.attest(previous, cipher)
    newest = folder / "z-latest.kit"
    data = previous.read_bytes()
    newest.write_bytes(data)
    assert (await operations.monitor(db, cfg, folder, cipher))["ok"]
    for damaged in (data.splitlines(keepends=True)[0], data + b"x", data[:-9], b"invalid"):
        newest.write_bytes(damaged)
        report = await operations.monitor(db, cfg, folder, cipher)
        assert not report["ok"]
        assert not report["backupIntact"] and report["restoreVerified"]
    newest.write_bytes(data.splitlines(keepends=True)[0])
    assert (await operations.monitor(db, cfg, folder, cipher))["backupFresh"]
    newest.write_bytes(data)
    previous.with_suffix(".verified").write_bytes(b"broken")
    report = await operations.monitor(db, cfg, folder, cipher)
    assert report["backupIntact"] and report["backupFresh"]
    assert not report["restoreVerified"] and not report["ok"]


@pytest.mark.asyncio
async def test_account_mail_uses_explicit_smtp_for_server(app, monkeypatch, reference_profiles):
    from unittest.mock import Mock

    from zeroone_delivery.core import smtp

    transport = Mock()
    monkeypatch.setattr(smtp.smtplib, "SMTP_SSL", Mock(return_value=transport))
    service = app.state.accounts.mail
    service.smtp = server_settings(environment()).account_smtp
    async with browser(app) as c:
        account = credentials()
        await register(c, account)
        assert not (await c.get("/api/security")).json()["localMail"]
        r = await c.post(
            "/api/security/email/start",
            json={"password": account["password"], "address": "receiver@example.org"},
        )
        assert r.is_success
        msg = transport.send_message.call_args.args[0]
        assert msg["To"] == "receiver@example.org" and msg["Subject"] == PRODUCT["name"]


@pytest.mark.asyncio
async def test_backup_includes_avatar_thumbnail_and_tolerates_detach(app, db, tmp_path):
    from io import BytesIO

    from PIL import Image

    driver = app.state.storage
    cipher = Fernet(Fernet.generate_key())
    folder = tmp_path / "copies"
    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        buffer = BytesIO()
        Image.new("RGB", (510, 380), "red").save(buffer, "PNG")
        raw = buffer.getvalue()
        await upload(c, info(wid, raw, name="me.png", mime="image/png", avatar=True), raw)
        path = await backup.export(db, driver, folder, cipher, "demo", keys=app.state.settings)
        counts = await backup.restore(
            newdb(db), newstore(tmp_path), path, cipher, "demo", keys=app.state.settings
        )
        assert counts["#objects"] == 2
        assert (await c.post("/api/avatar", json={"versionId": None})).is_success
        await backup.export(db, driver, folder, cipher, "demo", keys=app.state.settings)
        await db.files.delete_one({})
        with pytest.raises(ValueError, match="Missing parent"):
            await backup.export(db, driver, folder, cipher, "demo", keys=app.state.settings)


@pytest.mark.asyncio
async def test_restore_does_not_retain_unbacked_reservations(app, db, tmp_path):
    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        ticket = await reserve(c, info(wid, b"pending"))
    cipher = Fernet(Fernet.generate_key())
    path = await backup.export(
        db, app.state.storage, tmp_path, cipher, "sample", keys=app.state.settings
    )
    target = newdb(db)
    await backup.restore(target, newstore(tmp_path), path, cipher, "sample", keys=app.state.settings)
    assert (await target.workspaces.find_one({"_id": wid}))["reserved"] == 0
    assert (await target.uploads.find_one({"_id": ticket}))["state"] == "cancelled"
    assert (await db.workspaces.find_one({"_id": wid}))["reserved"] == 7


@pytest.mark.asyncio
async def test_restore_rejects_used_storage_and_blocks_partial_import(app, db, tmp_path, monkeypatch):
    from migrations.runner import migrate, ready

    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        await upload(c, info(wid, b"stable"), b"stable")
    cipher = Fernet(Fernet.generate_key())
    path = await backup.export(
        db, app.state.storage, tmp_path, cipher, "sample", keys=app.state.settings
    )
    occupied = newstore(tmp_path)
    ref = await occupied.put(b"unrelated", owner_id="other", mime="text/plain")
    target = newdb(db)
    with pytest.raises(ValueError, match="empty"):
        await backup.restore(target, occupied, path, cipher, "sample", keys=app.state.settings)
    assert await occupied.get(ref) == b"unrelated"
    with pytest.raises(ValueError, match="storage"):
        await backup.restore(target, None, path, cipher, "sample", keys=app.state.settings)
    assert not await target.list_collection_names()
    empty = newstore(tmp_path)

    async def interrupted(*args):
        raise OSError("disk full")

    monkeypatch.setattr(empty, "put_version", interrupted)
    with pytest.raises(OSError):
        await backup.restore(target, empty, path, cipher, "sample", keys=app.state.settings)
    assert not await ready(target)
    with pytest.raises(RuntimeError):
        await migrate(target)


@pytest.mark.asyncio
async def test_restore_checks_original_account_and_connection_keys_before_writing(app, db, tmp_path):
    from pydantic import SecretStr
    from test_bots import CFG

    from zeroone_delivery.identity import factors
    from zeroone_delivery.integrations import bots

    cipher = Fernet(Fernet.generate_key())
    cfg = app.state.settings.model_copy(update={"connections": CFG})
    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
    token = factors.cipher(cfg).encrypt(b"JBSWY3DPEHPK3PXP")
    await db.users.update_one({}, {"$set": {"totp": token}})
    row = {"_id": uuid4().hex, "workspace_id": wid, "bot": "42", "channel": "11", "revision": 1}
    row["secret"] = bots.seal(CFG, SecretStr("test"), *bots.binding(row)).model_dump()
    await db.connections.insert_one(row)
    path = await backup.export(db, app.state.storage, tmp_path, cipher, "sample", keys=cfg)
    target = newdb(db)
    for change in (
        {"session_secret": SecretStr(secrets.token_urlsafe(48))},
        {"factor_keys": (SecretStr(secrets.token_urlsafe(48)),)},
        {"connections": app.state.settings.connections},
    ):
        with pytest.raises(ValueError, match="key"):
            await backup.restore(
                target, None, path, cipher, "sample", keys=cfg.model_copy(update=change)
            )
        assert not await target.list_collection_names()
    await backup.restore(target, None, path, cipher, "sample", keys=cfg)
    assert bots.decrypt(CFG, await target.connections.find_one({})) == "test"


@pytest.mark.asyncio
async def test_legacy_archive_and_missing_proof_are_distinguished(app, db, tmp_path):
    from bson import BSON

    from migrations.runner import ready

    async with browser(app) as c:
        await register(c, credentials())
    cipher = Fernet(Fernet.generate_key())
    original = await backup.export(db, None, tmp_path, cipher, "demo", keys=app.state.settings)
    records = original.read_bytes().splitlines(keepends=True)
    header = BSON(cipher.decrypt(records[0].strip())).decode()
    header.pop("session_proof")
    path = tmp_path / "variant.kit"

    def rewrite():
        path.write_bytes(cipher.encrypt(BSON.encode(header)) + b"\n" + b"".join(records[1:]))

    target = newdb(db)
    rewrite()
    with pytest.raises(ValueError, match="session key"):
        await backup.restore(target, None, path, cipher, "demo", keys=app.state.settings)
    header["schema"] = 4
    rewrite()
    with pytest.raises(ValueError, match="history"):
        await backup.restore(target, None, path, cipher, "demo")
    assert not await target.list_collection_names()
    header["history"].pop("jobs")
    rewrite()
    await backup.restore(target, None, path, cipher, "demo", keys=app.state.settings)
    assert await ready(target)
    assert await target.users.count_documents({}) == 1


@pytest.mark.asyncio
async def test_local_core_backup_keeps_existing_keys_without_enabling_auth(
    app, db, tmp_path, monkeypatch
):
    from zeroone_delivery.core.features import features

    async with browser(app) as c:
        await register(c, credentials())
    local = tmp_path / "local"
    local.mkdir()
    folder = local / "backups"
    monkeypatch.setenv("KIT_BACKUP_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("KIT_SESSION_SECRET", secrets.token_urlsafe(48))
    cfg = app.state.settings.model_copy(
        update={"modules": features({"profile": "core"}), "session_secret": None}
    )
    with pytest.raises(ValueError, match="session key"):
        await operations.operate("backup", db, cfg, folder, local=True)
    (local / "session.key").write_text(app.state.settings.session_secret.get_secret_value())
    await operations.operate("backup", db, cfg, folder, local=True)
    path = operations.selected(folder)
    cipher = operations.key(folder)
    with pytest.raises(ValueError, match="session key"):
        await backup.restore(
            newdb(db), None, path, cipher, PRODUCT["slug"], keys=operations.recovery_keys()
        )
    counts = await backup.restore(
        newdb(db), None, path, cipher, PRODUCT["slug"], keys=operations.recovery_keys(local)
    )
    assert counts["users"] == 1


@pytest.mark.asyncio
async def test_server_restore_requires_explicit_archive_and_fresh_destination(
    app, db, tmp_path, monkeypatch, reference_profiles
):
    from zeroone_delivery.storage import local

    identity = uuid4().hex
    folder = tmp_path / "copies"
    folder.mkdir()
    (folder / ".kit-volume").write_text(identity)
    mounts = tmp_path / "mountinfo"
    mounts.write_text(f"20 1 0:10 / {folder} rw - ext4 volume rw\\n")
    monkeypatch.setattr(local, "MOUNTINFO", mounts)
    monkeypatch.setenv("KIT_BACKUP_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("KIT_BACKUP_VOLUME_ID", identity)
    name = "restore_" + uuid4().hex
    cfg = server_settings(environment() | {"KIT_DATABASE": name})
    target = db.client[name]
    await operations.operate("backup", db, cfg, folder)
    path = operations.selected(folder)
    monkeypatch.delenv("KIT_ARCHIVE", raising=False)
    monkeypatch.delenv("KIT_RESTORE_DATABASE", raising=False)
    with pytest.raises(ValueError, match="Explicit"):
        await operations.operate("restore", target, cfg, folder)
    monkeypatch.setenv("KIT_ARCHIVE", path.name)
    monkeypatch.setenv("KIT_RESTORE_DATABASE", "restore_other")
    with pytest.raises(ValueError, match="Explicit"):
        await operations.operate("restore", target, cfg, folder)
    assert not await target.list_collection_names()
    assert not path.with_suffix(".verified").exists()
    monkeypatch.setenv("KIT_RESTORE_DATABASE", name)
    await operations.operate("restore", target, cfg, folder)
    assert operations.freshness(folder, operations.key(folder), time.time()) == (True, True, True)
    with pytest.raises(ValueError, match="empty"):
        await operations.operate("restore", target, cfg, folder)


@pytest.mark.asyncio
async def test_other_storage_cannot_claim_or_acknowledge_deletion(app, db, tmp_path):
    from product.api import build_api
    from zeroone_delivery.jobs.queue import enqueue

    cfg, primary = app.state.settings, app.state.storage
    ref = await primary.put(b"owned", owner_id="workspace", mime="text/plain")
    await db.files.insert_one({"_id": "file", "deleted_at": True})
    await db.file_versions.insert_one(
        {"file_id": "file", "number": 1, "original": ref.model_dump(), "preview": None}
    )
    await enqueue(db, None, "delete", "file")
    other = newstore(tmp_path)
    (other.root / ".kit-volume").write_text(uuid4().hex)
    wrong = cfg.model_copy(update={"object_folder": other.root})
    valid = Worker(db, cfg, primary)
    await valid.pulse()
    stale = Worker(db, wrong, other)
    with pytest.raises(OSError, match="storage"):
        await stale.once()
    with pytest.raises(OSError, match="storage"):
        await stale.pulse()
    assert not await db.workers.find_one({"_id": stale.id})
    assert (await db.jobs.find_one({"kind": "delete"}))["attempts"] == 0
    assert await primary.get(ref) == b"owned"
    assert not (await operations.monitor(db, wrong, tmp_path, None))["storage"]
    api = build_api(wrong)
    with pytest.raises(OSError, match="storage"):
        async with api.router.lifespan_context(api):
            pytest.fail("API accepted another storage target")
    assert await valid.once()
    assert (await db.jobs.find_one({"kind": "delete"}))["state"] == "done"
    with pytest.raises(FileNotFoundError):
        await primary.get(ref)


@pytest.mark.asyncio
async def test_backup_accounts_require_key_even_with_identity_disabled(app, db, tmp_path):
    async with browser(app) as c:
        await register(c, credentials())
    cipher = Fernet(Fernet.generate_key())
    with pytest.raises(ValueError, match="session key"):
        await backup.export(db, None, tmp_path, cipher, "sample")
    assert not operations.archives(tmp_path)


@pytest.mark.asyncio
async def test_legacy_storage_must_match_before_binding_and_cannot_be_replaced(app, db, tmp_path):
    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        await upload(c, info(wid, b"existing"), b"existing")
        cfg = app.state.settings
        wrong = cfg.model_copy(update={"object_folder": tmp_path / "wrong"})
        # Simulate the unbound state immediately after upgrading from v4.
        await db.storage_bindings.delete_one({"_id": "objects"})
        assert (await c.get("/health/ready")).status_code == 503
        assert (await c.get("/api/files")).status_code == 503
        with pytest.raises(FileNotFoundError):
            await operations.provision_storage(db, wrong)
        assert not await db.storage_bindings.find_one({})
        await operations.provision_storage(db, cfg)
        await operations.provision_storage(db, cfg)
        assert (await c.get("/health/ready")).is_success
        assert (await c.get("/api/files")).is_success
        with pytest.raises(OSError, match="storage"):
            await operations.provision_storage(db, wrong)
        await require_binding(db, app.state.storage)


@pytest.mark.asyncio
async def test_server_recovery_uses_archived_modules_even_in_core(
    app, db, tmp_path, monkeypatch, reference_profiles
):
    from pydantic import SecretStr
    from test_bots import CFG, ENV

    from zeroone_delivery.identity import factors
    from zeroone_delivery.integrations import bots

    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
    name = "restore_" + uuid4().hex
    env = environment() | {
        "KIT_PROFILE": "core",
        "KIT_DATABASE": name,
        "KIT_CONNECTION_KEYS": ENV["KIT_CONNECTION_KEYS"],
        "KIT_RESTORE_DATABASE": name,
        "KIT_BACKUP_VOLUME_ID": uuid4().hex,
        "KIT_BACKUP_KEY": Fernet.generate_key().decode(),
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    folder = tmp_path / "copies"
    folder.mkdir()
    (folder / ".kit-volume").write_text(env["KIT_BACKUP_VOLUME_ID"])
    mounts = tmp_path / "mountinfo"
    mounts.write_text(f"20 1 0:10 / {folder} rw - ext4 volume rw\n")
    monkeypatch.setattr("zeroone_delivery.storage.local.MOUNTINFO", mounts)
    cfg = server_settings(env, maintenance=True)
    assert not cfg.session_secret and not cfg.connections.provider_encryption_keys
    target = db.client[name]
    await operations.operate("backup", db, cfg, folder)
    monkeypatch.setenv("KIT_ARCHIVE", operations.selected(folder).name)
    monkeypatch.setenv("KIT_SESSION_SECRET", secrets.token_urlsafe(48))
    with pytest.raises(ValueError, match="session key"):
        await operations.operate("restore", target, cfg, folder)
    assert not await target.list_collection_names()
    monkeypatch.setenv("KIT_SESSION_SECRET", env["KIT_SESSION_SECRET"])
    token = factors.cipher(server_settings(env | {"KIT_PROFILE": "minimal"})).encrypt(
        b"JBSWY3DPEHPK3PXP"
    )
    await db.users.update_one({}, {"$set": {"totp": token}})
    row = {"_id": uuid4().hex, "workspace_id": wid, "bot": "42", "channel": "11", "revision": 1}
    row["secret"] = bots.seal(CFG, SecretStr("test"), *bots.binding(row)).model_dump()
    await db.connections.insert_one(row)
    monkeypatch.delenv("KIT_CONNECTION_KEYS")
    with pytest.raises(ValueError, match="key"):
        await operations.operate("backup", db, cfg, folder)
    assert len(operations.archives(folder)) == 1
    monkeypatch.setenv("KIT_CONNECTION_KEYS", env["KIT_CONNECTION_KEYS"])
    await operations.operate("backup", db, cfg, folder)
    monkeypatch.setenv("KIT_ARCHIVE", operations.archives(folder)[-1].name)
    for variable in ("KIT_FACTOR_KEYS", "KIT_CONNECTION_KEYS"):
        monkeypatch.delenv(variable)
        with pytest.raises(ValueError, match="key"):
            await operations.operate("restore", target, cfg, folder)
        assert not await target.list_collection_names()
        monkeypatch.setenv(variable, env[variable])
    await operations.operate("restore", target, cfg, folder)
    assert bots.decrypt(CFG, await target.connections.find_one({})) == "test"
