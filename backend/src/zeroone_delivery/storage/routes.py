from typing import Annotated
from urllib.parse import quote

from fastapi import Header, Request, Response

from zeroone_delivery.core.errors import Problem
from zeroone_delivery.identity.routes import Member, Reader, accounts, api_router
from zeroone_delivery.workspaces.service import missing

from . import ObjectRef, library, uploads
from .models import (
    Avatar,
    AvatarUpdate,
    DeleteFile,
    FileVersion,
    Key,
    Library,
    Number,
    Ticket,
    Upload,
    UploadSpec,
    VersionPage,
)

router = api_router()
BYTES = {"schema": {"type": "string", "format": "binary"}}
BINARY = {"application/octet-stream": BYTES}


@router.get("/files", operation_id="listFiles")
async def files(request: Request, session: Reader, before: Key | None = None) -> Library:
    return await library.listing(
        accounts(request), session, request.app.state.settings.quota_bytes, before
    )


@router.get("/files/versions", operation_id="getVersions")
async def versions(request: Request, session: Reader, fileId: Key, before: Number) -> VersionPage:
    return await library.history(accounts(request), session, fileId, before)


@router.post("/uploads", operation_id="reserveFile")
async def reserve(request: Request, session: Member, body: UploadSpec) -> Ticket:
    state = request.app.state
    return await uploads.reserve(accounts(request), session, body, state.settings, state.storage)


@router.put(
    "/uploads/data",
    operation_id="uploadData",
    status_code=204,
    openapi_extra={"requestBody": {"required": True, "content": BINARY}},
)
async def data(
    request: Request, session: Member, ticket: Annotated[Key, Header(alias="X-Upload-Id")]
) -> None:
    if (
        request.headers.get("content-type") != "application/octet-stream"
        or len(request.headers.getlist("x-upload-id")) != 1
    ):
        raise Problem(422, "file.invalid")
    async with request.app.state.slots:
        await uploads.receive(
            accounts(request), session, ticket, request.stream(), request.app.state.storage
        )


@router.post("/uploads/complete", operation_id="completeFile")
async def complete(request: Request, session: Member, body: Upload) -> FileVersion:
    async with request.app.state.slots:
        return await uploads.complete(
            accounts(request), session, body.uploadId, request.app.state.storage
        )


@router.post("/uploads/cancel", operation_id="cancelFile", status_code=204)
async def cancel(request: Request, session: Member, body: Upload) -> None:
    await uploads.release(accounts(request).db, body.uploadId, uid=session.document["user_id"])


@router.get(
    "/files/content",
    operation_id="getFile",
    response_class=Response,
    responses={200: {"content": {**BINARY, "image/png": BYTES, "image/jpeg": BYTES}}},
)
async def download(request: Request, session: Reader, versionId: Key, preview: bool = False) -> Response:
    store = accounts(request)

    async def read(tx):
        user = await store.guard(tx, session, write=False)
        version, row = await library.resolve(store.db, tx, user["_id"], versionId)
        library.enabled_scope(store.modules, user["_id"], row["workspace_id"], row["project_id"])
        ref = version["preview" if preview else "original"]
        if not ref:
            raise missing()
        return ObjectRef(**ref), version["name"]

    async with request.app.state.slots:
        ref, name = await store.transaction(read)
        try:
            data = await request.app.state.storage.get(ref)
        except (OSError, ValueError):
            raise Problem(503, "server.unavailable") from None
    disposition = "inline" if preview else "attachment; filename*=UTF-8''" + quote(name, safe="")
    return Response(
        content=data,
        media_type=ref.mime if preview else "application/octet-stream",
        headers={
            "Content-Disposition": disposition,
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cross-Origin-Resource-Policy": "same-origin",
        },
    )


@router.post("/files/delete", operation_id="deleteFile", status_code=204)
async def delete(request: Request, session: Member, body: DeleteFile) -> None:
    await library.remove(accounts(request), session, body)


@router.get("/avatar", operation_id="getAvatar")
async def avatar(request: Request, session: Reader) -> Avatar:
    return await library.avatar(accounts(request), session)


@router.post("/avatar", operation_id="setAvatar")
async def set_avatar(request: Request, session: Member, body: AvatarUpdate) -> Avatar:
    return await library.avatar(accounts(request), session, body)
