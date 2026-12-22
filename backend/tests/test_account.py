import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from conftest import browser, credentials, register
from httpx import ASGITransport, AsyncClient
from test_operations import environment

from migrations.runner import migrate
from product.api import build_api
from product.runtime import server_settings

pytestmark = pytest.mark.asyncio


async def test_api_subdomain_session_and_upload_preflight(db, mongo_uri, reference_profiles):
    await migrate(db)
    web = "https://demo.invalid"
    other = "https://untrusted.demo.invalid"
    config = server_settings(
        environment() | {"KIT_ACCOUNT_EMAIL": "false", "KIT_REGISTRATION": "open"}
    ).model_copy(update={"mongo_uri": mongo_uri, "database": db.name})
    api = build_api(config)
    async with (
        api.router.lifespan_context(api),
        AsyncClient(
            transport=ASGITransport(app=api),
            base_url="https://api.demo.invalid",
            headers={"Origin": web},
        ) as client,
    ):
        preflight = {
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type,x-csrf-token,x-upload-id",
        }
        options = await client.options("/api/uploads/data", headers=preflight)
        assert options.status_code == 200
        assert options.headers["access-control-allow-origin"] == web
        assert options.headers["access-control-allow-credentials"] == "true"
        for invalid in ({"Origin": other}, {"Access-Control-Request-Headers": "authorization"}):
            denied = await client.options("/api/uploads/data", headers=preflight | invalid)
            assert denied.status_code == 400
        guest = await client.get("/api/session")
        cookie = guest.headers["set-cookie"].lower()
        assert all(flag in cookie for flag in ("secure", "httponly", "samesite=lax", "path=/api"))
        assert "domain=" not in cookie
        assert guest.headers["access-control-allow-origin"] == web
        assert "Retry-After" in guest.headers["access-control-expose-headers"]
        assert "X-Request-Id" in guest.headers["access-control-expose-headers"]
        client.headers["x-csrf-token"] = guest.json()["csrfToken"]
        await register(client, credentials())
        denied = await client.post("/api/auth/logout", headers={"Origin": other})
        assert denied.status_code == 403 and "access-control-allow-origin" not in denied.headers
        stale = await client.post("/api/auth/logout", headers={"X-CSRF-Token": "wrong"})
        assert stale.status_code == 403 and stale.headers["access-control-allow-origin"] == web
        assert (await client.get("/api/session/current")).status_code == 200
        assert (await client.post("/api/auth/logout")).status_code == 204
        assert (await client.get("/api/session/current")).status_code == 401


async def test_registration_and_csrf(app, db):
    async with browser(app) as c:
        body = credentials()
        old = c.headers["x-csrf-token"]
        for headers in [{"Origin": "https://foreign.invalid"}, {"X-CSRF-Token": "wrong"}]:
            denied = await c.post("/api/auth/register", json=body, headers=headers)
            assert denied.status_code == 403
            assert denied.json()["error"]["requestId"] == denied.headers["x-request-id"]
        assert await db.users.count_documents({}) == 0
        account = await register(c, body)
        assert len(account["recoveryCode"]) == 22
        assert account["user"]["username"] == body["username"]
        data = await db.users.find_one({})
        assert account["recoveryCode"] not in str(data) and body["password"] not in str(data)
        session = await c.get("/api/session")
        assert "recoveryCode" not in session.json()
        assert session.headers["cache-control"] == "no-store"
        assert (await c.post("/api/auth/logout", headers={"x-csrf-token": old})).status_code == 403


async def test_mutations_require_origin_and_csrf_in_contract_and_api(app):
    async with browser(app) as c:
        for name in ("origin", "x-csrf-token"):
            original = c.headers.pop(name)
            response = await c.post("/api/auth/register", json=credentials())
            assert response.status_code == 403
            assert response.json()["error"]["code"] == "auth.csrf"
            c.headers[name] = original
            duplicate = [(name, original), (name, original)]
            assert (
                await c.post("/api/auth/register", headers=duplicate, json=credentials())
            ).status_code == 403
    for methods in app.openapi()["paths"].values():
        for method, operation in methods.items():
            if method in {"post", "patch", "put", "delete"}:
                headers = {p["name"].lower() for p in operation["parameters"] if p["required"]}
                assert {"origin", "x-csrf-token"} <= headers


async def test_health_and_body_limits(app, db):
    async with browser(app) as c:
        assert (await c.get("/health/ready")).json() == {"ready": True}
        result = await c.post("/api/auth/login", content=b"a" * 16385)
        assert result.status_code == 413
        assert result.json()["error"]["requestId"] == result.headers["x-request-id"]
        await db.sessions.drop_index("token_digest_1")
        assert (await c.get("/health/ready")).status_code == 503
        assert (await c.get("/health/live")).json() == {"live": True}


async def test_profile_is_private_and_persistent(app):
    body = credentials()
    async with browser(app) as c:
        change = {"displayName": "  Олена  ", "locale": "uk", "theme": "dark", "version": 1}
        assert (await c.patch("/api/profile", json=change)).status_code == 401
        await register(c, body)
        assert (await c.patch("/api/profile", json={**change, "username": "rogue"})).status_code == 422
        assert (await c.patch("/api/profile", json=change)).status_code == 200
        assert (await c.patch("/api/profile", json=change)).status_code == 409
        assert (await c.post("/api/auth/logout")).status_code == 204
        assert (await c.get("/api/session")).json()["user"] is None
    async with browser(app) as c:
        r = await c.post("/api/auth/login", json={**body, "username": "test_user"})
        assert r.status_code == 200
        assert r.json()["user"] == {
            "username": "Test_User",
            "displayName": "Олена",
            "theme": "dark",
            "locale": "uk",
            "version": 2,
            "timezone": "UTC",
        }


async def test_concurrent_recovery_invalidates_other_sessions(app, db):
    body = credentials()
    async with browser(app) as current, browser(app) as second, browser(app) as third:
        account = await register(current, body)
        reset = {**credentials(), "code": account["recoveryCode"]}
        replies = await asyncio.gather(
            *(c.post("/api/auth/recover", json=reset) for c in (second, third))
        )
        assert sorted(r.status_code for r in replies) == [200, 401]
        winner = next(r.json() for r in replies if r.status_code == 200)
        assert winner["recoveryCode"] != reset["code"]
        assert await db.sessions.count_documents({"user_id": {"$exists": True}}) == 1
        assert (await current.get("/api/session")).json()["user"] is None
    async with browser(app) as c:
        assert (await c.post("/api/auth/recover", json=reset)).status_code == 401
        assert (await c.post("/api/auth/login", json=body)).status_code == 401
        assert (
            await c.post("/api/auth/login", json={**body, "password": reset["password"]})
        ).status_code == 200


async def test_expired_cookie_rejected_before_ttl(app, db):
    async with browser(app) as c:
        await register(c, credentials())
        await db.sessions.update_many(
            {}, {"$set": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)}}
        )
        assert (await c.post("/api/auth/logout")).status_code == 401


async def test_rate_limit_and_private_errors(app):
    async with browser(app) as c:
        data = credentials()
        bad = await c.post("/api/auth/register", json={**data, "username": "@"})
        assert bad.status_code == 422 and data["password"] not in bad.text
        for _ in range(5):
            assert (await c.post("/api/auth/login", json=data)).status_code == 401
        r = await c.post("/api/auth/login", json=data)
        assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


async def test_duplicate_registration_rolls_back(app, db):
    async with browser(app) as first, browser(app) as second:
        results = await asyncio.gather(
            first.post("/api/auth/register", json=credentials()),
            second.post("/api/auth/register", json=credentials("test_USER")),
        )
        assert sorted(r.status_code for r in results) == [201, 409]
        assert await db.users.count_documents({}) == 1
        assert await db.sessions.count_documents({"user_id": {"$exists": True}}) == 1


async def test_background_session_snapshot_does_not_extend_lifetime(app, db):
    async with browser(app) as c:
        await register(c, credentials())
        assert (await c.post("/api/security/timezone", json={"timezone": "Europe/Kyiv"})).is_success
        before = await db.sessions.find_one({"user_id": {"$exists": True}})
        result = await c.get("/api/session/current")
        assert result.json()["user"]["timezone"] == "Europe/Kyiv"
        assert result.json()["csrfToken"] == c.headers["x-csrf-token"]
        assert await db.sessions.find_one({"_id": before["_id"]}) == before
        await db.sessions.delete_one({"_id": before["_id"]})
        assert (await c.get("/api/session/current")).status_code == 401
