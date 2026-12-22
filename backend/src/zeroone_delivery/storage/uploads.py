"""Reserve in Mongo, verify private staging bytes, then atomically publish."""

import asyncio
from datetime import timedelta
from uuid import uuid4

from zeroone_delivery.core.audit import record
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.limits import Window
from zeroone_delivery.core.transactions import transaction
from zeroone_delivery.identity.service import now
from zeroone_delivery.jobs.queue import enqueue
from zeroone_delivery.workspaces.service import conflict, missing

from . import ObjectRef
from .deletion import cancel_reservation
from .images import decode
from .library import enabled_scope, existing, resolve, scope, view
from .models import Ticket, UploadSpec

RESERVATIONS = Window("storage:reservation", 60, 60)
WRITES = Window("storage:write", 90, 60)


def staged(row):
    s = row["spec"]
    return ObjectRef(
        owner_id=s["workspaceId"],
        version=row["stage"],
        sha256=s["sha256"],
        size=s["size"],
        mime=s["mime"],
    )


async def authorize(db, tx, uid, s):
    workspace = await scope(db, tx, uid, s.workspaceId, s.projectId, "write")
    if s.avatar and not workspace["personal"]:
        raise Problem(403, "access.denied")
    if s.fileId:
        file = await existing(db, tx, s.fileId)
        if file["workspace_id"] != s.workspaceId or file["project_id"] != s.projectId:
            raise missing()
        if file["number"] != s.baseVersion:
            raise conflict()


async def reserve(store, session, s, settings, storage):
    db = store.db
    enabled_scope(store.modules, session.document["user_id"], s.workspaceId, s.projectId)
    await store.limits.take(RESERVATIONS, session.document["user_id"], now())

    async def create(tx):
        user = await store.guard(tx, session)
        uid = user["_id"]
        identity = {"user_id": uid, "request_id": s.requestId}
        found = await db.uploads.find_one(identity, session=tx)
        if found:
            if found["spec"] != s.model_dump():
                raise conflict()
            if found["state"] == "confirmed":
                await resolve(db, tx, uid, found["_id"])
                return found
            if found["state"] != "checking" or found["expires_at"] <= now():
                pending(found)
        await authorize(db, tx, uid, s)
        if found:
            return found
        total = {"$add": [{"$ifNull": ["$used", 0]}, {"$ifNull": ["$reserved", 0]}, s.size]}
        changed = await db.workspaces.update_one(
            {"_id": s.workspaceId, "$expr": {"$lte": [total, settings.quota_bytes]}},
            {"$inc": {"reserved": s.size}},
            session=tx,
        )
        if not changed.matched_count:
            raise Problem(413, "file.quota")
        row = {
            **identity,
            "_id": uuid4().hex,
            "spec": s.model_dump(),
            "state": "reserved",
            "stage": uuid4().hex,
            "original": uuid4().hex,
            "preview": uuid4().hex,
            "expires_at": now() + timedelta(minutes=10),
        }
        await db.uploads.insert_one(row, session=tx)
        # Grace period for requests in flight and signed policies.
        await enqueue(db, tx, "cleanup", row["_id"], when=row["expires_at"] + timedelta(minutes=1))
        return row

    row = await store.transaction(create)
    confirmed = row["state"] == "confirmed"
    direct = None
    checking = row["state"] == "checking"
    if not confirmed and not checking and settings.s3 and settings.s3.direct:
        seconds = int((row["expires_at"] - now()).total_seconds())
        if seconds < 1:
            raise conflict()
        direct = storage.direct(staged(row), seconds)
    return Ticket(uploadId=row["_id"], direct=direct, confirmed=confirmed, checking=checking)


def pending(row):
    if row["state"] != "reserved" or row["expires_at"] <= now():
        raise conflict()


async def owned(store, tx, session, ticket, *, write):
    user = await store.guard(tx, session, write=write)
    row = await store.db.uploads.find_one({"_id": ticket, "user_id": user["_id"]}, session=tx)
    if not row:
        raise missing()
    enabled_scope(store.modules, user["_id"], row["spec"]["workspaceId"], row["spec"]["projectId"])
    return row


async def release(db, ticket, *, uid=None, states=("reserved",)):
    async def cancel(tx):
        query = {"_id": ticket, "state": {"$in": list(states)}}
        if uid:
            query["user_id"] = uid
        await cancel_reservation(db, tx, query)

    await transaction(db, cancel)


async def receive(store, session, ticket, stream, storage):
    uid = session.document["user_id"]

    async def read(tx):
        row = await owned(store, tx, session, ticket, write=False)
        pending(row)
        await authorize(store.db, tx, uid, UploadSpec(**row["spec"]))
        return staged(row)

    await store.limits.take(WRITES, uid, now())
    try:
        ref = await store.transaction(read)
        data = bytearray()
        async with asyncio.timeout(90):
            async for chunk in stream:
                if len(data) + len(chunk) > ref.size:
                    raise Problem(413, "file.invalid")
                data.extend(chunk)
        if ref != await store.transaction(read):
            raise conflict()
        try:
            await storage.put_version(ref, bytes(data))
        except FileExistsError:
            await storage.get(ref)
        if not await store.db.uploads.find_one(
            {"_id": ticket, "state": {"$in": ["reserved", "checking"]}, "expires_at": {"$gt": now()}}
        ):
            await storage.discard(ref.object_key)
            raise conflict()
    except Exception as exc:
        await release(store.db, ticket, uid=uid)
        if isinstance(exc, TimeoutError):
            raise Problem(408, "file.invalid") from None
        if isinstance(exc, ValueError):
            raise Problem(422, "file.invalid") from None
        raise


async def validate(data, s):
    if s.mime.startswith("image/"):
        return await decode(data, s.mime, s.avatar)
    if s.mime == "text/plain":
        if "\x00" in data.decode("utf-8"):
            raise ValueError("Invalid text")
    elif not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
        raise ValueError("Invalid PDF")


async def complete(store, session, ticket, storage):
    db = store.db
    uid = session.document["user_id"]

    async def claim(tx):
        row = await owned(store, tx, session, ticket, write=True)
        if row["state"] == "confirmed":
            version, _ = await resolve(db, tx, uid, ticket)
            return None, view(version)
        pending(row)
        await authorize(db, tx, uid, UploadSpec(**row["spec"]))
        await db.uploads.update_one({"_id": ticket}, {"$set": {"state": "checking"}}, session=tx)
        return row, None

    try:
        row, done = await store.transaction(claim)
    except Problem:
        await release(db, ticket, uid=uid)
        raise
    if done:
        return done
    try:
        s = UploadSpec(**row["spec"])
        ref = staged(row)
        data = await storage.get(ref)
        image = await validate(data, s)
        original = ref.model_copy(update={"version": row["original"]})
        await storage.put_version(original, data)
        preview = None
        if image:
            preview = ObjectRef.describe(image.data, s.workspaceId, image.mime).model_copy(
                update={"version": row["preview"]}
            )
            await storage.put_version(preview, image.data)
        return await publish(store, session, ticket, s, original, preview)
    except Exception as exc:
        await release(db, ticket, uid=uid, states=("checking",))
        if isinstance(exc, (ValueError, FileNotFoundError)):
            raise Problem(422, "file.invalid") from None
        raise


async def publish(store, session, ticket, s, original, preview):
    db = store.db
    file_id = s.fileId or uuid4().hex
    number = (s.baseVersion or 0) + 1

    async def save(tx):
        user = await store.guard(tx, session)
        uid = user["_id"]
        await authorize(db, tx, uid, s)
        stamp = now()
        stamp = stamp.replace(microsecond=stamp.microsecond // 1000 * 1000)  # Mongo stores milliseconds
        changed = await db.uploads.update_one(
            {"_id": ticket, "user_id": uid, "state": "checking", "expires_at": {"$gt": stamp}},
            {"$set": {"state": "confirmed"}},
            session=tx,
        )
        if not changed.matched_count:
            raise conflict()
        if s.fileId:
            await db.files.update_one(
                {"_id": file_id},
                {"$inc": {"number": 1, "bytes": s.size}, "$set": {"updated_at": stamp}},
                session=tx,
            )
        else:
            await db.files.insert_one(
                {
                    "_id": file_id,
                    "workspace_id": s.workspaceId,
                    "project_id": s.projectId,
                    "number": number,
                    "bytes": s.size,
                    "updated_at": stamp,
                },
                session=tx,
            )
        version = {
            "_id": ticket,
            "file_id": file_id,
            "number": number,
            "name": s.name,
            "created_at": stamp,
            "user_id": uid,
            "avatar": s.avatar,
            "original": original.model_dump(),
            "preview": preview.model_dump() if preview else None,
        }
        await db.file_versions.insert_one(version, session=tx)
        await db.workspaces.update_one(
            {"_id": s.workspaceId}, {"$inc": {"reserved": -s.size, "used": s.size}}, session=tx
        )
        if s.avatar:
            await db.users.update_one(
                {"_id": uid}, {"$set": {"avatar_version": ticket, "avatar_file": file_id}}, session=tx
            )
        if store.modules.notifications:
            await enqueue(db, tx, "notify", ticket)
        await record(
            db,
            tx,
            user,
            "avatar.changed" if s.avatar else "file.saved",
            workspace=s.workspaceId,
            target=file_id,
        )
        return view(version)

    return await store.transaction(save)


async def reconcile(db, after=""):
    """Bound the scan for old uploads whose first cleanup finished before a late write."""
    from pymongo.errors import DuplicateKeyError

    cutoff = now() - timedelta(days=1)
    rows = (
        await db.uploads.find({"_id": {"$gt": after}}, {"expires_at": 1})
        .sort("_id", 1)
        .limit(500)
        .to_list()
    )
    for row in rows:
        if row["expires_at"] > cutoff:
            continue
        ticket = row["_id"]
        key = {"_id": "cleanup:" + ticket}
        job = await db.jobs.find_one(key, {"state": 1})
        if not job:
            try:
                await enqueue(db, None, "cleanup", ticket)
            except DuplicateKeyError:
                pass  # Another worker already scheduled this cleanup.
        elif job["state"] == "done":
            await db.jobs.update_one(
                {**key, "state": "done"},
                {
                    "$set": {"state": "queued", "attempts": 0, "available_at": now()},
                    "$unset": {"purge_at": ""},
                },
            )
    return rows[-1]["_id"] if len(rows) == 500 else ""


async def cleanup(db, storage, ticket):
    await release(db, ticket, states=("reserved", "checking"))
    row = await db.uploads.find_one({"_id": ticket})
    if row:
        await storage.discard(row["stage"])
        if row["state"] == "cancelled":
            for key in ("original", "preview"):
                await storage.discard(row[key])
        final = row["expires_at"] + timedelta(days=1)
        if now() < final:
            return final
        await db.uploads.delete_one({"_id": ticket, "state": {"$in": ["confirmed", "cancelled"]}})


async def purge(db, storage, file_id):
    if not await db.files.find_one({"_id": file_id, "deleted_at": {"$ne": None}}):
        return
    async for v in db.file_versions.find({"file_id": file_id}):
        for ref in (v["original"], v["preview"]):
            if ref:
                await storage.delete(ObjectRef(**ref))
