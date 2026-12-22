"""Private diagnostics. Print aggregate values only."""

import asyncio
import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from botocore.exceptions import BotoCoreError, ClientError
from bson.errors import BSONError
from cryptography.fernet import Fernet, InvalidToken

from migrations.runner import ready
from product import backup
from product.config import PRODUCT
from product.worker import active_worker
from zeroone_delivery.core.config import RecoveryKeys
from zeroone_delivery.storage import bind_storage, open_storage, require_binding
from zeroone_delivery.storage.local import check_volume


def recovery_keys(local: Path | None = None):
    """Maintenance may need historical secrets even if a module is currently off."""
    if local is None:
        secret = os.environ.get("KIT_SESSION_SECRET")
        raw = os.environ.get("KIT_FACTOR_KEYS")
        factors = raw.split(",") if raw else ()
    else:
        session = local / "session.key"
        factor_file = local / "totp.keys"
        secret = session.read_text().strip() if session.is_file() else None
        factors = factor_file.read_text().splitlines() if factor_file.is_file() else ()
    return RecoveryKeys(
        session_secret=secret,
        factor_keys=factors,
        connections={
            "provider_encryption_keys": json.loads(os.environ.get("KIT_CONNECTION_KEYS", "{}"))
        },
    )


def key(folder, *, create=False):
    if value := os.environ.get("KIT_BACKUP_KEY"):
        return Fernet(value.encode())
    path = folder.parent / "backup.key"
    if create and not path.exists() and not any(folder.glob("*.kit")):
        with path.open("xb") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(Fernet.generate_key())
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise ValueError("Private backup key required")
    return Fernet(path.read_bytes().strip())


def archives(folder):
    return sorted(p for p in folder.glob("*.kit") if p.is_file() and not p.is_symlink())


def selected(folder):
    files = archives(folder)
    requested = os.environ.get("KIT_ARCHIVE")
    if requested:
        files = [p for p in files if p.name == requested]
    if not files:
        raise ValueError("Missing archive")
    return files[-1]


def attest(path, cipher, *, expected=None):
    digest = backup.checksum(path)
    if expected is not None and digest != expected:
        raise ValueError("Archive changed during restore")
    info = {
        "archive": path.name,
        "sha256": digest,
        "checked": int(time.time()),
        "product": PRODUCT["slug"],
    }
    with NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(cipher.encrypt(json.dumps(info).encode()))
    os.replace(out.name, path.with_suffix(".verified"))


def freshness(folder, cipher, now):
    files = archives(folder)
    if not files or cipher is None:
        return False, False, False
    current = intact = False
    try:
        with files[-1].open("rb") as f:
            records = backup.read_records(f, cipher, PRODUCT["slug"])
            current = 0 <= now - next(records)["created"] <= 36 * 3600
            for _ in records:
                pass
            intact = True
    except (ValueError, TypeError, KeyError, OSError, BSONError, InvalidToken, StopIteration):
        pass
    for path in reversed(files):
        marker = path.with_suffix(".verified")
        try:
            if not marker.is_file() or marker.is_symlink():
                continue
            proof = json.loads(cipher.decrypt(marker.read_bytes()))
            if (
                proof["archive"] == path.name
                and proof["product"] == PRODUCT["slug"]
                and 0 <= now - proof["checked"] <= 7 * 86400
                and proof["sha256"] == backup.checksum(path)
            ):
                return current, intact, True
        except (ValueError, TypeError, KeyError, OSError, InvalidToken):
            continue
    return current, intact, False


async def provision_storage(db, cfg):
    """One-time adoption by the migrator only. Check existing versions before pinning."""
    if not cfg.modules.storage:
        return
    driver = open_storage(cfg)
    try:
        if await db.storage_bindings.find_one({"_id": "objects"}):
            await require_binding(db, driver)
            return
        await driver.check()
        async for ref in backup.objects(db):
            ref.verify(await driver.get(ref))
        await bind_storage(db, driver)
    finally:
        await driver.close()


async def monitor(db, cfg, folder, cipher):
    now = datetime.now(UTC)
    active = await active_worker(db, cfg)
    from product.jobs import blocked, enabled_kinds

    jobs = {
        state: await db.jobs.count_documents({"state": state})
        for state in ("failed", "uncertain", "queued", "leased")
    }
    jobs["blocked"] = await db.jobs.count_documents(blocked(enabled_kinds(cfg.modules)))
    late = await db.jobs.count_documents(
        {"state": {"$in": ["queued", "leased"]}, "available_at": {"$lt": now - timedelta(minutes=5)}}
    )
    try:
        fresh, intact, checked = await asyncio.to_thread(freshness, folder, cipher, now.timestamp())
    except OSError:
        fresh = intact = checked = False
    storage = True
    if cfg.modules.storage:
        try:
            driver = open_storage(cfg)
            try:
                await require_binding(db, driver)
                await driver.check()
            finally:
                await driver.close()
        except (OSError, BotoCoreError, ClientError):
            storage = False
    report = {
        "schema": await ready(db),
        "worker": active if cfg.modules.worker else None,
        "storage": storage if cfg.modules.storage else None,
        "queue": jobs,
        "overdue": late,
        "backupFresh": fresh,
        "backupIntact": intact,
        "restoreVerified": checked,
    }
    report["ok"] = bool(
        report["schema"]
        and storage
        and report["worker"] is not False
        and fresh
        and intact
        and checked
        and not (late or jobs["blocked"] or jobs["failed"] or jobs["uncertain"])
    )
    return report


async def operate(action, db, cfg, folder: Path, *, local=False):
    if not local and not os.environ.get("KIT_BACKUP_KEY"):
        raise ValueError("Server backup key required")
    if not local:
        check_volume(folder, os.environ.get("KIT_BACKUP_VOLUME_ID", ""))
    try:
        cipher = key(folder, create=local and action == "backup")
    except FileNotFoundError:
        if action != "monitor":
            raise
        cipher = None
    if action == "restore":
        if (
            local
            or not os.environ.get("KIT_ARCHIVE")
            or not cfg.database.startswith("restore_")
            or db.name != cfg.database
            or os.environ.get("KIT_RESTORE_DATABASE") != cfg.database
            or (cfg.s3 and cfg.s3.s3_prefix != cfg.database)
            or (cfg.object_volume_id and cfg.object_volume_id == os.environ.get("KIT_BACKUP_VOLUME_ID"))
        ):
            raise ValueError("Explicit isolated restore target and archive required")
        path = selected(folder)
        digest = backup.checksum(path)
    elif action == "monitor":
        report = await monitor(db, cfg, folder, cipher)
        print(json.dumps(report))
        if not report["ok"]:
            raise SystemExit(1)
        return
    elif action != "backup":
        raise ValueError("Unknown operation")
    keys = recovery_keys(folder.parent if local else None)
    driver = open_storage(cfg) if cfg.modules.storage else None
    try:
        if action == "restore":
            await backup.restore(db, driver, path, cipher, PRODUCT["slug"], keys=keys)
            attest(path, cipher, expected=digest)
            print("Verified isolated restore", path.name)
            return
        dest = await backup.export(db, driver, folder, cipher, PRODUCT["slug"], keys=keys)
        print("Encrypted snapshot", dest.name)
    finally:
        if driver:
            await driver.close()
