"""Only fixed Telegram Bot API methods. No token in application errors or logging URLs."""

import asyncio
import re

import httpx

from zeroone_delivery.core.errors import Problem


class Rejected(Problem):
    def __init__(self):
        super().__init__(422, "bot.rejected")


class Unavailable(Problem):
    def __init__(self):
        super().__init__(503, "integration.offline")


async def call(token, method, **params):
    try:
        # Direct transport avoids logging a URL containing the bot credential.
        async with asyncio.timeout(10), httpx.AsyncHTTPTransport(trust_env=False) as transport:
            req = httpx.Request("POST", f"https://api.telegram.org/bot{token}/{method}", json=params)
            response = await transport.handle_async_request(req)
            try:
                await response.aread()
            finally:
                await response.aclose()
            if response.status_code in (401, 403) or (method == "getMe" and response.status_code == 404):
                raise Rejected
            if response.status_code == 400:
                raise Rejected
            if response.status_code != 200:
                raise Unavailable
            data = response.json()
            if (
                not isinstance(data, dict)
                or data.get("ok") is not True
                or not isinstance(data.get("result"), dict)
            ):
                raise Unavailable
            return data["result"]

    except (TimeoutError, httpx.HTTPError, ValueError, TypeError, AttributeError):
        raise Unavailable from None


async def check(token, chat):
    if not re.fullmatch(r"[1-9][0-9]{2,18}:[a-zA-Z0-9_-]{30,100}", token) or not re.fullmatch(
        r"-[0-9]{1,18}|@[a-zA-Z0-9_]{3,64}", chat
    ):
        raise Rejected
    bot = await call(token, "getMe")
    uid = bot.get("id")
    if type(uid) is not int or uid <= 0 or bot.get("is_bot") is not True:
        raise Unavailable
    target = await call(token, "getChat", chat_id=chat)
    if not target.get("type"):
        raise Unavailable
    if target["type"] != "channel":
        raise Rejected
    if (
        type(target.get("id")) is not int
        or target["id"] >= 0
        or not isinstance(target.get("title"), str)
    ):
        raise Unavailable
    external = str(target["id"])
    if not chat.startswith("@") and external != chat:
        raise Rejected
    member = await call(token, "getChatMember", chat_id=external, user_id=uid)
    if member.get("user", {}).get("id") != uid or not member.get("status"):
        raise Unavailable
    if member["status"] != "administrator" or member.get("can_post_messages") is not True:
        raise Rejected
    label = " ".join(target["title"].split())
    handle = target.get("username")
    if (
        not label
        or token in label
        or (handle is not None and not re.fullmatch(r"[A-Za-z0-9_]+", handle))
    ):
        raise Unavailable

    if str(uid) != token.split(":")[0] or len(label) > 255:
        raise Rejected
    return external, str(uid), label
