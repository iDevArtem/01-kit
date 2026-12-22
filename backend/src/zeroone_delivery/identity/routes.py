from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response

from zeroone_delivery.core.errors import ErrorResponse, Problem
from zeroone_delivery.core.limits import ANONYMOUS

from .models import EditProfile, IssuedCode, Login, Profile, Reset, SessionView, SignedIn, Signup
from .service import Accounts, now
from .sessions import LIFETIME, InvalidCsrf, Session, new_session, read_session


def api_router(prefix=""):
    return APIRouter(
        prefix="/api" + prefix,
        responses={
            code: {"model": ErrorResponse} for code in (401, 403, 409, 413, 422, 429, 503, "default")
        },
    )


router = api_router()


def accounts(request: Request) -> Accounts:
    return request.app.state.accounts


def device(request):
    ua = request.headers.get("user-agent", "")
    for match, label in (
        ("Edg/", "Edge"),
        ("Firefox/", "Firefox"),
        ("Chrome/", "Chrome"),
        ("Safari/", "Safari"),
    ):
        if match in ua:
            return label
    return "Web"


def peer(request: Request):
    if not request.client:
        raise Problem(400, "request.invalid")
    return request.client.host


def cookie(request: Request, response: Response, issued: Session):
    # This application only binds to the local HTTP loopback, never a public host.
    response.set_cookie(
        request.app.state.settings.cookie_name,
        issued.cookie,
        max_age=int(LIFETIME.total_seconds()),
        httponly=True,
        secure=request.app.state.settings.origin.startswith("https://"),
        samesite="lax",
        path="/api",
    )


async def command(
    request: Request,
    origin: Annotated[str, Header(alias="Origin")],
    token: Annotated[str, Header(alias="X-CSRF-Token")],
) -> Session:
    config = request.app.state.settings
    if (
        origin != config.origin
        or len(request.headers.getlist("origin")) != 1
        or not token
        or len(request.headers.getlist("x-csrf-token")) != 1
    ):
        raise Problem(403, "auth.csrf")
    store = accounts(request)
    try:
        session = await read_session(
            store, store.keys, request.cookies.get(config.cookie_name), now(), supplied=token
        )
    except InvalidCsrf:
        raise Problem(403, "auth.csrf") from None
    if not session:
        raise Problem(401, "auth.expired")
    return session


async def anonymous(session: Annotated[Session, Depends(command)]):
    if "user_id" in session.document:
        raise Problem(409, "auth.changed")
    return session


async def authenticated(session: Annotated[Session, Depends(command)]):
    if "user_id" not in session.document:
        raise Problem(401, "auth.expired")
    return session


async def read_member(request: Request):
    config = request.app.state.settings
    if request.headers.getlist("origin") not in ([], [config.origin]):
        raise Problem(403, "auth.csrf")
    store = accounts(request)
    # Background refresh of read-only panels must not extend idle sessions.
    session = await read_session(
        store, store.keys, request.cookies.get(config.cookie_name), now(), touch=False
    )
    if not session or "user_id" not in session.document:
        raise Problem(401, "auth.expired")
    return session


Reader = Annotated[Session, Depends(read_member)]
Guest = Annotated[Session, Depends(anonymous)]
Member = Annotated[Session, Depends(authenticated)]


@router.get("/session/current", operation_id="currentSession")
async def current_session(request: Request, session: Reader) -> SessionView:
    store = accounts(request)
    return SessionView(
        registration=store.registration, csrfToken=session.csrf, user=await store.current(session)
    )


@router.get("/session", operation_id="session")
async def get_session(request: Request, response: Response) -> SessionView:
    settings = request.app.state.settings
    if request.headers.getlist("origin") not in ([], [settings.origin]):
        raise Problem(403, "auth.csrf")
    store = accounts(request)
    current = await read_session(store, store.keys, request.cookies.get(settings.cookie_name), now())
    if not current:
        await store.limits.take(ANONYMOUS, peer(request), now())
        current = new_session(store.keys, now())
        await store.db.sessions.insert_one(current.document)
        cookie(request, response, current)
    return SessionView(
        registration=store.registration, csrfToken=current.csrf, user=await store.current(current)
    )


@router.post("/auth/register", operation_id="register", status_code=201)
async def register(request: Request, response: Response, session: Guest, body: Signup) -> IssuedCode:
    issued, user, code = await accounts(request).register(session, body, peer(request), device(request))
    cookie(request, response, issued)
    return IssuedCode(
        registration=accounts(request).registration, csrfToken=issued.csrf, user=user, recoveryCode=code
    )


@router.post("/auth/login", operation_id="login")
async def login(request: Request, response: Response, session: Guest, body: Login) -> SignedIn:
    issued, user = await accounts(request).login(session, body, peer(request), device(request))
    cookie(request, response, issued)
    return SignedIn(registration=accounts(request).registration, csrfToken=issued.csrf, user=user)


@router.post("/auth/recover", operation_id="recover")
async def recover(request: Request, response: Response, session: Guest, body: Reset) -> IssuedCode:
    issued, user, code = await accounts(request).recover(session, body, peer(request), device(request))
    cookie(request, response, issued)
    return IssuedCode(
        registration=accounts(request).registration, csrfToken=issued.csrf, user=user, recoveryCode=code
    )


@router.post("/auth/logout", operation_id="logout", status_code=204)
async def logout(request: Request, response: Response, session: Member) -> None:
    await accounts(request).logout(session)
    response.delete_cookie(
        request.app.state.settings.cookie_name,
        path="/api",
        httponly=True,
        samesite="lax",
        secure=request.app.state.settings.origin.startswith("https://"),
    )


@router.patch("/profile", operation_id="updateProfile")
async def edit_profile(request: Request, session: Member, body: EditProfile) -> Profile:
    return await accounts(request).update(session, body)
