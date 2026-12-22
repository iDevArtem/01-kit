from datetime import UTC, datetime

from pydantic import BaseModel


class Event(BaseModel):
    at: datetime
    action: str
    actor: str
    target: str | None = None
    role: str | None = None


async def record(db, tx, user, action, *, workspace=None, target=None, role=None):
    """Fixed allowlist: never persist request bodies, email, keys or credentials."""
    await db.events.insert_one(
        {
            "actor_id": user["_id"],
            "actor": user["username"],
            "at": datetime.now(UTC),
            "workspace_id": workspace,
            "action": action,
            "target": target,
            "role": role,
        },
        session=tx,
    )


async def history(db, tx, **scope):
    return [
        Event.model_validate(row)
        async for row in db.events.find(scope, session=tx).sort([("at", -1), ("_id", -1)]).limit(40)
    ]
