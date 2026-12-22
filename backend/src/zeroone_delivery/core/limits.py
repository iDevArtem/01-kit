import hmac
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError


@dataclass(frozen=True, slots=True)
class Window:
    name: str
    maximum: int
    seconds: int


LOGIN_NAME = Window("login:name", 5, 900)
LOGIN_IP = Window("login:ip", 30, 900)
SIGNUP = Window("signup:ip", 5, 3600)
RECOVERY = Window("recovery:recipient", 3, 3600)
ANONYMOUS = Window("anonymous:ip", 60, 60)
RESET_FINISH = Window("reset:ip", 30, 900)
SECURITY = Window("security:user", 20, 900)
EMAIL = Window("mail:user", 5, 1800)
FACTOR = Window("factor:user", 6, 900)
INVITATIONS = Window("invitations:user", 50, 3600)


class RateLimited(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__("Превышен лимит запросов")


class Limits:
    def __init__(self, database: AsyncDatabase, key: bytes):
        self._collection = database.rate_limits
        self._key = key

    async def take(self, rule: Window, subject: str, now: datetime) -> str:
        """Занять место в текущем окне и вернуть его непрозрачный ключ."""
        stamp = now.timestamp()
        start = math.floor(stamp / rule.seconds) * rule.seconds
        end = start + rule.seconds
        payload = f"{rule.name}:{start}:{subject.lower()}".encode()
        bucket = hmac.digest(self._key, payload, "sha256").hex()
        query = {"bucket_key": bucket}
        change = {
            "$inc": {"count": 1, "version": 1},
            "$set": {"updated_at": now},
            "$setOnInsert": {
                "_id": str(uuid4()),
                "created_at": now,
                "expires_at": datetime.fromtimestamp(end, UTC),
            },
        }
        try:
            row = await self._collection.find_one_and_update(
                query,
                change,
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
        except DuplicateKeyError:
            # Конкурентная первая вставка уже создала окно.
            row = await self._collection.find_one_and_update(
                query, change, return_document=ReturnDocument.AFTER
            )
            if row is None:
                raise
        if row["count"] > rule.maximum:
            raise RateLimited(max(1, math.ceil(end - stamp)))
        return bucket

    async def release(self, bucket: str, *, session=None) -> None:
        await self._collection.update_one(
            {"bucket_key": bucket, "count": {"$gt": 0}},
            {"$inc": {"count": -1, "version": 1}},
            session=session,
        )
