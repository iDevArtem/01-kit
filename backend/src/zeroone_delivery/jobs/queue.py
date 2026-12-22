"""Mongo queue. Claim and completion both use the primary's clock."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase as Database
from pymongo.errors import PyMongoError

LOGGER = logging.getLogger(__name__)
LEASE_SECONDS = 30
MAX_ATTEMPTS = 6
KINDS = ("notify", "email", "cleanup", "delete", "telegram", "channel", "account_email", "account_chat")


class LostLease(Exception):
    pass


async def enqueue(db, tx, kind, target, *, when=None):
    if kind not in KINDS and not kind.startswith("product."):
        raise ValueError("Unknown job")
    await db.jobs.insert_one(
        {
            "_id": f"{kind}:{target}",
            "kind": kind,
            "target": target,
            "format_version": 1,
            "state": "queued",
            "attempts": 0,
            "available_at": when or datetime.now(UTC),
        },
        session=tx,
    )


async def claim(db, owner, kinds=KINDS):
    due = {
        "state": {"$in": ["queued", "leased"]},
        "kind": {"$in": kinds},
        "format_version": 1,
        "$expr": {"$lte": ["$available_at", "$$NOW"]},
    }
    # A crashed worker never calls finish(). Never issue a seventh lease, even
    # if the final one expires between these two atomic updates.
    await db.jobs.update_many(
        {**due, "attempts": {"$gte": MAX_ATTEMPTS}},
        {
            "$set": {"state": "failed", "last_error": "LeaseExpired"},
            "$unset": {"lease_token": "", "worker": ""},
        },
    )
    token = uuid4().hex
    row = await db.jobs.find_one_and_update(
        {**due, "attempts": {"$lt": MAX_ATTEMPTS}},
        [
            {
                "$set": {
                    "state": "leased",
                    "lease_token": token,
                    "worker": owner,
                    "attempts": {"$add": ["$attempts", 1]},
                    "available_at": {"$add": ["$$NOW", LEASE_SECONDS * 1000]},
                }
            }
        ],
        sort=[("available_at", 1), ("_id", 1)],
        return_document=ReturnDocument.AFTER,
    )
    if row:
        return Lease(row["_id"], token, row["kind"], row["format_version"])


async def begin_external(db, lease, tx):
    changed = await db.jobs.update_one(
        lease.guard(),
        [
            {
                "$set": {
                    "state": "uncertain",
                    "submitted_at": "$$NOW",
                    "available_at": {"$add": ["$$NOW", 120000]},
                }
            }
        ],
        session=tx,
    )
    if not changed.matched_count:
        raise LostLease


async def defer(db, lease, until):
    changed = await db.jobs.update_one(
        lease.guard(),
        {
            "$set": {"state": "queued", "available_at": until, "attempts": 0},
            "$unset": {"worker": "", "lease_token": "", "last_error": ""},
        },
    )
    if not changed.matched_count:
        raise LostLease


async def finish(db, lease, tx=None, *, error=None, submitted=False):
    fields = {"state": "done", "purge_at": {"$add": ["$$NOW", 7 * 86400000]}}
    if error:
        fields = {
            "state": {"$cond": [{"$gte": ["$attempts", MAX_ATTEMPTS]}, "failed", "queued"]},
            "last_error": type(error).__name__,
            "available_at": {
                "$add": ["$$NOW", {"$multiply": [1000, {"$pow": [2, {"$min": [6, "$attempts"]}]}]}]
            },
        }
    match = (
        {"_id": lease.request_id, "state": "uncertain", "lease_token": lease.token}
        if submitted
        else lease.guard()
    )
    changed = await db.jobs.update_one(match, [{"$set": fields}], session=tx)
    if not changed.matched_count:
        raise LostLease


@dataclass(frozen=True)
class Lease:
    request_id: str
    token: str
    kind: str
    version: int = 1

    def guard(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "format_version": self.version,
            "_id": self.request_id,
            "state": "leased",
            "lease_token": self.token,
            "$expr": {"$gt": ["$available_at", "$$NOW"]},
        }


async def renew(db: Database, lease: Lease) -> bool:
    result = await db.jobs.update_one(
        lease.guard(),
        [{"$set": {"available_at": {"$add": ["$$NOW", LEASE_SECONDS * 1000]}}}],
    )
    return bool(result.matched_count)


@asynccontextmanager
async def heartbeat(db: Database, lease: Lease) -> AsyncIterator[None]:
    async def pulse() -> None:
        while True:
            await asyncio.sleep(LEASE_SECONDS / 3)
            try:
                if not await renew(db, lease):
                    return
            except PyMongoError as exc:
                # Не прерываем получение позднего ответа. Запись итога проверит lease заново.
                LOGGER.warning("Lease heartbeat failed error=%s", type(exc).__name__)

    task = asyncio.create_task(pulse())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
