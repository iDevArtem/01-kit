"""Metadata and quota changes share the caller's transaction. Worker jobs own physical deletion."""

from zeroone_delivery.core.audit import record
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.identity.service import now
from zeroone_delivery.jobs.queue import enqueue


async def cancel_reservation(db, tx, query):
    row = await db.uploads.find_one_and_update(query, {"$set": {"state": "cancelled"}}, session=tx)
    if row:
        s = row["spec"]
        await db.workspaces.update_one(
            {"_id": s["workspaceId"]}, {"$inc": {"reserved": -s["size"]}}, session=tx
        )


async def mark_deleted(db, tx, user, row, personal):
    file_id, wid = row["_id"], row["workspace_id"]
    await db.files.update_one({"_id": file_id}, {"$set": {"deleted_at": now()}}, session=tx)
    await db.workspaces.update_one({"_id": wid}, {"$inc": {"used": -row["bytes"]}}, session=tx)
    if personal:
        await db.users.update_one(
            {"_id": user["_id"], "avatar_file": file_id},
            {"$unset": {"avatar_version": "", "avatar_file": ""}},
            session=tx,
        )
    await enqueue(db, tx, "delete", file_id)
    await record(db, tx, user, "file.deleted", workspace=wid, target=file_id)


async def remove_files(db, tx, user, space, enabled, *, project_id=None):
    query = {"workspace_id": space.id, "deleted_at": None}
    pending = {"spec.workspaceId": space.id, "state": {"$in": ["reserved", "checking"]}}
    if project_id is not None:
        query["project_id"] = project_id
        pending["spec.projectId"] = project_id
    async for row in db.files.find(query, session=tx):
        if not enabled:
            raise Problem(409, "access.conflict")
        await mark_deleted(db, tx, user, row, space.personal)
    async for row in db.uploads.find(pending, {"_id": 1}, session=tx):
        if not enabled:
            raise Problem(409, "access.conflict")
        await cancel_reservation(db, tx, {**pending, "_id": row["_id"]})
