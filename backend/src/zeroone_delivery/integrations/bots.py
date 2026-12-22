"""One managed channel per workspace. This is separate from the product's login bot."""

from uuid import uuid4

from fastapi import Request
from pydantic import Field, SecretStr

from zeroone_delivery.core.audit import record
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.limits import Window
from zeroone_delivery.identity.models import Input
from zeroone_delivery.identity.reauth import check_password, confirm
from zeroone_delivery.identity.routes import Member, Reader, accounts, api_router
from zeroone_delivery.identity.security import Reauth
from zeroone_delivery.identity.service import now
from zeroone_delivery.jobs.queue import enqueue
from zeroone_delivery.workspaces.models import Identifier
from zeroone_delivery.workspaces.service import conflict

from . import telegram
from .access import current, manage
from .crypto import Envelope, seal, unseal

router = api_router("/bots")
CHECK = Window("bot:action", 20, 60)


class BotRef(Input):
    workspaceId: Identifier
    revision: int = Field(ge=0, le=2**53 - 1)


class ConnectBot(BotRef, Reauth):
    token: SecretStr = Field(min_length=1, max_length=128)
    channel: str = Field(min_length=1, max_length=65)


class ChannelTest(BotRef):
    requestId: str = Field(pattern="^[a-f0-9]{32}$")


class BotStatus(BotRef):
    username: str
    channel: str | None
    label: str | None


def view(user, wid, row):
    return BotStatus(
        username=user["username"],
        workspaceId=wid,
        revision=row["revision"] if row else 0,
        channel=row.get("channel") if row else None,
        label=row.get("label") if row else None,
    )


def binding(row):
    return (
        row["_id"],
        "telegram",
        row["workspace_id"] + ":" + row["bot"] + ":" + row["channel"],
        row["revision"],
    )


def decrypt(cfg, row):
    try:
        return unseal(cfg, Envelope(**row["secret"]), *binding(row)).get_secret_value()
    except ValueError:
        raise Problem(503, "integration.offline") from None


@router.get("", operation_id="getBot")
async def status(request: Request, session: Reader) -> BotStatus:
    store = accounts(request)

    async def read(tx):
        user, space, _ = await current(store, tx, session)
        row = await store.db.connections.find_one(
            {"workspace_id": space["_id"]}, {"secret": 0}, session=tx
        )
        return view(user, space["_id"], row)

    return await store.transaction(read)


async def guarded(store, tx, session, body, *, write):
    user = await store.guard(tx, session, write=write)
    await manage(store.db, tx, user["_id"], body.workspaceId, write=write)
    row = await store.db.connections.find_one({"workspace_id": body.workspaceId}, session=tx)
    if (row["revision"] if row else 0) != body.revision:
        raise conflict()
    if not isinstance(body, ConnectBot) and not (row and "secret" in row):
        raise conflict()
    return user, row


@router.post("", operation_id="connectBot")
async def connect(request: Request, session: Member, body: ConnectBot) -> BotStatus:
    store = accounts(request)
    cfg = request.app.state.settings.connections
    await store.transaction(lambda tx: guarded(store, tx, session, body, write=False))
    password = await check_password(store, session, body)
    token = body.token.get_secret_value()
    if cfg.telegram and token.split(":")[0] == cfg.telegram.client_id:
        raise telegram.Rejected()
    channel, bot, label = await telegram.check(token, body.channel)

    async def save(tx):
        user, old = await guarded(store, tx, session, body, write=True)
        await confirm(store, tx, user, body, password)
        if old and "secret" in old and (old["bot"] != bot or old["channel"] != channel):
            raise conflict()
        row = {
            "_id": old["_id"] if old else uuid4().hex,
            "workspace_id": body.workspaceId,
            "revision": body.revision + 1,
            "bot": bot,
            "channel": channel,
            "label": label,
        }
        row["secret"] = seal(cfg, body.token, *binding(row)).model_dump()
        await store.db.connections.replace_one({"_id": row["_id"]}, row, upsert=True, session=tx)
        await record(store.db, tx, user, "bot.connected", workspace=body.workspaceId, target=row["_id"])
        return view(user, body.workspaceId, row)

    return await store.transaction(save)


@router.post("/check", operation_id="checkBot", status_code=204)
async def check(request: Request, session: Member, body: BotRef) -> None:
    store = accounts(request)
    await store.limits.take(CHECK, session.document["user_id"], now())
    _, row = await store.transaction(lambda tx: guarded(store, tx, session, body, write=False))
    token = decrypt(request.app.state.settings.connections, row)
    await telegram.check(token, row["channel"])


@router.post("/disconnect", operation_id="disconnectBot", status_code=204)
async def disconnect(request: Request, session: Member, body: BotRef) -> None:
    store = accounts(request)

    async def drop(tx):
        user, row = await guarded(store, tx, session, body, write=True)
        await store.db.connections.replace_one(
            {"_id": row["_id"]},
            {"workspace_id": body.workspaceId, "revision": row["revision"] + 1},
            session=tx,
        )
        await record(
            store.db, tx, user, "bot.disconnected", workspace=body.workspaceId, target=row["_id"]
        )

    await store.transaction(drop)


@router.post("/test", operation_id="testChannel", status_code=204)
async def test_channel(request: Request, session: Member, body: ChannelTest) -> None:
    store = accounts(request)
    db = store.db
    await store.limits.take(CHECK, session.document["user_id"], now())

    async def queue(tx):
        user, row = await guarded(store, tx, session, body, write=True)
        target = row["_id"] + "-" + str(body.revision) + "-" + body.requestId
        job_id = "channel:" + target
        if await db.jobs.find_one({"_id": job_id}, session=tx):
            return
        await enqueue(db, tx, "channel", target)
        await db.jobs.update_one(
            {"_id": job_id},
            {
                "$set": {
                    "workspace_id": body.workspaceId,
                    "revision": body.revision,
                    "user_id": user["_id"],
                    "connection_id": row["_id"],
                }
            },
            session=tx,
        )
        await record(db, tx, user, "bot.queued", workspace=body.workspaceId, target=row["_id"])

    await store.transaction(queue)


async def channel_delivery(db, tx, job, cfg):
    uid = job["user_id"]
    user = await db.users.find_one({"_id": uid, "status": "active"}, session=tx)
    if not user:
        return
    try:
        await manage(db, tx, uid, job["workspace_id"])
    except Problem as exc:
        if exc.status in (403, 404):
            return
        raise
    row = await db.connections.find_one(
        {
            "_id": job["connection_id"],
            "workspace_id": job["workspace_id"],
            "revision": job["revision"],
            "secret": {"$exists": True},
        },
        session=tx,
    )
    if row:
        text = {"en": "Channel connected", "ru": "Канал подключён", "uk": "Канал підключено"}[
            user["locale"]
        ]
        return decrypt(cfg, row), row["channel"], text
