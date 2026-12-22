"""Workspace credentials. The bearer is only returned on successful issue or rotation."""

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from pymongo import ReturnDocument

from zeroone_delivery.core.audit import record
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.limits import Window
from zeroone_delivery.identity.models import Input
from zeroone_delivery.identity.reauth import check_password, confirm
from zeroone_delivery.identity.routes import Member, Reader, accounts, api_router, peer
from zeroone_delivery.identity.security import Reauth
from zeroone_delivery.identity.service import now
from zeroone_delivery.workspaces.models import Identifier, Name
from zeroone_delivery.workspaces.service import conflict, missing

from .access import current, manage

router = api_router()
type Scope = Literal["context:read", "files:read"]
RATE = Window("client:ip", 120, 60)


class NewKey(Reauth):
    workspaceId: Identifier
    projectId: Identifier | None = None
    name: Name
    days: int = Field(ge=1, le=365)
    scopes: list[Scope] = Field(min_length=1, max_length=2)
    requestId: str = Field(pattern=r"^[a-f0-9]{32}$")


class KeyRef(Input):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    generation: int = Field(ge=1, le=2**53 - 1)


class RotateKey(KeyRef, Reauth):
    pass


class ClientKey(KeyRef):
    prefix: str
    name: str
    scopes: list[Scope]
    expiresAt: datetime
    revoked: bool


class Keys(BaseModel):
    username: str
    workspaceId: str
    projectId: str | None
    keys: list[ClientKey]


class IssuedKey(BaseModel):
    key: ClientKey
    secret: str = Field(repr=False)


class ClientContext(BaseModel):
    workspaceId: str
    projectId: str | None
    name: str
    scopes: list[Scope]


class FileInfo(BaseModel):
    fileId: str
    version: int
    bytes: int


def fingerprint(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def generate() -> tuple[str, str]:
    prefix = "zod_" + secrets.token_hex(12)
    return prefix, f"{prefix}.{secrets.token_urlsafe(32)}"


def view(row):
    return ClientKey(
        id=row["_id"],
        generation=row["generation"],
        name=row["name"],
        prefix=row["prefix"],
        scopes=row["scopes"],
        expiresAt=row["expires_at"],
        revoked=bool(row["revoked_at"]),
    )


@router.get("/keys", operation_id="listKeys")
async def listing(request: Request, session: Reader) -> Keys:
    store = accounts(request)

    async def read(tx):
        user, space, project = await current(store, tx, session)
        wid = space["_id"]
        pid = project["_id"] if project else None
        rows = store.db.api_keys.find(
            {"workspace_id": wid, "project_id": pid}, {"digest": 0}, session=tx
        ).sort("created_at", -1)
        return Keys(
            username=user["username"],
            workspaceId=wid,
            projectId=pid,
            keys=[view(row) async for row in rows],
        )

    return await store.transaction(read)


@router.post("/keys", operation_id="issueKey")
async def issue(request: Request, session: Member, body: NewKey) -> IssuedKey:
    store = accounts(request)
    if len(set(body.scopes)) != len(body.scopes) or (
        "files:read" in body.scopes and not store.modules.storage
    ):
        raise Problem(422, "request.invalid")
    password = await check_password(store, session, body)
    prefix, secret = generate()

    async def write(tx):
        user = await store.guard(tx, session)
        uid = user["_id"]
        await manage(store.db, tx, uid, body.workspaceId, body.projectId, write=True)
        await confirm(store, tx, user, body, password)
        # Bind the request id to this actor. Lost secrets must be rotated, never redisplayed.
        key_id = hashlib.sha256((uid + ":" + body.requestId).encode()).hexdigest()[:32]
        if await store.db.api_keys.find_one({"_id": key_id}, session=tx):
            raise conflict()
        row = {
            "_id": key_id,
            "workspace_id": body.workspaceId,
            "project_id": body.projectId,
            "name": body.name,
            "scopes": body.scopes,
            "prefix": prefix,
            "digest": fingerprint(secret),
            "generation": 1,
            "created_at": now(),
            "created_by": uid,
            "expires_at": now() + timedelta(days=body.days),
            "revoked_at": None,
        }
        await store.db.api_keys.insert_one(row, session=tx)
        await record(store.db, tx, user, "key.issued", workspace=body.workspaceId, target=key_id)
        return IssuedKey(key=view(row), secret=secret)

    return await store.transaction(write)


async def change(store, session, body):
    rotate = isinstance(body, RotateKey)
    if rotate:
        password = await check_password(store, session, body)

    async def write(tx):
        user = await store.guard(tx, session)
        row = await store.db.api_keys.find_one({"_id": body.id}, session=tx)
        if not row:
            raise missing()
        wid = row["workspace_id"]
        await manage(store.db, tx, user["_id"], wid, row["project_id"], write=True)
        query = {"_id": body.id, "generation": body.generation, "revoked_at": None}
        if rotate:
            await confirm(store, tx, user, body, password)
            prefix, secret = generate()
            query["expires_at"] = {"$gt": now()}
            patch = {
                "prefix": prefix,
                "digest": fingerprint(secret),
                "rotated_at": now(),
                "created_by": user["_id"],
            }
        else:
            patch = {"revoked_at": now()}
        updated = await store.db.api_keys.find_one_and_update(
            query,
            {"$set": patch, "$inc": {"generation": 1}},
            projection={"digest": 0},
            session=tx,
            return_document=ReturnDocument.AFTER,
        )
        if not updated:
            raise conflict()
        await record(
            store.db, tx, user, "key.rotated" if rotate else "key.revoked", workspace=wid, target=body.id
        )
        if rotate:
            return IssuedKey(key=view(updated), secret=secret)

    return await store.transaction(write)


@router.post("/keys/rotate", operation_id="rotateKey")
async def rotate(request: Request, session: Member, body: RotateKey) -> IssuedKey:
    return await change(accounts(request), session, body)


@router.post("/keys/revoke", operation_id="revokeKey", status_code=204)
async def revoke(request: Request, session: Member, body: KeyRef) -> None:
    await change(accounts(request), session, body)


Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


async def authorize(request, credentials, scope, read):
    store = accounts(request)
    await store.limits.take(RATE, peer(request), now())
    if (
        not credentials
        or len(credentials.credentials) > 128
        or len(request.headers.getlist("authorization")) != 1
    ):
        raise Problem(401, "key.invalid")

    async def work(tx):
        row = await store.db.api_keys.find_one(
            {
                "digest": fingerprint(credentials.credentials),
                "expires_at": {"$gt": now()},
            },
            session=tx,
        )
        if row and row.get("membership_revoked"):
            raise missing()
        if not row or row["revoked_at"] is not None:
            raise Problem(401, "key.invalid")
        if scope not in row["scopes"]:
            raise Problem(403, "access.denied")
        uid = row["created_by"]
        if not await store.db.users.find_one({"_id": uid, "status": "active"}, {"_id": 1}, session=tx):
            raise Problem(401, "key.invalid")
        # Older releases did not mark keys when deleting a membership.
        space, project = await manage(
            store.db,
            tx,
            uid,
            row["workspace_id"],
            row["project_id"],
            issued_at=row.get("rotated_at", row["created_at"]),
        )
        return await read(store.db, tx, row, space, project)

    return await store.transaction(work)


@router.get("/v1/context", operation_id="clientContext")
async def context(request: Request, credentials: Bearer) -> ClientContext:
    async def read(db, tx, row, space, project):
        return ClientContext(
            workspaceId=space["_id"],
            projectId=row["project_id"],
            name=(project or space)["name"],
            scopes=row["scopes"],
        )

    return await authorize(request, credentials, "context:read", read)


files_router = api_router()


@files_router.get("/v1/files", operation_id="clientFiles")
async def files(request: Request, credentials: Bearer) -> list[FileInfo]:
    async def read(db, tx, row, space, project):
        query = {"workspace_id": space["_id"], "project_id": row["project_id"], "deleted_at": None}
        return [
            FileInfo(fileId=f["_id"], version=f["number"], bytes=f["bytes"])
            async for f in db.files.find(query, session=tx)
            .sort([("updated_at", -1), ("_id", -1)])
            .limit(50)
        ]

    return await authorize(request, credentials, "files:read", read)
