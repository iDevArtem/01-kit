from datetime import UTC, datetime
from typing import Annotated

from fastapi import Request
from pydantic import BaseModel, Field, model_validator

from zeroone_delivery.core.audit import record
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.identity.models import Input
from zeroone_delivery.identity.routes import Member, Reader, accounts, api_router
from zeroone_delivery.integrations.chat import chat

from .delivery import Event, render

Key = Annotated[str, Field(pattern="^[a-f0-9]{32}$")]

router = api_router("/notifications")


class Channels(Input):
    revision: int = Field(default=0, ge=0)
    inApp: bool | None = None
    emailEnabled: bool | None = None

    @model_validator(mode="after")
    def nonempty(self):
        if self.inApp is None and self.emailEnabled is None:
            raise ValueError("No channels selected")
        return self


class Seen(Input):
    id: Key | None


class Message(BaseModel):
    id: str
    text: str
    createdAt: datetime
    read: bool


class Unread(BaseModel):
    username: str
    unread: int


class Inbox(Unread):
    revision: int
    items: list[Message]
    inApp: bool
    emailEnabled: bool
    verified: bool
    localMail: bool
    telegramReady: bool
    telegramEnabled: bool
    older: str | None


@router.get("/unread", operation_id="countUnread")
async def count(request: Request, session: Reader) -> Unread:
    store = accounts(request)

    async def read(tx):
        user = await store.guard(tx, session, write=False)
        total = await store.db.notifications.count_documents(
            {"user_id": user["_id"], "read_at": None}, session=tx
        )
        return Unread(username=user["username"], unread=total)

    return await store.transaction(read)


@router.get("", operation_id="getInbox")
async def inbox(request: Request, session: Reader, before: Key | None = None) -> Inbox:
    store = accounts(request)
    notes = store.db.notifications

    async def read(tx):
        user = await store.guard(tx, session, write=False)
        owner = {"user_id": user["_id"]}
        query = owner.copy()
        if before:
            cursor = await notes.find_one({**owner, "_id": before}, session=tx)
            if not cursor:
                raise Problem(404, "access.missing")
            stamp = cursor["created_at"]
            query["$or"] = [
                {"created_at": {"$lt": stamp}},
                {"created_at": stamp, "_id": {"$lt": before}},
            ]
        rows = (
            await notes.find(query, session=tx)
            .sort([("created_at", -1), ("_id", -1)])
            .limit(31)
            .to_list()
        )
        items = [
            Message(
                id=row["_id"],
                text=render(Event(**row["event"]), user["locale"]),
                createdAt=row["created_at"],
                read=row["read_at"] is not None,
            )
            for row in rows[:30]
        ]
        verified = store.modules.accountEmail and bool(user.get("email"))
        cfg = request.app.state.settings
        linked = (
            await chat(store.db, tx, user["_id"], cfg.connections.telegram.client_id)
            if cfg.modules.telegramDelivery
            else None
        )
        return Inbox(
            revision=user.get("channels_revision", 0),
            telegramReady=bool(linked),
            telegramEnabled=bool(linked and linked.get("notify")),
            username=user["username"],
            items=items,
            older=items[-1].id if len(rows) > 30 else None,
            unread=await notes.count_documents({**owner, "read_at": None}, session=tx),
            inApp=user.get("in_app", True),
            localMail=request.app.state.settings.smtp is None,
            emailEnabled=verified
            and user.get("email_enabled", False)
            and user.get("email_driver") == request.app.state.settings.email_driver,
            verified=verified,
        )

    return await store.transaction(read)


@router.post("/read", operation_id="markRead", status_code=204)
async def mark_read(request: Request, session: Member, body: Seen) -> None:
    store = accounts(request)

    async def write(tx):
        user = await store.guard(tx, session)
        query = {"user_id": user["_id"], "read_at": None}
        if body.id:
            query["_id"] = body.id
        await store.db.notifications.update_many(
            query, {"$set": {"read_at": datetime.now(UTC)}}, session=tx
        )

    await store.transaction(write)


@router.post("/channels", operation_id="editChannels", status_code=204)
async def edit_channels(request: Request, session: Member, body: Channels) -> None:
    store = accounts(request)

    async def write(tx):
        user = await store.guard(tx, session)
        if body.revision != user.get("channels_revision", 0):
            raise Problem(409, "profile.conflict")
        changes = {}
        if body.inApp is not None:
            changes["in_app"] = body.inApp
        if body.emailEnabled is not None:
            if body.emailEnabled and (not user.get("email") or not store.modules.accountEmail):
                raise Problem(409, "email.required")
            changes.update(
                email_enabled=body.emailEnabled, email_driver=request.app.state.settings.email_driver
            )
        await store.db.users.update_one(
            {"_id": user["_id"]},
            {"$set": changes, "$inc": {"channels_revision": 1}},
            session=tx,
        )
        await record(store.db, tx, user, "notifications.changed")

    await store.transaction(write)
