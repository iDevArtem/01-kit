import asyncio

import pyotp
import pytest
from conftest import browser, credentials, register

pytestmark = pytest.mark.asyncio


async def test_totp_replay_reset_and_one_time_backups(app, db):
    body = credentials()
    async with browser(app) as a, browser(app) as b, browser(app) as c:
        account = await register(a, body)
        password = {"password": body["password"]}
        result = await a.post("/api/security/totp/start", json=password)
        assert result.status_code == 200
        secret = result.json()["secret"]
        assert secret not in str(await db.users.find_one({}))
        assert not (await a.get("/api/security")).json()["twoFactor"]
        otp = pyotp.TOTP(secret).now()
        result = await a.post("/api/security/totp/confirm", json={"code": otp})
        assert result.status_code == 200
        codes = result.json()["codes"]
        assert len(set(codes)) == 8
        stored = str(await db.users.find_one({}))
        assert secret not in stored and all(code not in stored for code in codes)
        assert (await b.post("/api/auth/login", json=body)).status_code == 401
        assert (await b.post("/api/auth/login", json={**body, "factor": otp})).status_code == 401
        reset = {**credentials(), "code": account["recoveryCode"]}
        assert (await b.post("/api/auth/recover", json=reset)).status_code == 401
        login = {**body, "factor": codes[0]}
        results = await asyncio.gather(
            *(client.post("/api/auth/login", json=login) for client in (b, c))
        )
        assert sorted(r.status_code for r in results) == [200, 401]
        assert (
            await a.post("/api/security/totp/disable", json={**password, "factor": codes[0]})
        ).status_code == 401
        async with browser(app) as d:
            result = await d.post("/api/auth/recover", json={**reset, "factor": codes[1]})
            assert result.status_code == 200
            assert (await d.get("/api/security")).json()["twoFactor"]
            assert (await a.get("/api/security")).status_code == 401
            assert (
                await d.post(
                    "/api/security/totp/disable",
                    json={"password": reset["password"], "factor": codes[2]},
                    headers={"x-csrf-token": result.json()["csrfToken"]},
                )
            ).is_success
            assert not (await d.get("/api/security")).json()["twoFactor"]


@pytest.mark.parametrize("app", ["invite", "closed"], indirect=True)
async def test_registration_policy_and_single_use(app, db):
    from zeroone_delivery.identity.security import issue_signup_code

    async with browser(app) as a, browser(app) as b:
        mode = (await a.get("/api/session")).json()["registration"]
        assert (await a.post("/api/auth/register", json=credentials())).status_code == 403
        code = await issue_signup_code(db, app.state.accounts.keys.recovery)
        results = await asyncio.gather(
            *(
                c.post("/api/auth/register", json={**credentials(name), "signupCode": code})
                for c, name in ((a, "first"), (b, "second"))
            )
        )
        assert sorted(r.status_code for r in results) == ([201, 403] if mode == "invite" else [403, 403])
        assert await db.members.count_documents({}) == (1 if mode == "invite" else 0)
        assert not await db.workspaces.count_documents({"personal": False})


async def test_confirmed_email_login_and_device_ownership(app, tmp_path, db):
    from email.parser import BytesParser
    from email.policy import default

    async with browser(app) as a, browser(app) as b, browser(app) as other:
        body = credentials()
        await register(a, body)
        await register(other, credentials("outsider"))
        password = {"password": body["password"]}
        email = "A.User@example.org"
        login = {**password, "username": email.lower()}
        assert (
            await a.post("/api/security/email/start", json={**password, "address": email})
        ).is_success
        assert (await b.post("/api/auth/login", json=login)).status_code == 401
        message = BytesParser(policy=default).parsebytes(
            next((tmp_path / "mail").glob("*.eml")).read_bytes()
        )
        token = message.get_content().strip().splitlines()[-1]
        assert token not in str(await db.challenges.find_one({}))
        for client, expected in [(other, 401), (a, 204), (a, 401)]:
            assert (
                await client.post("/api/security/email/confirm", json={"code": token})
            ).status_code == expected
        assert (await b.post("/api/auth/login", json=login)).is_success
        assert (await a.post("/api/security/timezone", json={"timezone": "Europe/Kyiv"})).is_success
        snapshot = (await b.get("/api/security")).json()
        assert snapshot["timezone"] == "Europe/Kyiv" and snapshot["email"] == email.lower()
        assert len(snapshot["devices"]) == 2
        device = next(d["id"] for d in snapshot["devices"] if d["current"])
        for client, expected in [(other, 404), (a, 204)]:
            assert (
                await client.post("/api/security/devices/revoke", json={"deviceId": device})
            ).status_code == expected
        assert (await b.get("/api/security")).status_code == 401
        assert (await a.post("/api/security/email/remove", json=password)).is_success
        events = str(await db.events.find().to_list())
        assert email.lower() not in events and token not in events and password["password"] not in events


async def test_change_password_fences_sessions_and_pending_challenges(app, db):
    from datetime import UTC, datetime, timedelta

    body = credentials()
    async with browser(app) as a, browser(app) as b, browser(app) as c:
        await register(a, body)
        assert (await b.post("/api/auth/login", json=body)).is_success
        assert (
            await a.post("/api/security/timezone", json={"timezone": "invalid/zone"})
        ).status_code == 422
        pending = {"address": "test@example.org", "password": body["password"]}
        assert (await a.post("/api/security/email/start", json=pending)).is_success
        assert (await a.get("/api/security")).json()["pendingEmail"] == pending["address"]
        new = credentials()
        assert (
            await a.post(
                "/api/security/password", json={"password": "wrong", "newPassword": new["password"]}
            )
        ).status_code == 401
        assert (
            await a.post(
                "/api/security/password",
                json={"password": body["password"], "newPassword": new["password"]},
            )
        ).is_success
        assert (await b.get("/api/security")).status_code == 401
        assert (await a.get("/api/security")).json()["pendingEmail"] is None
        assert (await c.post("/api/auth/login", json=body)).status_code == 401
        assert (await c.post("/api/auth/login", json=new)).is_success
        await db.sessions.update_many(
            {}, {"$set": {"last_seen_at": datetime.now(UTC) - timedelta(hours=1)}}
        )
        assert (await c.get("/api/workspaces")).is_success
        assert not await db.sessions.count_documents(
            {"last_seen_at": {"$gt": datetime.now(UTC) - timedelta(minutes=1)}}
        )
        assert (await a.post("/api/security/devices/revoke", json={})).status_code == 204
        assert (await c.get("/api/workspaces")).status_code == 401


async def test_totp_setup_binding_expiry_and_rotation(app, db):
    import secrets
    from datetime import UTC, datetime, timedelta

    from pydantic import SecretStr

    from zeroone_delivery.core.errors import Problem
    from zeroone_delivery.identity.factors import cipher, decrypted

    body = credentials()
    async with browser(app) as a, browser(app) as b:
        await register(a, body)
        result = await b.post("/api/auth/login", json=body)
        b.headers["x-csrf-token"] = result.json()["csrfToken"]
        setup = (await a.post("/api/security/totp/start", json={"password": body["password"]})).json()
        assert setup["image"].startswith("data:image/png;base64,")
        secret = setup["secret"]
        otp = {"code": pyotp.TOTP(secret).now()}
        assert (await b.post("/api/security/totp/confirm", json=otp)).status_code == 409
        await db.users.update_one(
            {}, {"$set": {"pending_totp.until": datetime.now(UTC) - timedelta(seconds=1)}}
        )
        assert (await a.post("/api/security/totp/confirm", json=otp)).status_code == 409
        settings = app.state.settings
        old = (await db.users.find_one({}))["pending_totp"]["secret"]
        new = SecretStr(secrets.token_urlsafe(48))
        ring = cipher(settings.model_copy(update={"factor_keys": (new, settings.session_secret)}))
        current = cipher(settings.model_copy(update={"factor_keys": (new,)}))
        with pytest.raises(Problem):
            decrypted(current, old)
        assert decrypted(current, ring.rotate(old)) == secret


async def test_timezone_rejects_stale_tab(app):
    async with browser(app) as c:
        await register(c, credentials())
        first = (await c.get("/api/security")).json()["version"]
        path = "/api/security/timezone"
        assert (await c.post(path, json={"timezone": "Europe/Kyiv", "version": first})).is_success
        assert (await c.post(path, json={"timezone": "UTC", "version": first})).status_code == 409
        current = (await c.get("/api/session/current")).json()["user"]
        assert current["timezone"] == "Europe/Kyiv" and current["version"] > first
