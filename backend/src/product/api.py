import asyncio
import logging
import secrets
from contextlib import asynccontextmanager
from http import HTTPStatus
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware

from migrations.runner import ready
from product.config import PRODUCT
from product.worker import active_worker
from zeroone_delivery.core.config import BaseSettings
from zeroone_delivery.core.errors import Detail, ErrorResponse, Problem
from zeroone_delivery.core.features import Features, features
from zeroone_delivery.core.limits import RateLimited
from zeroone_delivery.identity.passwords import Passwords
from zeroone_delivery.identity.routes import router
from zeroone_delivery.identity.security import email_router
from zeroone_delivery.identity.security import router as security_router
from zeroone_delivery.identity.service import Accounts
from zeroone_delivery.identity.sessions import SessionKeys
from zeroone_delivery.integrations import bots, chat, identity, keys
from zeroone_delivery.integrations.crypto import PkceCipher
from zeroone_delivery.notifications.routes import router as notification_router
from zeroone_delivery.storage import open_storage, require_binding
from zeroone_delivery.storage.images import MAX_INPUT
from zeroone_delivery.storage.routes import router as files_router
from zeroone_delivery.workspaces.access import personal_workspace
from zeroone_delivery.workspaces.routes import router as team_router

logger = logging.getLogger("uvicorn.error")


def failure(request: Request, status: int, code: str):
    body = ErrorResponse(
        error=Detail(code=code, message=HTTPStatus(status).phrase, requestId=request.state.request_id)
    )
    return JSONResponse(body.model_dump(), status_code=status)


def build_api(settings: BaseSettings | None = None) -> FastAPI:
    modules = settings.modules if settings else features({"profile": "extended"})

    @asynccontextmanager
    async def lifespan(app):
        if not settings:
            raise RuntimeError("Local settings required")
        async with AsyncMongoClient(
            settings.mongo_uri, tz_aware=True, serverSelectionTimeoutMS=3000
        ) as client:
            db = client[settings.database]
            if not await ready(db):
                raise RuntimeError("Run the local migration before starting API")
            app.state.settings = settings
            app.state.db = db
            app.state.storage = None
            if not modules.identity:
                yield
                return
            with Passwords() as passwords:
                app.state.accounts = Accounts(
                    db,
                    SessionKeys.derive(settings.session_secret.get_secret_value()),
                    passwords,
                    await passwords.hash(secrets.token_urlsafe(32)),
                    settings,
                    personal_workspace,
                )
                if modules.google or modules.telegram:
                    app.state.pkce = PkceCipher(settings.session_secret.get_secret_value())
                app.state.storage = open_storage(settings) if modules.storage else None
                app.state.slots = asyncio.Semaphore(3)
                try:
                    if app.state.storage:
                        await require_binding(db, app.state.storage)
                    yield
                finally:
                    if app.state.storage:
                        await app.state.storage.close()

    app = FastAPI(
        title=PRODUCT["name"], version="0.3.0", lifespan=lifespan, docs_url=None, redoc_url=None
    )

    @app.middleware("http")
    async def transport(request, call_next):
        request.state.request_id = str(uuid4())
        length = request.headers.get("content-length", "0")
        upload = modules.storage and request.method == "PUT" and request.url.path == "/api/uploads/data"
        if (
            (not upload and request.headers.get("transfer-encoding"))
            or not length.isdecimal()
            or len(length) > 8
            or int(length) > (MAX_INPUT if upload else 16384)
        ):
            response = failure(request, 413, "request.invalid")
        else:
            response = await call_next(request)
        response.headers.update(
            {
                "X-Request-Id": request.state.request_id,
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            }
        )
        return response

    if settings and settings.origin.startswith("https://"):
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[settings.origin],
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "X-CSRF-Token", "X-Upload-Id"],
            expose_headers=["X-Request-Id", "Retry-After"],
        )

    @app.exception_handler(Exception)
    async def internal(request, exc):
        logger.error("request_id=%s error=%s", request.state.request_id, type(exc).__name__)
        response = failure(request, 500, "server.error")
        response.headers.update({"X-Request-Id": request.state.request_id, "Cache-Control": "no-store"})
        return response

    @app.exception_handler(Problem)
    async def known(request, exc):
        return failure(request, exc.status, exc.code)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return failure(request, exc.status_code, "request.invalid")

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        for error in exc.errors():
            location = error["loc"]
            if (
                len(location) == 2
                and location[0] == "header"
                and location[1].lower() in {"origin", "x-csrf-token"}
            ):
                return failure(request, 403, "auth.csrf")
        return failure(request, 422, "request.invalid")

    @app.exception_handler(RateLimited)
    async def rate_limit(request, exc):
        response = failure(request, 429, "rate.limited")
        response.headers["Retry-After"] = str(exc.retry_after)
        return response

    @app.exception_handler(BotoCoreError)
    @app.exception_handler(ClientError)
    @app.exception_handler(PyMongoError)
    async def database_error(request, exc):
        return failure(request, 503, "server.unavailable")

    @app.get("/health/live", operation_id="live")
    async def live() -> dict[str, bool]:
        return {"live": True}

    @app.get("/health/ready", operation_id="ready", responses={503: {"model": ErrorResponse}})
    async def readiness() -> dict[str, bool]:
        if not await ready(app.state.db):
            raise Problem(503, "server.unavailable")
        try:
            if app.state.storage:
                await require_binding(app.state.db, app.state.storage)
                await app.state.storage.check()
        except OSError:
            raise Problem(503, "server.unavailable") from None
        return {"ready": True}

    async def worker_ready() -> dict[str, bool]:
        if not await active_worker(app.state.db, app.state.settings):
            raise Problem(503, "server.unavailable")
        return {"worker": True}

    if modules.identity:
        app.include_router(router)
        app.include_router(security_router)
        if modules.accountEmail:
            app.include_router(email_router)

    @app.get("/api/features", operation_id="features")
    async def public_features() -> Features:
        return modules

    if modules.worker:
        app.get("/health/worker", operation_id="workerReady", responses={503: {"model": ErrorResponse}})(
            worker_ready
        )
    if modules.collaboration:
        app.include_router(team_router)
    if modules.storage:

        async def storage_ready():
            try:
                await require_binding(app.state.db, app.state.storage)
            except OSError:
                raise Problem(503, "server.unavailable") from None

        app.include_router(files_router, dependencies=[Depends(storage_ready)])
    if modules.notifications:
        app.include_router(notification_router)
    if modules.apiKeys:
        app.include_router(keys.router)
        if modules.storage:
            app.include_router(keys.files_router)
    if modules.google or modules.telegram:
        app.include_router(identity.router)
    if modules.miniApp:
        app.include_router(identity.mini_router)
    if modules.bots:
        app.include_router(bots.router)
    if modules.telegramDelivery:
        app.include_router(chat.router)
    return app
