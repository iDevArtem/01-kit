"""Restartable versioned migrations. Deployed API runs reviewed steps before serving."""

from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from migrations import v001_identity, v002_collaboration, v003_storage, v004_integrations, v005_jobs

VERSION = 5
CHECKSUM = sha256(Path(v001_identity.__file__).read_bytes()).hexdigest()
STAMP = {"_id": "schema", "checksum": CHECKSUM}


STAGE2 = {
    "_id": "collaboration",
    "checksum": sha256(Path(v002_collaboration.__file__).read_bytes()).hexdigest(),
}


async def indexes_match(db, module, *, missing=None):
    for collection, field, options in module.INDEXES:
        info = await db[collection].index_information()
        keys = [(key, 1) for key in (field if isinstance(field, tuple) else (field,))]
        name = "_".join(f"{key}_1" for key, _ in keys)
        if missing is not None and name not in info:
            if any(other["key"] == keys for other in info.values()):
                return False
            if "expireAfterSeconds" in options and await db[collection].find_one({}, {"_id": 1}):
                raise RuntimeError("TTL on existing records requires operator approval and backup")
            missing.append((collection, keys, options))
            continue
        index = info.get(name, {})
        if index.get("key") != keys or any(index.get(k) != v for k, v in options.items()):
            return False
        # Extra constraints can reject valid writes or expire persistent records.
        if any(bool(index.get(k)) != bool(options.get(k)) for k in ("sparse", "unique")):
            return False
        if any(
            index.get(k) != options.get(k)
            for k in ("expireAfterSeconds", "partialFilterExpression", "collation")
        ):
            return False
    return True


async def ready(db):
    hello = await db.command("hello")
    if not hello.get("isWritablePrimary") or not hello.get("setName"):
        return False
    if not await compatible_history(db):
        return False
    for _, _, module in STEPS:
        if not await indexes_match(db, module):
            return False
    return True


STAGE3 = {"_id": "storage", "checksum": sha256(Path(v003_storage.__file__).read_bytes()).hexdigest()}
STAGE4 = {
    "_id": "integrations",
    "checksum": sha256(Path(v004_integrations.__file__).read_bytes()).hexdigest(),
}
STAGE5 = {"_id": "jobs", "checksum": sha256(Path(v005_jobs.__file__).read_bytes()).hexdigest()}
STEPS = (
    (STAMP, 1, v001_identity),
    (STAGE2, 2, v002_collaboration),
    (STAGE3, 3, v003_storage),
    (STAGE4, 4, v004_integrations),
    (STAGE5, 5, v005_jobs),
)


async def compatible_history(db, *, resume=False):
    """Only the exact release or, during migration, a contiguous known prefix."""
    states = (
        await db.schema_migrations.find({}, {"version": 1, "checksum": 1})
        .limit(len(STEPS) + 1)
        .to_list()
    )
    if len(states) > len(STEPS) or (not resume and len(states) != len(STEPS)):
        return False
    by_id = {state["_id"]: state for state in states}
    for index, (stamp, version, _) in enumerate(STEPS[: len(states)]):
        state = by_id.get(stamp["_id"])
        if not state or state.get("checksum") != stamp["checksum"]:
            return False
        actual = state.get("version")
        if type(actual) is not int or actual != version:
            return resume and index == len(states) - 1 and type(actual) is int and actual == 0
    return True


# Explicit review required before a new migration may run unattended.
AUTOMATIC = frozenset({v001_identity, v002_collaboration, v003_storage, v004_integrations, v005_jobs})


class MigrationBusy(RuntimeError):
    pass


async def check_automatic(db):
    missing = []
    for stamp, version, module in STEPS:
        done = await db.schema_migrations.find_one({**stamp, "version": version})
        if not done and module not in AUTOMATIC:
            raise RuntimeError("Migration requires operator approval and backup")
        # Preflight pending steps too, but leave creation to their checkpointed loop.
        repair = missing if done else []
        if not await indexes_match(db, module, missing=repair if module in AUTOMATIC else None):
            raise RuntimeError("Incompatible indexes")
    for collection, keys, options in missing:
        await db[collection].create_index(keys, **options)
    return bool(missing)


async def migrate(db, *, automatic=False):
    if not await compatible_history(db, resume=True):
        raise RuntimeError("Incompatible migration history")
    applied = automatic and await check_automatic(db)
    for stamp, version, module in STEPS:
        if await step(db, stamp, version, module):
            applied = True
    if not await compatible_history(db):
        raise RuntimeError("Incompatible migration history")
    return applied


async def step(db, stamp, version, module):
    schema = db.schema_migrations
    state = await schema.find_one({"_id": stamp["_id"]})
    if not state:
        if version == 1 and (
            set(await db.list_collection_names()) - {"schema_migrations"} or await schema.find_one({})
        ):
            raise RuntimeError("Refusing to adopt a database without known history")
        try:
            await schema.insert_one({**stamp, "version": 0, "next": 0, "lease": None})
        except DuplicateKeyError as exc:
            raise RuntimeError("Concurrent initialization") from exc
    elif state.get("version") != 0:
        if (
            state.get("version") != version
            or state.get("checksum") != stamp["checksum"]
            or not await indexes_match(db, module)
        ):
            raise RuntimeError("Incompatible schema, checksum or indexes")
        return False
    owner = uuid4().hex
    lease = {"owner": owner, "until": {"$add": ["$$NOW", 60000]}}
    claim = await schema.find_one_and_update(
        {
            **stamp,
            "version": 0,
            "$or": [{"lease": None}, {"$expr": {"$lte": ["$lease.until", "$$NOW"]}}],
        },
        [{"$set": {"lease": lease}}],
        return_document=ReturnDocument.AFTER,
    )
    if not claim:
        raise MigrationBusy("Migration locked or incompatible")
    guard = {**stamp, "version": 0, "lease.owner": owner, "$expr": {"$gt": ["$lease.until", "$$NOW"]}}

    async def checkpoint(fields):
        if not (await schema.update_one(guard, [{"$set": {"lease": lease, **fields}}])).matched_count:
            raise RuntimeError("Lost migration lease")

    try:
        for i, (collection, field, options) in enumerate(module.INDEXES, start=1):
            if i <= claim["next"]:
                continue
            await db[collection].create_index(
                [(f, 1) for f in field] if isinstance(field, tuple) else field, **options
            )
            await checkpoint({"next": i, "lease": lease})
        if version == 2:
            await module.backfill(db, checkpoint, claim.get("last_user"))
            await module.verify(db)
        if not await indexes_match(db, module):
            raise RuntimeError("Failed to verify initial indexes")
        await checkpoint({"version": version, "lease": None})
    finally:
        await schema.update_one(guard, {"$set": {"lease": None}})
    return True
