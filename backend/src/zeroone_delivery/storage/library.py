from zeroone_delivery.core.audit import record
from zeroone_delivery.workspaces.access import personal_id, require, role_can
from zeroone_delivery.workspaces.service import accessible, conflict, current_context, missing, project

from .deletion import mark_deleted
from .images import MAX_INPUT
from .models import Avatar, FileVersion, Library, StoredFile, VersionPage


async def scope(db, tx, uid, wid, pid, permission="read"):
    row, space = await accessible(db, tx, uid, wid)
    require(space.role, permission)
    if pid and not await project(db, tx, wid, pid):
        raise missing()
    return row


async def existing(db, tx, file_id):
    row = await db.files.find_one({"_id": file_id, "deleted_at": None}, session=tx)
    if not row:
        raise missing()
    return row


async def resolve(db, tx, uid, version_id):
    version = await db.file_versions.find_one({"_id": version_id}, session=tx)
    if not version:
        raise missing()
    row = await existing(db, tx, version["file_id"])
    await scope(db, tx, uid, row["workspace_id"], row["project_id"])
    return version, row


def view(v):
    return FileVersion(
        id=v["_id"],
        fileId=v["file_id"],
        number=v["number"],
        name=v["name"],
        createdAt=v["created_at"],
        size=v["original"]["size"],
        mime=v["original"]["mime"],
        preview=bool(v["preview"]),
    )


def enabled_scope(modules, uid, wid, pid):
    if not modules.collaboration and (wid != personal_id(uid) or pid is not None):
        raise missing()


async def history(store, session, file_id, before):
    db = store.db

    async def read(tx):
        user = await store.guard(tx, session, write=False)
        row = await existing(db, tx, file_id)
        enabled_scope(store.modules, user["_id"], row["workspace_id"], row["project_id"])
        await scope(db, tx, user["_id"], row["workspace_id"], row["project_id"])
        versions = [
            view(v)
            async for v in db.file_versions.find(
                {"file_id": file_id, "number": {"$lt": before}}, session=tx
            )
            .sort("number", -1)
            .limit(20)
        ]
        return VersionPage(username=user["username"], versions=versions)

    return await store.transaction(read)


async def listing(store, session, limit, before):
    db = store.db

    async def read(tx):
        user = await store.guard(tx, session, write=False)
        row, space, selected = await current_context(store, tx, user)
        pid = selected["_id"] if selected else None
        query = {"workspace_id": space.id, "project_id": pid, "deleted_at": None}
        if before:
            cursor = await db.files.find_one({**query, "_id": before}, session=tx)
            if cursor:
                stamp = cursor["updated_at"]
                query["$or"] = [
                    {"updated_at": {"$lt": stamp}},
                    {"updated_at": stamp, "_id": {"$lt": before}},
                ]
        rows = (
            await db.files.find(query, session=tx)
            .sort([("updated_at", -1), ("_id", -1)])
            .limit(21)
            .to_list()
        )
        page = rows[:20]
        files = {f["_id"]: [] for f in page}
        # One bounded index range per file. Fetch older versions on demand.
        ranges = [{"file_id": f["_id"], "number": {"$gt": f["number"] - 5}} for f in page]
        if ranges:
            async for v in db.file_versions.find({"$or": ranges}, session=tx).sort(
                [("file_id", -1), ("number", -1)]
            ):
                files[v["file_id"]].append(view(v))
        return Library(
            username=user["username"],
            workspaceId=space.id,
            workspaceName=space.name,
            personal=space.personal,
            projectId=pid,
            projectName=selected["name"] if selected else None,
            canWrite=role_can(space.role, "write"),
            used=row.get("used", 0),
            reserved=row.get("reserved", 0),
            limit=limit,
            maxSize=MAX_INPUT,
            files=[StoredFile(id=k, versions=v) for k, v in files.items()],
            older=page[-1]["_id"] if len(rows) > 20 else None,
        )

    return await store.transaction(read)


async def remove(store, session, body):
    db = store.db

    async def write(tx):
        user = await store.guard(tx, session)
        row = await existing(db, tx, body.fileId)
        enabled_scope(store.modules, user["_id"], row["workspace_id"], row["project_id"])
        wid = row["workspace_id"]
        workspace = await scope(db, tx, user["_id"], wid, row["project_id"], "write")
        if row["number"] != body.baseVersion:
            raise conflict()
        await mark_deleted(db, tx, user, row, workspace["personal"])

    await store.transaction(write)


async def avatar(store, session, body=None):
    db = store.db

    async def work(tx):
        user = await store.guard(tx, session, write=body is not None)
        uid = user["_id"]
        wid = personal_id(uid)
        version = user.get("avatar_version")
        if body is not None:
            await scope(db, tx, uid, wid, None, "write")
            version = body.versionId
            file_id = None
            if version:
                v, row = await resolve(db, tx, uid, version)
                if row["workspace_id"] != wid or not v["avatar"]:
                    raise missing()
                # Serialize binding with concurrent deletion, even if previously unbound.
                file_id = row["_id"]
                await db.files.update_one({"_id": file_id}, {"$inc": {"bindings": 1}}, session=tx)
            await db.users.update_one(
                {"_id": uid}, {"$set": {"avatar_version": version, "avatar_file": file_id}}, session=tx
            )
            await record(db, tx, user, "avatar.changed", workspace=wid, target=file_id)
        return Avatar(username=user["username"], workspaceId=wid, versionId=version)

    return await store.transaction(work)
