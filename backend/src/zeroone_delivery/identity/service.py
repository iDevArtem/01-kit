from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from zeroone_delivery.core.audit import record
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.limits import (
    FACTOR,
    LOGIN_IP,
    LOGIN_NAME,
    RECOVERY,
    RESET_FINISH,
    SIGNUP,
    Limits,
)
from zeroone_delivery.core.transactions import transaction

from .credentials import check_code, code_digest, create_code, username_key
from .factors import cipher, proof
from .mail import AccountMail
from .models import Credentials, EditProfile, Login, Profile, Reset, Signup
from .passwords import Passwords
from .sessions import LIFETIME, Session, SessionKeys, new_session


def now():
    return datetime.now(UTC)


def profile(user: dict) -> Profile:
    return Profile(
        timezone=user.get("timezone", "UTC"),
        username=user["username"],
        displayName=user["display_name"],
        locale=user["locale"],
        theme=user["theme"],
        version=user["version"],
    )


def active(user_id, epoch):
    return {"_id": user_id, "status": "active", "auth_epoch": epoch}


def live(session: dict, stamp: datetime):
    return {"_id": session["_id"], "expires_at": {"$gt": stamp}, "created_at": {"$gt": stamp - LIFETIME}}


class Accounts:
    def __init__(
        self,
        db: AsyncDatabase,
        keys: SessionKeys,
        passwords: Passwords,
        dummy_hash: str,
        settings,
        provision,
    ):
        self.registration = settings.registration
        self.modules = settings.modules
        self.vault = cipher(settings)
        self.product_name = settings.product_name
        self.mail = AccountMail(settings.mail_folder, self.product_name, settings.account_smtp)
        self.provision = provision
        self.db = db
        self.keys = keys
        self.passwords = passwords
        self.dummy_hash = dummy_hash
        self.limits = Limits(db, keys.limits)

    async def session_by_digest(self, digest):
        return await self.db.sessions.find_one({"token_digest": digest})

    async def user_active(self, user_id, epoch):
        return bool(await self.db.users.find_one(active(user_id, epoch), {"_id": 1}))

    async def touch_session(self, document, now, expires_at):
        result = await self.db.sessions.update_one(
            live(document, now),
            {"$max": {"last_seen_at": now, "updated_at": now, "expires_at": expires_at}},
        )
        return result.matched_count == 1

    async def current(self, session: Session):
        doc = session.document
        if "user_id" not in doc:
            return None
        user = await self.db.users.find_one(active(doc["user_id"], doc["epoch"]))
        if not user:
            raise Problem(401, "auth.expired")
        return profile(user)

    async def transaction(self, work):
        return await transaction(self.db, work)

    async def consume(self, tx, session: Session):
        deleted = await self.db.sessions.delete_one(live(session.document, now()), session=tx)
        if not deleted.deleted_count:
            raise Problem(401, "auth.expired")

    async def hash_new(self, body: Credentials):
        try:
            return await self.passwords.hash(body.password.get_secret_value())
        except ValueError:
            raise Problem(422, "auth.password") from None

    async def guard(self, tx, session, *, write=True):
        doc = session.document
        if write:
            guarded = await self.db.sessions.update_one(
                live(doc, now()), {"$inc": {"version": 1}}, session=tx
            )
            valid = guarded.matched_count
        else:
            valid = await self.db.sessions.find_one(live(doc, now()), session=tx)
        user = await self.db.users.find_one(active(doc["user_id"], doc["epoch"]), session=tx)
        if not valid or not user:
            raise Problem(401, "auth.expired")
        return user

    async def register(self, session: Session, body: Signup, peer: str, device: str):
        if self.registration == "closed":
            raise Problem(403, "signup.closed")
        if self.registration == "invite" and not body.signupCode:
            raise Problem(403, "signup.code")
        await self.limits.take(SIGNUP, peer, now())
        encoded = await self.hash_new(body)
        stamp = now()
        code = create_code()
        user = {
            "_id": str(uuid4()),
            "username": body.username,
            "username_key": username_key(body.username),
            "display_name": body.username,
            "locale": body.locale,
            "theme": body.theme,
            "password_hash": encoded,
            "recovery_digest": code_digest(self.keys.recovery, "recovery", code),
            "status": "active",
            "auth_epoch": 1,
            "version": 1,
            "created_at": stamp,
            "updated_at": stamp,
        }
        issued = new_session(self.keys, stamp, user_id=user["_id"], epoch=1)

        issued.document["device"] = device

        async def create(tx):
            if self.registration == "invite":
                digest = code_digest(self.keys.recovery, "signup", body.signupCode.get_secret_value())
                result = await self.db.signup_codes.delete_one(
                    {"_id": digest, "expires_at": {"$gt": now()}}, session=tx
                )
                if not result.deleted_count:
                    raise Problem(403, "signup.code")
            await self.consume(tx, session)
            await self.db.users.insert_one(user, session=tx)
            await self.provision(self.db, tx, user)
            await record(self.db, tx, user, "registered")
            await self.db.sessions.insert_one(issued.document, session=tx)

        try:
            await self.transaction(create)
        except DuplicateKeyError:
            raise Problem(409, "auth.taken") from None
        return issued, profile(user), code

    @asynccontextmanager
    async def password_attempt(self, peer, name):
        # Reserve before Argon2 so concurrent attempts share the same limit.
        reserved = []
        try:
            reserved.append(await self.limits.take(LOGIN_IP, peer, now()))
            reserved.append(await self.limits.take(LOGIN_NAME, name, now()))
            yield
        except Problem as exc:
            if exc.code == "auth.invalid":
                reserved.clear()
            raise
        finally:
            for key in reserved:
                await self.limits.release(key)

    async def login(self, session: Session, body: Login, peer: str, device: str):
        name = body.username
        if "@" in name and not self.modules.accountEmail:
            raise Problem(401, "auth.invalid")
        lookup = {"email" if "@" in name else "username_key": name}
        async with self.password_attempt(peer, name):
            user = await self.db.users.find_one(lookup)
            encoded = user["password_hash"] if user else self.dummy_hash
            valid = await self.passwords.verify(encoded, body.password.get_secret_value())
            if not valid or not user or user["status"] != "active":
                raise Problem(401, "auth.invalid")
        issued = new_session(self.keys, now(), user_id=user["_id"], epoch=user["auth_epoch"])
        issued.document["device"] = device
        reservation = (
            await self.limits.take(FACTOR, user["_id"], now())
            if user.get("totp") and body.factor
            else None
        )

        async def start(tx):
            query = {**active(user["_id"], user["auth_epoch"]), **lookup}
            current = await self.db.users.find_one(query, session=tx)
            if not current:
                raise Problem(401, "auth.invalid")
            changes = proof(self, current, body.factor)
            await self.db.users.update_one(
                query, {"$set": {"last_login_at": now(), **changes}}, session=tx
            )
            await self.consume(tx, session)
            await self.db.sessions.insert_one(issued.document, session=tx)
            await record(self.db, tx, current, "login")
            return profile(current)

        result = await self.transaction(start)
        if reservation:
            await self.limits.release(reservation)
        return issued, result

    async def logout(self, session):
        async def end(tx):
            user = await self.guard(tx, session, write=False)
            await self.consume(tx, session)
            await record(self.db, tx, user, "logout")

        await self.transaction(end)

    async def recover(self, session: Session, body: Reset, peer: str, device: str):
        name = username_key(body.username)
        await self.limits.take(RESET_FINISH, peer, now())
        reservation = await self.limits.take(RECOVERY, name, now())
        user = await self.db.users.find_one({"username_key": name, "status": "active"})
        expected = user["recovery_digest"] if user else "0" * 64
        if (
            not check_code(self.keys.recovery, "recovery", body.code.get_secret_value(), expected)
            or not user
        ):
            raise Problem(401, "auth.code")
        if user.get("totp") and not body.factor:
            await self.limits.release(reservation)
            raise Problem(401, "factor.required")
        encoded = await self.hash_new(body)
        code = create_code()
        issued = new_session(self.keys, now(), user_id=user["_id"], epoch=user["auth_epoch"] + 1)

        issued.document["device"] = device

        async def replace(tx):
            current = await self.db.users.find_one(active(user["_id"], user["auth_epoch"]), session=tx)
            if not current:
                raise Problem(401, "auth.code")
            changes = proof(self, current, body.factor)
            updated = await self.db.users.find_one_and_update(
                {**active(user["_id"], user["auth_epoch"]), "recovery_digest": expected},
                {
                    "$set": {
                        **changes,
                        "password_hash": encoded,
                        "recovery_digest": code_digest(self.keys.recovery, "recovery", code),
                        "updated_at": now(),
                    },
                    "$inc": {"auth_epoch": 1, "version": 1},
                    "$unset": {"pending_totp": ""},
                },
                return_document=ReturnDocument.AFTER,
                session=tx,
            )
            if not updated:
                raise Problem(401, "auth.code")
            await self.consume(tx, session)
            await self.db.sessions.delete_many({"user_id": user["_id"]}, session=tx)
            await self.db.sessions.insert_one(issued.document, session=tx)
            await record(self.db, tx, user, "password.reset")
            return profile(updated)

        result = await self.transaction(replace)
        await self.limits.release(reservation)
        return issued, result, code

    async def update(self, session: Session, body: EditProfile):
        doc = session.document

        async def write(tx):
            # An in-flight logout must prevent a stale profile mutation.
            guarded = await self.db.sessions.update_one(
                live(doc, now()), {"$inc": {"version": 1}}, session=tx
            )
            if not guarded.matched_count:
                raise Problem(401, "auth.expired")
            user = await self.db.users.find_one_and_update(
                {**active(doc["user_id"], doc["epoch"]), "version": body.version},
                {
                    "$set": {
                        "display_name": body.displayName,
                        "locale": body.locale,
                        "theme": body.theme,
                        "updated_at": now(),
                    },
                    "$inc": {"version": 1},
                },
                session=tx,
                return_document=ReturnDocument.AFTER,
            )
            if not user:
                raise Problem(409, "profile.conflict")
            await record(self.db, tx, user, "profile.updated")
            return profile(user)

        return await self.transaction(write)
