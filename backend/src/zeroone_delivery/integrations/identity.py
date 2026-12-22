"""Explicit linking to a password account. Provider email never identifies a user."""

import secrets
from datetime import timedelta
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, Request, Response
from pydantic import BaseModel, Field, SecretStr
from pymongo.errors import DuplicateKeyError

from zeroone_delivery.core.audit import record
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.limits import FACTOR, Window
from zeroone_delivery.identity.factors import proof
from zeroone_delivery.identity.models import Input, SignedIn
from zeroone_delivery.identity.reauth import check_password, confirm
from zeroone_delivery.identity.routes import (
    Guest,
    Member,
    Reader,
    accounts,
    api_router,
    command,
    cookie,
    device,
    peer,
)
from zeroone_delivery.identity.security import Reauth
from zeroone_delivery.identity.service import live, now, profile
from zeroone_delivery.identity.sessions import Session, new_session

from .mini import validate_init_data
from .oidc import Oidc

router = api_router("/external")
mini_router = api_router("/external")
type ProviderId = Literal["google", "telegram"]
FLOW = Window("external:ip", 30, 60)


class LoginStart(Input):
    provider: ProviderId


class LinkStart(LoginStart, Reauth):
    pass


class Authorization(BaseModel):
    authorizationUrl: str


class ProviderCode(Input):
    state: str = Field(pattern=r"^[a-zA-Z0-9_-]{43}$")
    code: SecretStr = Field(min_length=1, max_length=4096)


class MiniData(Input):
    initData: SecretStr = Field(min_length=1, max_length=12000)


class LoginGrant(Input):
    ticket: SecretStr = Field(min_length=43, max_length=43)
    factor: SecretStr | None = Field(default=None, max_length=64)


class ExternalResult(BaseModel):
    linked: bool
    ticket: str | None = Field(repr=False)
    twoFactor: bool


class LinkedAccounts(BaseModel):
    username: str
    providers: list[ProviderId]
    reconnect: list[ProviderId]


def provider(request, name):
    config = request.app.state.settings
    if not getattr(config.modules, name):
        raise Problem(404, "access.missing")
    cfg = getattr(config.connections, name)
    return Oidc(
        name, config.origin, cfg.client_id, cfg.client_secret.get_secret_value(), request.app.state.pkce
    )


def denied():
    return Problem(401, "external.invalid")


@router.get("", operation_id="linkedProviders")
async def linked(request: Request, session: Reader) -> LinkedAccounts:
    store = accounts(request)

    async def read(tx):
        user = await store.guard(tx, session, write=False)
        current, stale = [], []
        async for row in store.db.external_ids.find({"user_id": user["_id"]}, session=tx):
            name = row["provider"]
            if getattr(store.modules, name):
                client = getattr(request.app.state.settings.connections, name)
                (current if row.get("client") == client.client_id else stale).append(name)
        return LinkedAccounts(username=user["username"], providers=current, reconnect=stale)

    return await store.transaction(read)


async def start(request, session, body, link):
    client = provider(request, body.provider)
    store = accounts(request)
    await store.limits.take(FLOW, peer(request), now())
    if link:
        password = await check_password(store, session, body)
    state = secrets.token_urlsafe(32)
    sid = session.document["_id"]
    key = store.keys.digest(state)
    url, sealed = client.prepare(sid, key, state)

    async def save(tx):
        if link:
            user = await store.guard(tx, session)
            await confirm(store, tx, user, body, password)
            if await store.db.external_ids.find_one(
                {"user_id": user["_id"], "provider": body.provider}, session=tx
            ):
                raise Problem(409, "external.used")
        await store.db.auth_flows.insert_one(
            {
                "_id": key,
                "session": sid,
                "epoch": session.document["epoch"],
                "provider": body.provider,
                "op": "link" if link else "login",
                "client": client.client_id,
                "sealed": sealed,
                "expires_at": now() + timedelta(minutes=5),
            },
            session=tx,
        )

    await store.transaction(save)
    return Authorization(authorizationUrl=url)


@router.post("/start", operation_id="startExternalLogin")
async def begin(request: Request, session: Guest, body: LoginStart) -> Authorization:
    return await start(request, session, body, False)


@router.post("/link", operation_id="startExternalLink")
async def link(request: Request, session: Member, body: LinkStart) -> Authorization:
    return await start(request, session, body, True)


async def grant(store, session, lookup, replay=None):
    token = secrets.token_urlsafe(32)
    db = store.db

    async def create(tx):
        identity = await db.external_ids.find_one(lookup, session=tx)
        if not identity or "user_id" in session.document:
            raise denied()
        user = await db.users.find_one({"_id": identity["user_id"], "status": "active"}, session=tx)
        if not user or not await db.sessions.find_one(live(session.document, now()), session=tx):
            raise denied()
        if replay:
            await db.auth_flows.insert_one(
                {"_id": "mini:" + replay, "expires_at": now() + timedelta(minutes=6)}, session=tx
            )
        await db.auth_flows.insert_one(
            {
                "_id": store.keys.digest(token),
                "session": session.document["_id"],
                "op": "grant",
                "mini": replay is not None,
                "epoch": user["auth_epoch"],
                "identity": identity["_id"],
                "user_id": user["_id"],
                "provider": identity["provider"],
                "expires_at": now() + timedelta(minutes=2),
            },
            session=tx,
        )
        return ExternalResult(linked=False, ticket=token, twoFactor=bool(user.get("totp")))

    try:
        return await store.transaction(create)
    except DuplicateKeyError:
        raise denied() from None


@router.post("/finish", operation_id="completeExternal")
async def finish(
    request: Request, session: Annotated[Session, Depends(command)], body: ProviderCode
) -> ExternalResult:
    store = accounts(request)
    sid = session.document["_id"]
    await store.limits.take(FLOW, peer(request), now())
    row = await store.db.auth_flows.find_one_and_delete(
        {
            "_id": store.keys.digest(body.state),
            "session": sid,
            "op": "link" if "user_id" in session.document else "login",
            "epoch": session.document["epoch"],
            "expires_at": {"$gt": now()},
        }
    )
    if not row:
        raise denied()
    client = provider(request, row["provider"])
    if row["client"] != client.client_id:
        raise denied()
    subject, telegram_id = await client.exchange(
        sid, row["_id"], row["sealed"], body.code.get_secret_value()
    )
    identity = {"provider": row["provider"], "subject": subject, "client": client.client_id}
    if telegram_id is not None:
        identity["telegram_id"] = telegram_id
    if row["op"] == "login":
        return await grant(store, session, identity)

    async def bind(tx):
        user = await store.guard(tx, session)
        if row["expires_at"] <= now():
            raise denied()
        await store.db.external_ids.insert_one(
            {**identity, "_id": uuid4().hex, "user_id": user["_id"], "created_at": now()}, session=tx
        )
        await record(store.db, tx, user, "external.linked", target=row["provider"])
        return ExternalResult(linked=True, ticket=None, twoFactor=False)

    try:
        return await store.transaction(bind)
    except DuplicateKeyError:
        raise Problem(409, "external.used") from None


@mini_router.post("/mini", operation_id="startMiniAppLogin")
async def mini(request: Request, session: Guest, body: MiniData) -> ExternalResult:
    store = accounts(request)
    await store.limits.take(FLOW, peer(request), now())
    cfg = request.app.state.settings.connections
    try:
        signed = validate_init_data(body.initData.get_secret_value(), cfg.bot_token.get_secret_value())
        uid = signed["user"]["id"]
        if type(uid) is not int or not 0 < uid < 2**53 or signed["user"].get("is_bot"):
            raise ValueError()
    except (ValueError, KeyError, TypeError, OverflowError):
        raise denied() from None
    return await grant(
        store,
        session,
        {"provider": "telegram", "client": cfg.telegram.client_id, "telegram_id": uid},
        signed["hash"],
    )


@router.post("/login", operation_id="externalLogin")
async def login(request: Request, response: Response, session: Guest, body: LoginGrant) -> SignedIn:
    store = accounts(request)
    db = store.db
    await store.limits.take(FLOW, peer(request), now())
    lookup = {
        "_id": store.keys.digest(body.ticket.get_secret_value()),
        "op": "grant",
        "session": session.document["_id"],
    }
    pending = await db.auth_flows.find_one(lookup)
    if not pending or (pending.get("mini") and not store.modules.miniApp):
        raise denied()
    client = provider(request, pending["provider"])
    reservation = None
    if body.factor:
        reservation = await store.limits.take(FACTOR, pending["user_id"], now())

    async def create(tx):
        row = await db.auth_flows.find_one_and_delete(
            {**lookup, "expires_at": {"$gt": now()}}, session=tx
        )
        if not row:
            raise denied()
        identity = await db.external_ids.find_one(
            {"_id": row["identity"], "client": client.client_id}, session=tx
        )
        if not identity:
            raise denied()
        user = await db.users.find_one(
            {"_id": identity["user_id"], "status": "active", "auth_epoch": row["epoch"]}, session=tx
        )
        if not user:
            raise denied()
        changes = proof(store, user, body.factor)
        if reservation:
            await store.limits.release(reservation, session=tx)
        issued = new_session(store.keys, now(), user_id=user["_id"], epoch=user["auth_epoch"])
        issued.document["device"] = device(request)
        issued.document["identity"] = identity["_id"]
        await db.users.update_one(
            {"_id": user["_id"]}, {"$set": {**changes, "last_login_at": now()}}, session=tx
        )
        await store.consume(tx, session)
        await db.sessions.insert_one(issued.document, session=tx)
        await record(db, tx, user, "login", target=row["provider"])
        return issued, profile(user)

    issued, user = await store.transaction(create)
    cookie(request, response, issued)
    return SignedIn(registration=store.registration, csrfToken=issued.csrf, user=user)


@router.post("/unlink", operation_id="unlinkExternal", status_code=204)
async def unlink(request: Request, session: Member, body: LinkStart) -> None:
    store = accounts(request)
    provider(request, body.provider)
    password = await check_password(store, session, body)

    async def remove(tx):
        user = await store.guard(tx, session)
        await confirm(store, tx, user, body, password)
        uid = user["_id"]
        identity = await store.db.external_ids.find_one_and_delete(
            {"user_id": uid, "provider": body.provider}, session=tx
        )
        if not identity:
            raise Problem(404, "access.missing")
        # Revoke other sessions issued by this identity and serialize with concurrent sign-ins.
        await store.db.users.update_one({"_id": uid}, {"$inc": {"identity_revision": 1}}, session=tx)
        await store.db.sessions.delete_many(
            {"user_id": uid, "identity": identity["_id"], "_id": {"$ne": session.document["_id"]}},
            session=tx,
        )
        await record(store.db, tx, user, "external.unlinked", target=body.provider)

    await store.transaction(remove)
