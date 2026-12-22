"""Only private chats already linked by Telegram OIDC can receive notifications."""

import hmac
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader
from pymongo.errors import DuplicateKeyError

from zeroone_delivery.core.audit import record
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.identity.models import Input
from zeroone_delivery.identity.routes import Member, accounts, api_router
from zeroone_delivery.identity.service import now
from zeroone_delivery.workspaces.service import conflict

router = api_router()


class ChatPreference(Input):
    enabled: bool
    revision: int = 0


async def chat(db, tx, uid, client):
    return await db.external_ids.find_one(
        {"provider": "telegram", "client": client, "user_id": uid, "chat_ready": True}, session=tx
    )


@router.post("/notifications/telegram", operation_id="telegramPreference", status_code=204)
async def preference(request: Request, session: Member, body: ChatPreference) -> None:
    store = accounts(request)
    client = request.app.state.settings.connections.telegram.client_id

    async def write(tx):
        user = await store.guard(tx, session)
        row = await chat(store.db, tx, user["_id"], client)
        if not row or body.revision != user.get("channels_revision", 0):
            raise conflict()
        await store.db.users.update_one(
            {"_id": user["_id"]}, {"$inc": {"channels_revision": 1}}, session=tx
        )
        await store.db.external_ids.update_one(
            {"_id": row["_id"]}, {"$set": {"notify": body.enabled}}, session=tx
        )
        await record(store.db, tx, user, "notifications.changed", target="telegram")

    await store.transaction(write)


@router.post("/hooks/telegram", operation_id="telegramUpdate", status_code=204)
async def update(
    request: Request,
    body: dict,
    token: Annotated[
        str | None, Depends(APIKeyHeader(name="X-Telegram-Bot-Api-Secret-Token", auto_error=False))
    ],
) -> None:
    cfg = request.app.state.settings.connections
    tokens = request.headers.getlist("x-telegram-bot-api-secret-token")
    if (
        len(tokens) != 1
        or not token
        or not hmac.compare_digest(token.encode(), cfg.webhook_secret.get_secret_value().encode())
    ):
        raise Problem(403, "access.denied")
    message = body.get("message")
    if not isinstance(message, dict) or message.get("text") not in ("/start", "/stop"):
        return
    sender = message.get("from")
    target = message.get("chat")
    update_id = body.get("update_id")
    stamp = message.get("date")
    if not isinstance(sender, dict) or not isinstance(target, dict) or target.get("type") != "private":
        return
    uid = sender.get("id")
    if (
        type(uid) is not int
        or not 0 < uid < 2**53
        or target.get("id") != uid
        or sender.get("is_bot")
        or type(update_id) is not int
        or not 0 <= update_id < 2**53
        or type(stamp) is not int
        or not -30 <= now().timestamp() - stamp <= 86400
    ):
        return
    store = accounts(request)
    client = cfg.telegram.client_id

    async def apply(tx):
        await store.db.telegram_updates.insert_one(
            {"_id": client + ":" + str(update_id), "expires_at": now() + timedelta(days=2)}, session=tx
        )
        row = await store.db.external_ids.find_one(
            {"provider": "telegram", "client": client, "telegram_id": uid}, session=tx
        )
        if not row or (stamp, update_id) <= tuple(row.get("last_update", [-1, -1])):
            return
        enabled = message["text"] == "/start"
        changes = {"chat_ready": enabled, "last_update": [stamp, update_id]}
        if not enabled:
            changes["notify"] = False
            await store.db.users.update_one(
                {"_id": row["user_id"]}, {"$inc": {"channels_revision": 1}}, session=tx
            )
        await store.db.external_ids.update_one({"_id": row["_id"]}, {"$set": changes}, session=tx)

    try:
        await store.transaction(apply)
    except DuplicateKeyError:
        return
