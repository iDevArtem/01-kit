from datetime import UTC, datetime
from typing import Literal

from zeroone_delivery.core.errors import Problem

type Assignable = Literal["admin", "editor", "viewer"]
type Role = Literal["owner", "admin", "editor", "viewer"]
ROLE_PERMISSIONS = {
    "owner": frozenset({"read", "write", "manage", "transfer", "delete"}),
    "admin": frozenset({"read", "write", "manage"}),
    "editor": frozenset({"read", "write"}),
    "viewer": frozenset({"read"}),
}


def role_can(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, ())


def require(role, permission):
    if not role_can(role, permission):
        raise Problem(403, "access.denied")


async def create_space(db, tx, user, wid, name="", *, personal=False):
    uid = user["_id"]
    stamp = datetime.now(UTC)
    row = {
        "_id": wid,
        "owner_id": uid,
        "personal": personal,
        "name": name,
        "version": 1,
        "created_at": stamp,
    }
    if personal:
        row["personal_for"] = uid
    await db.workspaces.insert_one(row, session=tx)
    await db.members.insert_one(
        {"workspace_id": wid, "user_id": uid, "role": "owner", "status": "active", "created_at": stamp},
        session=tx,
    )


def personal_id(uid):
    return "personal-" + uid


async def personal_workspace(db, tx, user):
    await create_space(db, tx, user, personal_id(user["_id"]), personal=True)
