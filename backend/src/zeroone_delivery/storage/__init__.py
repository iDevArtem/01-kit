"""Неизменяемые версии объектов. Проверка прав владельца остаётся в прикладном слое."""

import hashlib
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class ObjectRef(BaseModel):
    model_config = ConfigDict(frozen=True)
    owner_id: str = Field(min_length=1)
    version: str = Field(pattern=r"^[a-f0-9]{32}$")
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    size: int = Field(ge=0)
    mime: str = Field(min_length=1, pattern=r"^[^\r\n]+$")
    capture_state: Literal["stored"] = "stored"

    @property
    def object_key(self) -> str:
        return self.version

    @classmethod
    def describe(cls, data: bytes, owner_id: str, mime: str) -> "ObjectRef":
        return cls(
            owner_id=owner_id,
            version=uuid4().hex,
            sha256=hashlib.sha256(data).hexdigest(),
            size=len(data),
            mime=mime,
        )

    def verify(self, data: bytes) -> bytes:
        if len(data) != self.size or hashlib.sha256(data).hexdigest() != self.sha256:
            raise ValueError("Нарушена целостность объекта")
        return data


class Storage(Protocol):
    @property
    def target(self) -> dict[str, str]: ...
    async def check(self) -> None: ...
    async def empty(self) -> bool: ...
    async def put(self, data: bytes, *, owner_id: str, mime: str) -> ObjectRef: ...
    async def put_version(self, ref: ObjectRef, data: bytes) -> None: ...
    async def get(self, ref: ObjectRef) -> bytes: ...
    async def delete(self, ref: ObjectRef) -> None: ...
    async def discard(self, key: str) -> None: ...
    async def close(self) -> None: ...


def checked_key(key: str) -> str:
    import re

    if not re.fullmatch("[a-f0-9]{32}", key):
        raise ValueError("Invalid private object key")
    return key


async def require_binding(db, storage: Storage) -> None:
    """Read-only guard. Neither a worker nor a new API instance may adopt a target."""
    if storage is None or not await db.storage_bindings.find_one(
        {"_id": "objects", "target": storage.target}, {"_id": 1}
    ):
        raise OSError("Missing or mismatched storage binding")


async def bind_storage(db, storage: Storage) -> None:
    from .local import LocalStorage

    if isinstance(storage, LocalStorage):
        storage.provision()
    await db.storage_bindings.update_one(
        {"_id": "objects"}, {"$setOnInsert": {"target": storage.target}}, upsert=True
    )
    await require_binding(db, storage)


def open_storage(settings):
    if settings.s3:
        from .s3 import S3Storage

        return S3Storage(settings.s3)
    from .local import LocalStorage

    path = settings.object_folder
    if path is None:
        raise RuntimeError("Missing object folder")
    if settings.object_volume_id is None:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return LocalStorage(path, settings.object_volume_id)
