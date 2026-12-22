from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Request
from pydantic import BaseModel, Field, SecretStr, field_validator
from pymongo.errors import DuplicateKeyError

from zeroone_delivery.core.audit import Event, history, record
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.limits import EMAIL, FACTOR, SECURITY

from .credentials import code_digest, create_code
from .factors import confirm, setup
from .mail import challenge, normalize_address
from .models import Input
from .reauth import check_password
from .reauth import confirm as confirm_identity
from .routes import Member, Reader, accounts, api_router
from .service import now
from .sessions import LIFETIME

router = api_router()
email_router = api_router()


class Device(BaseModel):
    id: str
    current: bool
    browser: str
    lastSeen: datetime
    created: datetime


class Security(BaseModel):
    version: int
    username: str
    timezone: str
    email: str | None
    pendingEmail: str | None
    localMail: bool
    twoFactor: bool
    remaining: int
    devices: list[Device]
    audit: list[Event]


class Reauth(Input):
    password: SecretStr = Field(min_length=1, max_length=512)
    factor: SecretStr | None = Field(default=None, max_length=64)


class ChangePassword(Reauth):
    newPassword: SecretStr = Field(min_length=1, max_length=512)


class Email(Reauth):
    address: str = Field(max_length=254)
    _normalize = field_validator("address")(normalize_address)


class Code(Input):
    code: SecretStr = Field(min_length=1, max_length=128)


class Setup(BaseModel):
    secret: str = Field(repr=False)
    image: str = Field(repr=False)


class BackupCodes(BaseModel):
    codes: list[str] = Field(repr=False)


class Zone(Input):
    version: int | None = Field(default=None, ge=1)
    timezone: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_+/\-]+$")


class Revoke(Input):
    deviceId: str | None = Field(default=None, max_length=64)


async def issue_signup_code(db, key):
    code = create_code()
    digest = code_digest(key, "signup", code)
    await db.signup_codes.insert_one({"_id": digest, "expires_at": now() + timedelta(days=1)})
    return code


@router.get("/security", operation_id="security")
async def security(request: Request, session: Reader) -> Security:
    store = accounts(request)
    db = store.db

    async def read(tx):
        user = await store.guard(tx, session, write=False)
        uid = user["_id"]
        pending = await db.challenges.find_one(
            {"_id": uid, "epoch": user["auth_epoch"], "expires_at": {"$gt": now()}}, session=tx
        )
        query = {
            "user_id": uid,
            "epoch": user["auth_epoch"],
            "expires_at": {"$gt": now()},
            "created_at": {"$gt": now() - LIFETIME},
        }
        devices = [
            Device(
                id=row["_id"],
                current=row["_id"] == session.document["_id"],
                browser=row.get("device", "Web"),
                lastSeen=row["last_seen_at"],
                created=row["created_at"],
            )
            async for row in db.sessions.find(query, session=tx).sort("last_seen_at", -1)
        ]
        return Security(
            version=user["version"],
            username=user["username"],
            email=user.get("email") if store.modules.accountEmail else None,
            pendingEmail=pending["email"] if pending and store.modules.accountEmail else None,
            localMail=store.mail.smtp is None,
            timezone=user.get("timezone", "UTC"),
            twoFactor=bool(user.get("totp")),
            remaining=len(user.get("backups", [])),
            devices=devices,
            audit=await history(db, tx, actor_id=uid, workspace_id=None),
        )

    return await store.transaction(read)


async def change(store, session, action, body):
    db = store.db
    sid = session.document["_id"]
    uid = session.document["user_id"]
    query = {"_id": uid}
    reauth = isinstance(body, Reauth)
    if isinstance(body, Code):
        await store.limits.take(SECURITY, uid, now())
    if reauth:
        expected = await check_password(store, session, body)
    if isinstance(body, ChangePassword):
        try:
            encoded = await store.passwords.hash(body.newPassword.get_secret_value())
        except ValueError:
            raise Problem(422, "auth.password") from None
    if isinstance(body, Email):
        await store.limits.take(EMAIL, uid, now())
    if isinstance(body, Code):
        reservation = await store.limits.take(FACTOR, uid, now())
    else:
        reservation = None

    async def apply(tx):
        user = await store.guard(tx, session)
        if reauth:
            await confirm_identity(store, tx, user, body, expected)
        changes = {}
        unset = {}
        result = None
        if action == "timezone.updated":
            if body.version is not None and body.version != user["version"]:
                raise Problem(409, "profile.conflict")
            changes.update(timezone=body.timezone, version=user["version"] + 1)
        elif action == "devices.revoked":
            selector = {"user_id": uid, "_id": {"$ne": sid}}
            if body.deviceId is not None:
                if body.deviceId == sid:
                    raise Problem(409, "auth.changed")
                selector["_id"] = body.deviceId
            removed = await db.sessions.delete_many(selector, session=tx)
            if not removed.deleted_count:
                raise Problem(404, "device.missing")
        elif action == "factor.started":
            if user.get("totp"):
                raise Problem(409, "auth.changed")
            result, changes = setup(store, user, sid)
        elif action == "factor.enabled":
            result, changes = confirm(store, user, sid, body.code.get_secret_value())
        elif action == "factor.disabled":
            if not user.get("totp"):
                raise Problem(409, "auth.changed")
            changes = {}
            unset = {"totp": "", "backups": "", "last_step": ""}
        elif action == "password.changed":
            changes["password_hash"] = encoded
        elif action == "email.requested":
            row, token = challenge(user, body.address, store.keys.recovery)
            await db.challenges.replace_one(query, row, upsert=True, session=tx)
            result = (token, user["locale"])
        elif action == "email.verified":
            digest = code_digest(store.keys.recovery, "email", body.code.get_secret_value())
            row = await db.challenges.find_one_and_delete(
                {**query, "epoch": user["auth_epoch"], "expires_at": {"$gt": now()}, "digest": digest},
                session=tx,
            )
            if not row:
                raise Problem(401, "email.invalid")
            changes["email"] = row["email"]
            changes["email_enabled"] = False
            changes["channels_revision"] = user.get("channels_revision", 0) + 1
        elif action == "email.removed":
            unset["email"] = ""
            changes["email_enabled"] = False
            changes["channels_revision"] = user.get("channels_revision", 0) + 1
            await db.challenges.delete_one(query, session=tx)
        else:
            raise ValueError("Unknown security action")
        if action in {
            "factor.enabled",
            "factor.disabled",
            "password.changed",
            "email.verified",
            "email.removed",
        }:
            # Fence concurrent password checks, pending setup and other devices.
            epoch = user["auth_epoch"] + 1
            changes["auth_epoch"] = epoch
            unset["pending_totp"] = ""
            await db.sessions.delete_many({"user_id": uid, "_id": {"$ne": sid}}, session=tx)
            await db.sessions.update_one({"_id": sid}, {"$set": {"epoch": epoch}}, session=tx)
            await db.challenges.delete_one(query, session=tx)
        await db.users.update_one(
            query, {"$set": {**changes, "updated_at": now()}, "$unset": unset}, session=tx
        )
        await record(db, tx, user, action)
        return result

    try:
        result = await store.transaction(apply)
    except DuplicateKeyError:
        raise Problem(409, "email.taken") from None
    if reservation:
        await store.limits.release(reservation)
    if action == "email.requested":
        token, locale = result
        try:
            await store.mail.send(body.address, token, locale)
        except Problem:
            await db.challenges.delete_one(
                {**query, "digest": code_digest(store.keys.recovery, "email", token)}
            )
            raise
        return None
    return result


@router.post("/security/timezone", operation_id="timezone", status_code=204)
async def timezone(request: Request, session: Member, body: Zone) -> None:
    try:
        ZoneInfo(body.timezone)
    except (ValueError, ZoneInfoNotFoundError):
        raise Problem(422, "timezone.invalid") from None
    await change(accounts(request), session, "timezone.updated", body)


@router.post("/security/devices/revoke", operation_id="revokeDevice", status_code=204)
async def revoke(request: Request, session: Member, body: Revoke) -> None:
    await change(accounts(request), session, "devices.revoked", body)


@router.post("/security/password", operation_id="changePassword", status_code=204)
async def password(request: Request, session: Member, body: ChangePassword) -> None:
    await change(accounts(request), session, "password.changed", body)


@router.post("/security/totp/start", operation_id="startTotp")
async def start(request: Request, session: Member, body: Reauth) -> Setup:
    return await change(accounts(request), session, "factor.started", body)


@router.post("/security/totp/confirm", operation_id="confirmTotp")
async def finish(request: Request, session: Member, body: Code) -> BackupCodes:
    return await change(accounts(request), session, "factor.enabled", body)


@router.post("/security/totp/disable", operation_id="disableTotp", status_code=204)
async def disable(request: Request, session: Member, body: Reauth) -> None:
    await change(accounts(request), session, "factor.disabled", body)


@email_router.post("/security/email/start", operation_id="startEmail", status_code=204)
async def email(request: Request, session: Member, body: Email) -> None:
    await change(accounts(request), session, "email.requested", body)


@email_router.post("/security/email/confirm", operation_id="verifyEmail", status_code=204)
async def verify(request: Request, session: Member, body: Code) -> None:
    await change(accounts(request), session, "email.verified", body)


@email_router.post("/security/email/remove", operation_id="unlinkEmail", status_code=204)
async def remove(request: Request, session: Member, body: Reauth) -> None:
    await change(accounts(request), session, "email.removed", body)
