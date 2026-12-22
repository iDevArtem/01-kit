"""Gate deployed processes on the primary, schema and storage. No writes by workers."""

import asyncio
import re
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from pymongo import AsyncMongoClient
from pymongo.errors import ConnectionFailure, DuplicateKeyError

from migrations import runner
from product.operations import provision_storage
from zeroone_delivery.storage.local import initialize_volume

CLIENT = Path("/run/kit-mongo")
WAIT_SECONDS = 180


def connection_uri(env, worker):
    if "KIT_MONGO_HOST" not in env:
        return env["KIT_MONGO_URI"]
    host = env["KIT_MONGO_HOST"]
    name = env["KIT_DATABASE"]
    if "KIT_MONGO_URI" in env or not re.fullmatch("[a-z][a-z0-9-]{1,60}[a-z0-9]", host):
        raise ValueError("Choose a single MongoDB configuration")
    user = "worker" if worker else "api"
    if (CLIENT / "identity").read_text().strip() != f"{name} {host}":
        raise ValueError("Wrong MongoDB volume")
    password = (CLIENT / user).read_text().strip()
    if not re.fullmatch("[a-f0-9]{64}", password):
        raise ValueError("Invalid service credential")
    return (
        f"mongodb://kit_{user}:{password}@{host}:27017/?replicaSet=kit"
        f"&authSource={name}&tls=true&tlsCAFile={CLIENT}/ca.pem"
    )


async def wait_until(deadline):
    if asyncio.get_running_loop().time() >= deadline:
        raise RuntimeError("Database startup timed out")
    await asyncio.sleep(0.5)


async def claim(db):
    schema = db.schema_migrations
    if not await runner.compatible_history(db, resume=True):
        raise RuntimeError("Unknown migration history")
    if not await schema.find_one({"_id": "schema"}):
        if set(await db.list_collection_names()) - {"schema_migrations"} or await schema.find_one({}):
            if await schema.find_one({"_id": "schema"}):
                return None  # Another API won the first insert.
            raise RuntimeError("Refusing to adopt untracked data")
        try:
            await schema.insert_one({**runner.STAMP, "version": 0, "next": 0, "lease": None})
        except DuplicateKeyError:
            return None
    owner = uuid4().hex
    result = await schema.update_one(
        {
            **runner.STAMP,
            "$or": [
                {"startup": {"$exists": False}},
                {"$expr": {"$lte": ["$startup.until", "$$NOW"]}},
            ],
        },
        [{"$set": {"startup": {"owner": owner, "until": {"$add": ["$$NOW", 60000]}}}}],
    )
    return owner if result.matched_count else None


@asynccontextmanager
async def exclusive(db, deadline):
    """Fence the whole release, including storage adoption, across API replicas."""
    while not (owner := await claim(db)):
        await wait_until(deadline)
    guard = {**runner.STAMP, "startup.owner": owner, "$expr": {"$gt": ["$startup.until", "$$NOW"]}}
    task = asyncio.current_task()

    async def renew():
        try:
            while True:
                await asyncio.sleep(15)
                update = [{"$set": {"startup.until": {"$add": ["$$NOW", 60000]}}}]
                if not (await db.schema_migrations.update_one(guard, update)).matched_count:
                    raise RuntimeError("Lost startup lease")
        except Exception:
            task.cancel()
            raise

    heartbeat = asyncio.create_task(renew())
    try:
        yield
    finally:
        heartbeat.cancel()
        await asyncio.gather(heartbeat, return_exceptions=True)
        if not heartbeat.cancelled():
            heartbeat.result()
        if not (await db.schema_migrations.update_one(guard, {"$unset": {"startup": ""}})).matched_count:
            raise RuntimeError("Lost startup lease")


async def prepare(db, cfg, *, worker=False, automatic=True):
    deadline = asyncio.get_running_loop().time() + WAIT_SECONDS
    while True:
        try:
            hello = await db.command("hello")
            if not hello.get("setName") or not hello.get("isWritablePrimary"):
                raise RuntimeError("Replica set primary required")
            if not await runner.compatible_history(db, resume=True):
                raise RuntimeError("Incompatible migration history")
            if not worker:
                break
            if await runner.ready(db) and (
                not cfg.modules.storage or await db.storage_bindings.find_one({"_id": "objects"})
            ):
                return
        except ConnectionFailure:
            pass
        await wait_until(deadline)

    async with exclusive(db, deadline):
        if (
            automatic
            and cfg.modules.storage
            and cfg.object_volume_id
            and not await db.storage_bindings.find_one({"_id": "objects"})
            and not await db.schema_migrations.find_one({"version": {"$gt": 0}})
        ):
            initialize_volume(cfg.object_folder, cfg.object_volume_id)
        while True:
            try:
                applied = await runner.migrate(db, automatic=automatic)
                break
            except runner.MigrationBusy:
                await wait_until(deadline)
        await provision_storage(db, cfg)
        if not await runner.ready(db):
            raise RuntimeError("Schema not ready")
        print("Database ready:", "migrated" if applied else "current", flush=True)


async def startup(cfg, *, worker=False, automatic=True):
    async with AsyncMongoClient(cfg.mongo_uri, tz_aware=True, serverSelectionTimeoutMS=4000) as client:
        await prepare(client[cfg.database], cfg, worker=worker, automatic=automatic)
