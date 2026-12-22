from datetime import timedelta
from uuid import NAMESPACE_URL, uuid4, uuid5

from zeroone_delivery.core.audit import history, record
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.limits import INVITATIONS
from zeroone_delivery.identity.service import now
from zeroone_delivery.storage.deletion import remove_files

from .access import ROLE_PERMISSIONS, create_space, personal_id, require, role_can
from .models import (
    Archive,
    ArchivedSpace,
    ArchiveTeam,
    Cabinet,
    Cancel,
    Invitation,
    InvitationInfo,
    MemberChange,
    Participant,
    Project,
    ProjectEdit,
    Purge,
    PurgeTeam,
    Rename,
    Restore,
    Scoped,
    Space,
    Transfer,
    Workspace,
)


def missing():
    return Problem(404, "access.missing")


def conflict():
    return Problem(409, "access.conflict")


def summary(row, member):
    role = member["role"]
    if (row["owner_id"] == member["user_id"]) != (role == "owner"):
        raise missing()
    if row["personal"] and role != "owner":
        raise missing()
    require(role, "read")
    return Space(id=row["_id"], name=row["name"], personal=row["personal"], role=role)


def invitation_view(row, name, username):
    return InvitationInfo(
        id=row["_id"], name=name, username=username, role=row["role"], expires=row["expires_at"]
    )


async def accessible(db, tx, uid, wid, *, issued_at=None):
    row = await db.workspaces.find_one({"_id": wid, "archived": None}, session=tx)
    member = await db.members.find_one(
        {"user_id": uid, "workspace_id": wid, "status": "active"}, session=tx
    )
    if not row or not member or (issued_at is not None and member["created_at"] > issued_at):
        raise missing()
    return row, summary(row, member)


async def project(db, tx, wid, pid):
    if pid:
        return await db.projects.find_one(
            {"_id": pid, "workspace_id": wid, "archived": None}, session=tx
        )


async def current_context(store, tx, user):
    db = store.db
    uid = user["_id"]
    pref = user.get("selection", {}) if store.modules.collaboration else {}
    try:
        row, space = await accessible(db, tx, uid, pref.get("workspace_id", personal_id(uid)))
    except Problem as exc:
        if exc.status != 404:
            raise
        row, space = await accessible(db, tx, uid, personal_id(uid))
    selected = await project(db, tx, space.id, pref.get("project_id"))
    return row, space, selected


async def cabinet(store, session):
    db = store.db

    async def read(tx):
        user = await store.guard(tx, session, write=False)
        uid = user["_id"]
        pref = user.get("selection", {})
        members = {
            m["workspace_id"]: m
            async for m in db.members.find({"user_id": uid, "status": "active"}, session=tx)
        }
        spaces = []
        rows = {}
        archived_spaces = []
        async for row in db.workspaces.find(
            {"_id": {"$in": list(members)}, "deleted_at": None}, session=tx
        ).sort([("personal", -1), ("created_at", 1)]):
            if row.get("archived"):
                if (
                    not row["personal"]
                    and row["owner_id"] == uid
                    and members[row["_id"]]["role"] == "owner"
                ):
                    archived_spaces.append(
                        ArchivedSpace(id=row["_id"], name=row["name"], version=row["version"])
                    )
                continue
            rows[row["_id"]] = row
            spaces.append(summary(row, members[row["_id"]]))
        if not spaces or not spaces[0].personal:
            raise missing()
        active = next((s for s in spaces if s.id == pref.get("workspace_id")), spaces[0])
        scope = {"workspace_id": active.id}
        projects = [
            Project(id=p["_id"], name=p["name"])
            async for p in db.projects.find({**scope, "archived": None}, session=tx).sort("name", 1)
        ]
        project = next((p.id for p in projects if p.id == pref.get("project_id")), None)
        roster = []
        sent = []
        manage = role_can(active.role, "manage")
        audit = await history(db, tx, **scope) if manage else []
        if not active.personal:
            query = scope if manage else {**scope, "status": "active"}
            people = await db.members.find(query, session=tx).to_list()
            names = {
                u["_id"]: u["username"]
                async for u in db.users.find(
                    {"_id": {"$in": [m["user_id"] for m in people]}}, {"username": 1}, session=tx
                )
            }
            roster = [
                Participant(username=names[m["user_id"]], role=m["role"], status=m["status"])
                for m in people
            ]
            if manage:
                sent = [
                    invitation_view(i, active.name, i["username"])
                    async for i in db.invitations.find(
                        {**scope, "expires_at": {"$gt": now()}}, session=tx
                    )
                ]
        inbox = []
        async for i in db.invitations.find({"recipient": uid, "expires_at": {"$gt": now()}}, session=tx):
            team = await db.workspaces.find_one(
                {"_id": i["workspace_id"], "archived": None, "personal": False}, session=tx
            )
            if team:
                inbox.append(invitation_view(i, team["name"], i["sender"]))
        archived = []
        if role_can(active.role, "delete"):
            archived = [
                Project(id=p["_id"], name=p["name"])
                async for p in db.projects.find(
                    {**scope, "archived": {"$ne": None}, "deleted_at": None}, session=tx
                ).sort("archived", -1)
            ]
        current = Workspace(
            permissions=sorted(ROLE_PERMISSIONS[active.role]),
            archivedProjects=archived,
            **active.model_dump(),
            version=rows[active.id]["version"],
            projects=projects,
            members=roster,
            invitations=sent,
            audit=audit,
        )
        return Cabinet(
            username=user["username"],
            revision=pref.get("revision", 0),
            projectId=project,
            current=current,
            spaces=spaces,
            archivedSpaces=archived_spaces,
            inbox=inbox,
        )

    return await store.transaction(read)


async def create(store, session, body):
    db = store.db
    uid = session.document["user_id"]
    wid = str(uuid5(NAMESPACE_URL, f"01.delivery:{uid}:{body.requestId}"))

    async def add(tx):
        user = await store.guard(tx, session)
        row = await db.workspaces.find_one({"_id": wid}, session=tx)
        if row:
            if row.get("initial_name") != body.name or row.get("archived"):
                raise conflict()
            await accessible(db, tx, uid, wid)
        else:
            await create_space(db, tx, user, wid, body.name)
            await db.workspaces.update_one(
                {"_id": wid}, {"$set": {"initial_name": body.name}}, session=tx
            )
            await record(db, tx, user, "workspace.created", workspace=wid)
        return {"id": wid}

    return await store.transaction(add)


async def select(store, session, body):
    db = store.db

    async def save(tx):
        user = await store.guard(tx, session)
        uid = user["_id"]
        if user.get("selection", {}).get("revision", 0) != body.revision:
            raise conflict()
        await accessible(db, tx, uid, body.workspaceId)
        if body.projectId and not await db.projects.find_one(
            {"_id": body.projectId, "workspace_id": body.workspaceId, "archived": None}, session=tx
        ):
            raise missing()
        value = {
            "revision": body.revision + 1,
            "workspace_id": body.workspaceId,
            "project_id": body.projectId,
        }
        await db.users.update_one({"_id": uid}, {"$set": {"selection": value}}, session=tx)

    await store.transaction(save)


async def respond(store, session, body):
    db = store.db

    async def answer(tx):
        user = await store.guard(tx, session)
        uid = user["_id"]
        invite = await db.invitations.find_one_and_delete(
            {"_id": body.invitationId, "recipient": uid, "expires_at": {"$gt": now()}}, session=tx
        )
        if not invite:
            raise missing()
        wid = invite["workspace_id"]
        scope = {"workspace_id": wid}
        team = await db.workspaces.find_one_and_update(
            {"_id": wid, "personal": False, "archived": None}, {"$inc": {"version": 1}}, session=tx
        )
        if not team:
            raise missing()
        if body.accept:
            _, issuer = await accessible(db, tx, invite["issued_by"], wid)
            require(issuer.role, "manage")
            if invite["role"] == "admin":
                require(issuer.role, "transfer")
            if await db.members.find_one({**scope, "user_id": uid}, session=tx):
                raise conflict()
            await db.members.insert_one(
                {
                    **scope,
                    "user_id": uid,
                    "status": "active",
                    "role": invite["role"],
                    "created_at": now(),
                },
                session=tx,
            )
        await record(
            db,
            tx,
            user,
            "invitation.accepted" if body.accept else "invitation.declined",
            workspace=wid,
            role=invite["role"],
        )

    await store.transaction(answer)


async def change_member(db, tx, scope, actor, body, target, owner_id):
    uid = target["_id"]
    key = {**scope, "user_id": uid}
    current = await db.members.find_one(key, session=tx)
    if not current:
        raise missing()
    if current["role"] == "owner":
        raise Problem(403, "access.denied")
    if isinstance(body, MemberChange):
        if current["role"] == "admin" or body.role == "admin":
            require(actor.role, "transfer")
        if body.action == "role":
            patch = {"role": body.role}
        elif body.action == "revoke":
            await db.members.delete_one(key, session=tx)
            # The workspace write fence also serializes issue and rotation.
            await db.api_keys.update_many(
                {**scope, "created_by": uid, "revoked_at": None},
                {"$set": {"revoked_at": now(), "membership_revoked": True}, "$inc": {"generation": 1}},
                session=tx,
            )
            patch = None
        else:
            status = "active" if body.action == "resume" else "suspended"
            if status == current["status"]:
                raise conflict()
            patch = {"status": status}
        if patch:
            await db.members.update_one(key, {"$set": patch}, session=tx)
        # Never keep invitations issued under revoked or downgraded authority.
        await db.invitations.delete_many({**scope, "issued_by": uid}, session=tx)
        return "member." + body.action, body.role
    if not isinstance(body, Transfer):
        raise Problem(403, "access.denied")
    require(actor.role, "transfer")
    if current["status"] != "active":
        raise conflict()
    old = await db.members.update_one(
        {**scope, "user_id": owner_id, "role": "owner", "status": "active"},
        {"$set": {"role": "admin"}},
        session=tx,
    )
    if not old.matched_count:
        raise conflict()
    await db.members.update_one(key, {"$set": {"role": "owner"}}, session=tx)
    await db.workspaces.update_one({"_id": actor.id}, {"$set": {"owner_id": uid}}, session=tx)
    await db.invitations.delete_many(scope, session=tx)
    return "ownership.transferred", "owner"


async def manage_archive(store, session, body: Scoped):
    db = store.db
    wid = body.workspaceId
    scope = {"workspace_id": wid}

    async def change(tx):
        user = await store.guard(tx, session)
        uid = user["_id"]
        query = {
            "_id": wid,
            "owner_id": uid,
            "personal": False,
            "archived": {"$ne": None},
            "deleted_at": None,
        }
        row = await db.workspaces.find_one(query, session=tx)
        member = await db.members.find_one({**scope, "user_id": uid, "status": "active"}, session=tx)
        if not row or not member:
            raise missing()
        actor = summary(row, member)
        require(actor.role, "delete")
        if row["version"] != body.version:
            raise conflict()
        if isinstance(body, PurgeTeam):
            if body.confirmName != row["name"]:
                raise conflict()
            await remove_files(db, tx, user, actor, store.modules.storage)
            for collection in (db.projects, db.invitations, db.api_keys, db.connections, db.members):
                await collection.delete_many(scope, session=tx)
            # Keep the id occupied so a replay of createTeam cannot resurrect it.
            await db.workspaces.replace_one(
                query, {"archived": row["archived"], "deleted_at": now()}, session=tx
            )
            action = "workspace.purged"
        else:
            await db.workspaces.update_one(
                query, {"$unset": {"archived": ""}, "$inc": {"version": 1}}, session=tx
            )
            action = "workspace.restored"
        await record(db, tx, user, action, workspace=wid)

    await store.transaction(change)


async def edit(store, session, body: Scoped):
    db = store.db
    wid = body.workspaceId
    scope = {"workspace_id": wid}
    if isinstance(body, Invitation):
        await store.limits.take(INVITATIONS, session.document["user_id"], now())

    async def write(tx):
        user = await store.guard(tx, session)
        uid = user["_id"]
        _, actor = await accessible(db, tx, uid, wid)
        project = isinstance(body, (ProjectEdit, Archive))
        require(actor.role, "write" if project else "manage")
        if actor.personal and not project:
            raise Problem(403, "access.personal")
        # All ACL writes share this fence, including ownership changes and invitation acceptance.
        changed = await db.workspaces.update_one(
            {"_id": wid, "version": body.version}, {"$inc": {"version": 1}}, session=tx
        )
        if not changed.matched_count:
            raise conflict()
        target_name = role = None
        if isinstance(body, (Restore, Purge)):
            require(actor.role, "delete")
            purge = isinstance(body, Purge)
            target_name = body.projectId
            query = {**scope, "_id": target_name, "archived": {"$ne": None}, "deleted_at": None}
            if purge:
                if not (await db.projects.delete_one(query, session=tx)).deleted_count:
                    raise missing()
                await remove_files(db, tx, user, actor, store.modules.storage, project_id=target_name)
                await db.api_keys.update_many(
                    {**scope, "project_id": target_name, "revoked_at": None},
                    {"$set": {"revoked_at": now()}, "$inc": {"generation": 1}},
                    session=tx,
                )
                action = "project.purged"
            else:
                if not (
                    await db.projects.update_one(query, {"$unset": {"archived": ""}}, session=tx)
                ).matched_count:
                    raise missing()
                action = "project.restored"
        elif project:
            if body.projectId:
                patch = {"archived": now()} if isinstance(body, Archive) else {"name": body.name}
                updated = await db.projects.update_one(
                    {**scope, "_id": body.projectId, "archived": None}, {"$set": patch}, session=tx
                )
                if not updated.matched_count:
                    raise missing()
                action = "project.archived" if isinstance(body, Archive) else "project.renamed"
                target_name = body.projectId
            else:
                target_name = str(uuid4())
                await db.projects.insert_one(
                    {**scope, "_id": target_name, "name": body.name, "created_at": now()}, session=tx
                )
                action = "project.created"
        elif isinstance(body, Rename):
            await db.workspaces.update_one({"_id": wid}, {"$set": {"name": body.name}}, session=tx)
            action = "workspace.renamed"
        elif isinstance(body, Cancel):
            inv = await db.invitations.find_one_and_delete(
                {**scope, "_id": body.invitationId}, session=tx
            )
            if not inv:
                raise missing()
            if inv["role"] == "admin":
                require(actor.role, "transfer")
            target_name = inv["username"]
            action = "invitation.revoked"
        elif isinstance(body, (Invitation, MemberChange, Transfer)):
            target = await db.users.find_one(
                {"username_key": body.username.lower(), "status": "active"}, {"username": 1}, session=tx
            )
            if not target:
                raise missing()
            target_name = target["username"]
            if isinstance(body, Invitation):
                if body.role == "admin":
                    require(actor.role, "transfer")
                key = {**scope, "recipient": target["_id"]}
                if await db.members.find_one(
                    {**scope, "user_id": target["_id"]}, session=tx
                ) or await db.invitations.find_one({**key, "expires_at": {"$gt": now()}}, session=tx):
                    raise conflict()
                await db.invitations.delete_one(key, session=tx)
                await db.invitations.insert_one(
                    {
                        **key,
                        "_id": str(uuid4()),
                        "username": target_name,
                        "issued_by": uid,
                        "sender": user["username"],
                        "role": body.role,
                        "expires_at": now() + timedelta(days=7),
                    },
                    session=tx,
                )
                action, role = "invitation.sent", body.role
            else:
                action, role = await change_member(db, tx, scope, actor, body, target, uid)
        elif isinstance(body, ArchiveTeam):
            require(actor.role, "delete")
            await db.workspaces.update_one({"_id": wid}, {"$set": {"archived": now()}}, session=tx)
            await db.invitations.delete_many(scope, session=tx)
            action = "workspace.archived"
        else:
            raise Problem(403, "access.denied")
        await record(db, tx, user, action, workspace=wid, target=target_name, role=role)

    await store.transaction(write)
