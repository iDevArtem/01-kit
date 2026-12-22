import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol
from uuid import uuid4

type Document = dict

IDLE = timedelta(days=7)
LIFETIME = timedelta(days=30)


class SessionStore(Protocol):
    async def session_by_digest(self, digest: str) -> Document | None: ...
    async def user_active(self, user_id: str, epoch: int) -> bool: ...
    async def touch_session(self, document: Document, now: datetime, expires_at: datetime) -> bool: ...


def derive_key(secret: str, purpose: str) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256", secret.encode(), f"01delivery:v1:{purpose}".encode(), 100_000, 32
    )


@dataclass(frozen=True, slots=True, repr=False)
class SessionKeys:
    cookie: bytes
    csrf: bytes
    recovery: bytes
    limits: bytes

    @classmethod
    def derive(cls, secret: str) -> "SessionKeys":
        labels = ("cookie", "csrf", "recovery", "limits")
        return cls(*(derive_key(secret, label) for label in labels))

    def digest(self, cookie: str) -> str:
        return hmac.digest(self.cookie, cookie.encode(), "sha256").hex()

    def token(self, cookie: str) -> str:
        return hmac.digest(self.csrf, cookie.encode(), "sha256").hex()


@dataclass(frozen=True, slots=True)
class Session:
    document: Document = field(repr=False)
    cookie: str = field(repr=False)
    csrf: str = field(repr=False)


class InvalidCsrf(Exception):
    """Переданный токен не соответствует cookie."""


def new_session(
    keys: SessionKeys, now: datetime, *, user_id: str | None = None, epoch: int = 0
) -> Session:
    cookie = secrets.token_urlsafe(32)
    csrf = keys.token(cookie)
    document: Document = {
        "_id": str(uuid4()),
        "token_digest": keys.digest(cookie),
        "csrf_digest": hashlib.sha256(csrf.encode()).hexdigest(),
        "created_at": now,
        "updated_at": now,
        "last_seen_at": now,
        "expires_at": now + IDLE,
        "epoch": epoch,
        "version": 1,
    }
    if user_id is not None:
        document["user_id"] = user_id
    return Session(document, cookie, csrf)


async def read_session(
    store: SessionStore,
    keys: SessionKeys,
    cookie: str | None,
    now: datetime,
    *,
    supplied: str | None = None,
    touch: bool = True,
) -> Session | None:
    if not cookie or not re.fullmatch(r"[A-Za-z0-9_-]{43}", cookie):
        return None
    token = keys.token(cookie)
    if supplied is not None and not hmac.compare_digest(token.encode(), supplied.encode()):
        raise InvalidCsrf
    doc = await store.session_by_digest(keys.digest(cookie))
    if not doc or not hmac.compare_digest(
        doc["csrf_digest"], hashlib.sha256(token.encode()).hexdigest()
    ):
        return None
    deadline = doc["created_at"] + LIFETIME
    if (
        doc["expires_at"] <= doc["updated_at"]
        or min(doc["expires_at"], doc["last_seen_at"] + IDLE, deadline) <= now
    ):
        return None
    if "user_id" in doc and not await store.user_active(doc["user_id"], doc["epoch"]):
        return None
    if (
        touch
        and now - doc["last_seen_at"] >= timedelta(minutes=1)
        and not await store.touch_session(doc, now, min(now + IDLE, deadline))
    ):
        return None
    return Session(doc, cookie, token)
