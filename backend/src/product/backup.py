"""Authenticated, ordered BSON records. No plaintext dump or automatic restore over live data."""

import hashlib
import hmac
import os
import re
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from bson import BSON
from cryptography.fernet import Fernet

from migrations import v002_collaboration
from migrations.runner import STEPS, VERSION, migrate, ready
from zeroone_delivery.core.config import RecoveryKeys
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.identity import factors
from zeroone_delivery.identity.sessions import derive_key
from zeroone_delivery.integrations import bots
from zeroone_delivery.storage import ObjectRef, bind_storage, require_binding
from zeroone_delivery.storage.uploads import release
from zeroone_delivery.workspaces.access import personal_id

# Never import the source storage binding, sessions or in-flight authentication proofs.
TRANSIENT = {
    "sessions",
    "workers",
    "auth_flows",
    "challenges",
    "signup_codes",
    "rate_limits",
    "storage_bindings",
}
HISTORY = {stamp["_id"]: stamp["checksum"] for stamp, _, _ in STEPS}
# v5 adds a queue index and an environment-specific binding. v4 documents are compatible.
V4_HISTORY = {stamp["_id"]: stamp["checksum"] for stamp, version, _ in STEPS if version <= 4}
LIMIT = 24 * 1024 * 1024


def check(ok, message="Invalid or incomplete backup"):
    if not ok:
        raise ValueError(message)


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def namesafe(name):
    return re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name) and not name.startswith("system.")


def read_records(stream, cipher, product):
    """Stream the same integrity checks for a drill and for the latest backup."""
    archive = None
    counts = Counter()
    i = 0
    while True:
        token = stream.readline(LIMIT)
        check(token.endswith(b"\n"))
        record = BSON(cipher.decrypt(token[:-1])).decode()
        if i == 0:
            archive = record["archive"]
            check(record["kind"] == "header" and record["format"] == 1)
            legacy = record["schema"] == 4
            check(
                record["product"] == product
                and record["schema"] in (4, VERSION)
                and record["history"] == (V4_HISTORY if legacy else HISTORY),
                "Wrong product or migration history",
            )
            has_proof = "session_proof" in record
            check(type(record["created"]) is int)
        elif record["kind"] == "document":
            name = record["table"]
            if name == "users" and not legacy:
                check(has_proof, "Missing session key proof")
            check(namesafe(name) and name not in TRANSIENT and name != "schema_migrations")
            check(isinstance(record["data"], dict))
            counts[name] += 1
        elif record["kind"] == "blob":
            ref = ObjectRef(**record["ref"])
            ref.verify(record["data"])
            record["ref"] = ref
            counts["#objects"] += 1
        else:
            check(record["kind"] == "end" and record["counts"] == dict(counts))
            check(not stream.read(1))
        check(record["archive"] == archive and record["index"] == i)
        yield record
        if record["kind"] == "end":
            return
        i += 1


async def objects(db, session=None):
    counts = Counter()
    orphans = await db.file_versions.aggregate(
        [
            {
                "$lookup": {
                    "from": "files",
                    "localField": "file_id",
                    "foreignField": "_id",
                    "as": "parent",
                }
            },
            {"$match": {"parent": {"$size": 0}}},
            {"$limit": 1},
            {"$project": {"_id": 1}},
        ],
        session=session,
    )
    check(not await orphans.to_list(), "Missing parent file")
    async for row in db.files.find({"deleted_at": None}, session=session):
        wid = row["workspace_id"]
        pid = row.get("project_id")
        check(
            await db.workspaces.find_one({"_id": wid}, {"_id": 1}, session=session), "Missing workspace"
        )
        if pid:
            check(
                await db.projects.find_one(
                    {"_id": pid, "workspace_id": wid}, {"_id": 1}, session=session
                ),
                "Missing project",
            )
        size = number = 0
        async for v in db.file_versions.find({"file_id": row["_id"]}, session=session).sort("number", 1):
            number += 1
            check(number == v["number"], "Broken version chain")
            for field in ("original", "preview"):
                if field == "preview" and not v[field]:
                    continue
                ref = ObjectRef(**v[field])
                check(ref.owner_id == wid, "Object owner mismatch")
                if field == "original":
                    size += ref.size
                yield ref
        check(number == row["number"] and size == row["bytes"], "Version totals mismatch")
        counts[wid] += size
    async for w in db.workspaces.find({}, {"used": 1}, session=session):
        check(counts[w["_id"]] == w.get("used", 0), "Workspace quota mismatch")
    async for user in db.users.find({"avatar_version": {"$ne": None}}, session=session):
        check(
            await db.files.find_one(
                {
                    "_id": user["avatar_file"],
                    "deleted_at": None,
                    "workspace_id": personal_id(user["_id"]),
                },
                session=session,
            )
            and await db.file_versions.find_one(
                {
                    "_id": user["avatar_version"],
                    "file_id": user["avatar_file"],
                    "user_id": user["_id"],
                    "avatar": True,
                },
                session=session,
            ),
            "Missing avatar",
        )


def session_proof(keys, archive):
    check(keys and keys.session_secret, "Original session key required")
    return derive_key(keys.session_secret.get_secret_value(), f"backup:{archive}")


def verify_secrets(keys, vault, table, row):
    try:
        if table == "users" and row.get("totp") is not None:
            check(keys and (keys.factor_keys or keys.session_secret), "TOTP keys required")
            vault = vault or factors.cipher(keys)
            factors.decrypted(vault, row["totp"])
        if table == "connections" and "secret" in row:
            check(keys, "Connection keys required")
            bots.decrypt(keys.connections, row)
    except Problem:
        raise ValueError("Wrong TOTP or connection key") from None
    return vault


def preflight(stream, cipher, product, storage, keys):
    records = read_records(stream, cipher, product)
    header = next(records)
    archive = header["archive"]
    # Older snapshots do not have a session proof. Still check every sealed credential.
    if "session_proof" in header:
        check(
            hmac.compare_digest(header["session_proof"], session_proof(keys, archive)),
            "Wrong session key",
        )
    vault = None
    for record in records:
        if record["kind"] == "blob":
            check(storage is not None, "Enable storage to restore objects")
        if record["kind"] == "document":
            vault = verify_secrets(keys, vault, record["table"], record["data"])
    return archive


async def export(
    db, storage, folder: Path, cipher: Fernet, product: str, *, keys: RecoveryKeys | None = None
):
    check(await ready(db), "Schema not ready")
    if storage is not None:
        await require_binding(db, storage)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    now = datetime.now(UTC)
    archive = uuid4().hex
    dest = folder / f"{now:%Y%m%dT%H%M%SZ-%f}-{archive}.kit"
    counts = Counter()
    number = 0
    with tempfile.NamedTemporaryFile(dir=folder) as output:

        def emit(kind, **values):
            nonlocal number
            token = cipher.encrypt(BSON.encode(dict(index=number, archive=archive, kind=kind, **values)))
            check(len(token) < LIMIT, "Record too large")
            output.write(token + b"\n")
            number += 1

        tables = set(await db.list_collection_names()) - TRANSIENT - {"schema_migrations"}
        async with db.client.start_session(snapshot=True) as session:
            users = await db.users.find_one({}, {"_id": 1}, session=session)
            proof = {"session_proof": session_proof(keys, archive)} if users else {}
            emit(
                "header",
                format=1,
                product=product,
                created=int(now.timestamp()),
                schema=VERSION,
                history=HISTORY,
                **proof,
            )
            vault = None
            for table in sorted(tables):
                check(namesafe(table), "Unsupported collection")
                async for row in db[table].find({}, session=session):
                    vault = verify_secrets(keys, vault, table, row)
                    emit("document", table=table, data=row)
                    counts[table] += 1
            async for ref in objects(db, session):
                check(storage is not None, "Enable original storage to back up existing files")
                emit("blob", ref=ref.model_dump(), data=ref.verify(await storage.get(ref)))
                counts["#objects"] += 1
        emit("end", counts=dict(counts))
        output.flush()
        os.fsync(output.fileno())
        os.link(output.name, dest)
    return dest


async def restore(
    db, storage, path: Path, cipher: Fernet, product: str, *, keys: RecoveryKeys | None = None
):
    check(not await db.list_collection_names(), "Restore requires an empty database")
    with path.open("rb") as stream:
        archive = preflight(stream, cipher, product, storage, keys)
        if storage is not None:
            check(await storage.empty(), "Restore requires empty storage")
        stream.seek(0)
        records = read_records(stream, cipher, product)
        check(next(records)["archive"] == archive)
        check(not await db.list_collection_names(), "Restore requires an empty database")
        await migrate(db)
        # An extra history entry blocks both startup and migration after an interrupted import.
        marker = {"_id": "restore_in_progress", "archive": archive}
        await db.schema_migrations.insert_one(marker)
        if storage is not None:
            await bind_storage(db, storage)
        for record in records:
            kind = record["kind"]
            if kind == "document":
                await db[record["table"]].insert_one(record["data"])
            elif kind == "blob":
                await storage.put_version(record["ref"], record["data"])
            else:
                counts = record["counts"]
    await v002_collaboration.verify(db)
    # Only published objects are backed up. Staging data cannot be resumed.
    states = ("reserved", "checking")
    async for ticket in db.uploads.find({"state": {"$in": states}}, {"_id": 1}):
        await release(db, ticket["_id"], states=states)
    check(
        not await db.workspaces.find_one({"reserved": {"$nin": [None, 0], "$exists": True}}),
        "Workspace reservation mismatch",
    )
    blobs = 0
    async for ref in objects(db):
        ref.verify(await storage.get(ref))
        blobs += 1
    check(blobs == counts.get("#objects", 0))
    # A delivery may have happened after the snapshot. Quarantine pending external effects.
    await db.jobs.update_many(
        {
            "kind": {"$in": ["notify", "email", "telegram", "channel", "account_email", "account_chat"]},
            "state": {"$in": ["queued", "leased"]},
        },
        {"$set": {"state": "uncertain", "last_error": "Recovered"}},
    )
    await db.users.update_many({"pending_totp": {"$exists": True}}, {"$unset": {"pending_totp": ""}})
    check((await db.schema_migrations.delete_one(marker)).deleted_count == 1)
    check(await ready(db))
    return dict(counts)
