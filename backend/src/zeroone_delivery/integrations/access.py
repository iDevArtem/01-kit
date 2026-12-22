from zeroone_delivery.workspaces.access import require
from zeroone_delivery.workspaces.service import accessible, current_context, missing, project


async def manage(db, tx, uid, wid, pid=None, *, write=False, issued_at=None):
    row, space = await accessible(db, tx, uid, wid, issued_at=issued_at)
    require(space.role, "manage")
    selected = await project(db, tx, wid, pid)
    if pid is not None and not selected:
        raise missing()
    if write:
        # Serialize with membership changes and project archival.
        await db.workspaces.update_one({"_id": wid}, {"$inc": {"credential_revision": 1}}, session=tx)
    return row, selected


async def current(store, tx, session):
    user = await store.guard(tx, session, write=False)
    row, space, selected = await current_context(store, tx, user)
    require(space.role, "manage")
    return user, row, selected
