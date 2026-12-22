import json
import secrets
import time
from base64 import b64encode
from uuid import uuid4

import httpx
import pytest
from conftest import browser, credentials, register
from test_files import info, upload
from test_teams import state

from product.worker import Worker
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.features import features, load_connections
from zeroone_delivery.integrations.bots import decrypt

M = features({"profile": "extended"})
ENV = {
    "KIT_GOOGLE_CLIENT_ID": "example",
    "KIT_GOOGLE_CLIENT_SECRET": secrets.token_urlsafe(32),
    "KIT_TELEGRAM_CLIENT_ID": "12345",
    "KIT_TELEGRAM_CLIENT_SECRET": secrets.token_urlsafe(32),
    "KIT_TELEGRAM_BOT_TOKEN": "12345:" + secrets.token_urlsafe(32),
    "KIT_TELEGRAM_WEBHOOK_SECRET": secrets.token_urlsafe(32),
    "KIT_CONNECTION_KEYS": json.dumps({"k1": b64encode(secrets.token_bytes(32)).decode()}),
    "KIT_CONNECTION_KEY_ID": "k1",
}
CFG = load_connections(M, ENV)
pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.parametrize("app", [{"modules": M, "connections": CFG}], indirect=True),
]


@pytest.fixture
def remote(monkeypatch):
    sent = []

    async def respond(self, request):
        assert request.url.host == "api.telegram.org"
        method = request.url.path.split("/")[-1]
        if method == "sendMessage":
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})
        values = {
            "getMe": {"id": 55555, "is_bot": True},
            "getChat": {"type": "channel", "id": -12234, "title": "Example"},
            "getChatMember": {
                "status": "administrator",
                "user": {"id": 55555},
                "can_post_messages": True,
            },
        }
        return httpx.Response(200, json={"ok": True, "result": values[method]})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", respond)
    return sent


async def test_extended_encrypted_connection_rotate_and_remove(app, db, remote):
    async with browser(app) as a, browser(app) as b:
        account = credentials()
        await register(a, account)
        other = credentials("another")
        await register(b, other)
        cfg = (await a.get("/api/features")).json()
        assert cfg == M.model_dump() and "secret" not in str(cfg)
        wid = (await state(a))["current"]["id"]
        token = "55555:" + secrets.token_urlsafe(32)
        body = {
            "workspaceId": wid,
            "revision": 0,
            "password": account["password"],
            "channel": "@example",
            "token": token,
        }
        assert (
            await b.post("/api/bots", json={**body, "password": other["password"]})
        ).status_code == 404
        result = await a.post("/api/bots", json=body)
        assert result.is_success, result.text
        assert token not in result.text and result.json()["revision"] == 1
        row = await db.connections.find_one({})
        assert token not in str(row) and decrypt(CFG, row) == token
        for key in ["revision", "_id", "workspace_id", "channel"]:
            with pytest.raises(Problem):
                decrypt(CFG, {**row, key: "other"})
        ref = {"workspaceId": wid, "revision": 1}
        assert (await a.post("/api/bots/check", json=ref)).is_success
        worker = Worker(db, app.state.settings, app.state.storage)
        test = {**ref, "requestId": uuid4().hex}
        assert (await a.post("/api/bots/test", json=test)).is_success
        assert (await a.post("/api/bots/test", json=test)).is_success
        assert await worker.once() and not await worker.once()
        assert len(remote) == 1 and remote[0]["chat_id"] == "-12234"
        assert (await a.post("/api/bots/test", json={**ref, "requestId": uuid4().hex})).is_success
        changed = "55555:" + secrets.token_urlsafe(32)
        assert (await a.post("/api/bots", json={**body, **ref, "token": changed})).is_success
        assert decrypt(CFG, await db.connections.find_one({})) == changed
        assert await worker.once() and len(remote) == 1
        assert (await a.post("/api/bots/disconnect", json=ref)).status_code == 409
        assert (await a.post("/api/bots/disconnect", json={**ref, "revision": 2})).is_success
        assert "secret" not in await db.connections.find_one({})
        assert token not in str(await db.events.find({}).to_list())


async def test_webhook_opt_in_delivery_and_stop(app, db, remote):
    async with browser(app) as c:
        await register(c, credentials())
        uid = (await db.users.find_one({}))["_id"]
        await db.external_ids.insert_one(
            {
                "_id": "id",
                "provider": "telegram",
                "client": "12345",
                "subject": "some",
                "user_id": uid,
                "telegram_id": 456,
            }
        )
        wid = (await state(c))["current"]["id"]
        path = "/api/hooks/telegram"
        url = "/api/notifications/telegram"
        event = {
            "update_id": 11,
            "message": {
                "from": {"id": 456},
                "chat": {"id": 456, "type": "private"},
                "text": "/start",
                "date": int(time.time()),
            },
        }
        assert (await c.post(path, json=event)).status_code == 403
        assert (await c.post(url, json={"enabled": True})).status_code == 409
        headers = {"X-Telegram-Bot-Api-Secret-Token": ENV["KIT_TELEGRAM_WEBHOOK_SECRET"]}
        for _ in range(2):
            assert (await c.post(path, json=event, headers=headers)).is_success
        assert await db.telegram_updates.count_documents({}) == 1
        assert not (await c.get("/api/notifications")).json()["telegramEnabled"]
        assert (await c.post(url, json={"enabled": True})).is_success
        await upload(c, info(wid, b"hello"), b"hello")
        worker = Worker(db, app.state.settings, app.state.storage)
        assert await worker.once() and await worker.once()
        assert len(remote) == 1 and remote[0]["chat_id"] == 456
        assert not await Worker(db, app.state.settings, app.state.storage).once()
        await upload(c, info(wid, b"two"), b"two")
        assert await worker.once()
        event.update(update_id=12)
        event["message"]["text"] = "/stop"
        assert (await c.post(path, json=event, headers=headers)).is_success
        assert await worker.once() and len(remote) == 1
        assert not (await c.get("/api/notifications")).json()["telegramReady"]
