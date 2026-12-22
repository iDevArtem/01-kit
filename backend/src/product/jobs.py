"""Product jobs run inside the worker's transaction. Operator commands never print payloads."""

import json
import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from bson import BSON

from zeroone_delivery.core.audit import record
from zeroone_delivery.core.transactions import transaction
from zeroone_delivery.jobs.queue import enqueue

# Register idempotent async handlers (db, tx, target_id) here. No external I/O in callbacks.
HANDLERS = {}


def product_kind(name):
    if not re.fullmatch("[a-z][a-z0-9_]{0,39}", name):
        raise ValueError("Invalid product job")
    return "product." + name


async def enqueue_product(db, tx, name, target, *, when=None):
    if not re.fullmatch("[a-f0-9]{32}", target):
        raise ValueError("Expected an opaque id")
    await enqueue(db, tx, product_kind(name), target, when=when)


def enabled_kinds(modules, handlers=None):
    if not modules.worker:
        return []
    kinds = [product_kind(name) for name in (HANDLERS if handlers is None else handlers)]
    if modules.storage:
        kinds.extend(["cleanup", "delete"])
    if modules.notifications:
        if modules.storage:
            kinds.append("notify")
        if modules.accountEmail:
            kinds.append("account_email")
            if modules.storage:
                kinds.append("email")
        if modules.telegramDelivery:
            kinds.append("account_chat")
            if modules.storage:
                kinds.append("telegram")
    if modules.bots:
        kinds.append("channel")
    return kinds


def blocked(kinds):
    return {
        "state": {"$in": ["queued", "leased"]},
        "$or": [{"kind": {"$nin": kinds}}, {"format_version": {"$ne": 1}}],
    }


def token(row):
    return sha256(BSON.encode(row)).hexdigest()[:24]


async def inspect_jobs(db, kinds, after=""):
    query = {"_id": {"$gt": after}, "$or": [{"state": {"$in": ["failed", "uncertain"]}}, blocked(kinds)]}
    return [
        {
            "id": row["_id"],
            "token": token(row),
            "state": row["state"],
            "attempts": row["attempts"],
            "enabled": row["kind"] in kinds and row["format_version"] == 1,
            "error": row.get("last_error"),
            "submitted": row.get("submitted_at"),
        }
        async for row in db.jobs.find(query).sort("_id", 1).limit(100)
    ]


async def resolve_job(db, kinds, key, expected, action, operator, *, not_delivered=False):
    if not operator or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", operator):
        raise ValueError("Specify operator id")

    async def apply(tx):
        row = await db.jobs.find_one({"_id": key}, session=tx)
        if not row or token(row) != expected or row["state"] not in ("failed", "uncertain"):
            raise ValueError("Refresh jobs list")
        uncertain = row["state"] == "uncertain"
        now = datetime.now(UTC)
        if uncertain and row.get("lease_token") and row["available_at"] > now:
            raise ValueError("Delivery in progress")
        if action == "retry":
            if uncertain and not not_delivered:
                raise ValueError("Check non-delivery first")
            if row["kind"] not in kinds or row["format_version"] != 1:
                raise ValueError("Inactive job")
            fields = {"state": "queued", "attempts": 0, "available_at": now}
        elif action == "confirm" and uncertain:
            fields = {"state": "done", "purge_at": now + timedelta(days=7)}
        elif action == "cancel" and row["kind"] not in ("cleanup", "delete"):
            fields = {"state": "cancelled", "purge_at": now + timedelta(days=7)}
        else:
            raise ValueError("Unsupported resolution")
        stale = {"lease_token": "", "worker": "", "submitted_at": "", "last_error": ""}
        if action == "retry":
            stale["purge_at"] = ""
        await db.jobs.update_one(
            {"_id": key}, {"$set": fields, "$unset": stale, "$inc": {"reviews": 1}}, session=tx
        )
        await record(
            db,
            tx,
            {"_id": "operator:" + operator, "username": operator},
            "job." + action,
            target=key,
            role=row["state"],
        )

    await transaction(db, apply)


def arguments(parser):
    parser.add_argument(
        "--action", dest="resolution", choices=["list", "confirm", "retry", "cancel"], default="list"
    )
    parser.add_argument("--after", default="")
    parser.add_argument("--job")
    parser.add_argument("--token")
    parser.add_argument("--operator")
    parser.add_argument("--not-delivered", action="store_true")


async def review(db, cfg, args):
    kinds = enabled_kinds(cfg.modules)
    if args.resolution == "list":
        print(json.dumps(await inspect_jobs(db, kinds, args.after), default=str))
    else:
        if not args.job or not args.token:
            raise ValueError("Missing job id or token")
        await resolve_job(
            db,
            kinds,
            args.job,
            args.token,
            args.resolution,
            args.operator,
            not_delivered=args.not_delivered,
        )
        print("Resolution recorded")
