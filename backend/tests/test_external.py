import hmac
import json
import secrets
import time
from base64 import b64encode
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import pytest
from authlib.oauth2.rfc7636 import create_s256_code_challenge
from conftest import ORIGIN, browser, credentials, register
from joserfc import jwt
from joserfc.jwk import RSAKey

from zeroone_delivery.core.features import Connections, Features, Provider
from zeroone_delivery.integrations.oidc import CALLBACK, GOOGLE
from zeroone_delivery.integrations.oidc import TELEGRAM as ISSUER

BOT = "12345:" + secrets.token_urlsafe(32)
SECRET = secrets.token_urlsafe(32)
CFG = {
    "modules": Features(google=True, telegram=True, miniApp=True),
    "connections": Connections(
        google=Provider(client_id="google-test", client_secret=SECRET),
        telegram=Provider(client_id="12345", client_secret=SECRET),
        bot_token=BOT,
    ),
}
pytestmark = [pytest.mark.asyncio, pytest.mark.parametrize("app", [CFG], indirect=True)]


@pytest.fixture
def oidc(monkeypatch):
    secret = SECRET
    signing = RSAKey.generate_key(parameters={"kid": "test"})
    remote = SimpleNamespace(
        calls=[],
        overrides={},
        signing=signing,
        failure=False,
        before_reply=None,
        codes={},
        access_token=secrets.token_urlsafe(32),
    )

    async def handle(self, request):
        google = request.url.host in ("www.googleapis.com", "oauth2.googleapis.com")
        remote.calls.append(request.url.path)
        if request.method == "GET":
            assert str(request.url) == (
                "https://www.googleapis.com/oauth2/v3/certs"
                if google
                else ISSUER + "/.well-known/jwks.json"
            )
            assert "authorization" not in request.headers
            return httpx.Response(200, json={"keys": [signing.as_dict()]})
        assert request.method == "POST" and str(request.url) == (
            "https://oauth2.googleapis.com/token" if google else ISSUER + "/token"
        )
        if not google:
            assert (
                request.headers["Authorization"]
                == "Basic " + b64encode(("12345:" + secret).encode()).decode()
            )
        params = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        assert (
            params["grant_type"] == "authorization_code" and params["redirect_uri"] == ORIGIN + CALLBACK
        )
        if google:
            assert params["client_secret"] == secret
        flow = remote.codes[params["code"]]
        remote.verifier = params["code_verifier"]
        assert create_s256_code_challenge(remote.verifier) == flow["code_challenge"]
        if remote.failure:
            return httpx.Response(503)
        if remote.before_reply:
            await remote.before_reply()
        now = int(time.time())
        claims = {
            "iss": GOOGLE if google else ISSUER,
            "id": 123456,
            "aud": "google-test" if google else "12345",
            "sub": "stable-id",
            "iat": now,
            "exp": now + 120,
            "nonce": flow["nonce"],
            "preferred_username": "changing_name",
        } | remote.overrides
        remote.id_token = jwt.encode({"alg": "RS256", "kid": "test"}, claims, remote.signing)
        return httpx.Response(
            200, json={"id_token": remote.id_token, "access_token": remote.access_token}
        )

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    return remote


async def flow(c, oidc, provider, pwd=None):
    data = {"provider": provider}
    if pwd:
        data.update(password=pwd)
    result = await c.post("/api/external/" + ("link" if pwd else "start"), json=data)
    assert result.is_success, result.text
    url = urlsplit(result.json()["authorizationUrl"])
    assert url.netloc == ("accounts.google.com" if provider == "google" else "oauth.telegram.org")
    params = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert "code_verifier" not in params and SECRET not in result.text
    assert params["code_challenge_method"] == "S256" and params["redirect_uri"] == ORIGIN + CALLBACK
    code = secrets.token_urlsafe(32)
    oidc.codes[code] = params
    return {"code": code, "state": params["state"]}


@pytest.mark.parametrize("provider", ["google", "telegram"])
async def test_explicit_link_login_revocation_and_replay(app, oidc, db, provider):
    async with browser(app) as a, browser(app) as b, browser(app) as other:
        user = credentials()
        await register(a, user)
        params = await flow(a, oidc, provider, user["password"])
        path = "/api/external/finish"
        assert (await b.post(path, json=params)).status_code == 401
        assert not oidc.calls
        assert (await a.post(path, json=params)).json()["linked"]
        assert (await a.post(path, json=params)).status_code == 401
        assert (await a.get("/api/external")).json()["providers"] == [provider]
        second = credentials("someone")
        await register(other, second)
        assert (
            await other.post(path, json=await flow(other, oidc, provider, second["password"]))
        ).status_code == 409
        result = (await b.post(path, json=await flow(b, oidc, provider))).json()
        assert result["ticket"] and not result["linked"]
        data = {"ticket": result["ticket"]}
        response = await b.post("/api/external/login", json=data)
        assert response.is_success and response.json()["user"]["username"] == user["username"]
        assert response.json()["csrfToken"] != b.headers["x-csrf-token"]
        assert not await db.auth_flows.count_documents({})
        assert (
            await a.post(
                "/api/external/unlink", json={"provider": provider, "password": user["password"]}
            )
        ).is_success
        assert (await b.get("/api/session")).json()["user"] is None
        assert not (await a.get("/api/external")).json()["providers"]
        assert SECRET not in str(await db.events.find({}).to_list())


async def test_checks_nonce_audience_issuer_lifetime_and_no_email_merge(app, oidc, db):
    async with browser(app) as c:
        for bad in [
            {"aud": "other"},
            {"nonce": "other"},
            {"exp": 0},
            {"iss": "https://other.invalid"},
            {"azp": "other"},
            {"iat": int(time.time()) + 500},
        ]:
            oidc.overrides = bad
            r = await c.post("/api/external/finish", json=await flow(c, oidc, "google"))
            assert r.status_code == 401
        oidc.overrides = {"email": "same@example.org", "email_verified": True}
        assert (
            await c.post("/api/external/finish", json=await flow(c, oidc, "google"))
        ).status_code == 401
        assert not await db.users.count_documents({})
        oidc.failure = True
        assert (
            await c.post("/api/external/finish", json=await flow(c, oidc, "telegram"))
        ).status_code == 503


def signed(at=None):
    data = {
        "auth_date": str(int(time.time()) if at is None else at),
        "user": json.dumps({"id": 123456}),
        "query_id": secrets.token_hex(8),
    }
    secret = hmac.digest(b"WebAppData", BOT.encode(), "sha256")
    data["hash"] = hmac.digest(
        secret, "\n".join(k + "=" + v for k, v in sorted(data.items())).encode(), "sha256"
    ).hex()
    return urlencode(data)


async def test_mini_signed_once_and_second_factor(app, oidc, db):
    import pyotp

    async with browser(app) as a, browser(app) as b:
        u = credentials()
        await register(a, u)
        assert (
            await a.post("/api/external/finish", json=await flow(a, oidc, "telegram", u["password"]))
        ).is_success
        secret = pyotp.random_base32()
        await db.users.update_one(
            {},
            {
                "$set": {
                    "totp": app.state.accounts.vault.encrypt(secret.encode()),
                    "last_step": 0,
                    "backups": [],
                }
            },
        )
        path = "/api/external/mini"
        valid = signed()
        for bad in [
            signed(1),
            signed(int(time.time()) + 120),
            valid + "&hash=x",
            valid + "&new=1",
            "notvalid",
        ]:
            assert (await b.post(path, json={"initData": bad})).status_code == 401
        login = (await b.post(path, json={"initData": valid})).json()
        assert login["twoFactor"]
        assert (await b.post(path, json={"initData": valid})).status_code == 401
        data = {"ticket": login["ticket"]}
        assert (await b.post("/api/external/login", json=data)).json()["error"][
            "code"
        ] == "factor.required"
        assert (
            await b.post("/api/external/login", json={**data, "factor": pyotp.TOTP(secret).now()})
        ).is_success
        assert not await db.auth_flows.count_documents({"op": "grant"})
        assert await db.rate_limits.count_documents({"count": 0}) == 1


async def test_stale_client_requires_relink(app, oidc, db):
    async with browser(app) as client:
        user = credentials()
        await register(client, user)
        params = await flow(client, oidc, "google", user["password"])
        assert (await client.post("/api/external/finish", json=params)).is_success
        await db.external_ids.update_one({}, {"$set": {"client": "old-client"}})
        links = (await client.get("/api/external")).json()
        assert links["providers"] == [] and links["reconnect"] == ["google"]
        assert (
            await client.post(
                "/api/external/unlink", json={"provider": "google", "password": user["password"]}
            )
        ).is_success
        assert not (await client.get("/api/external")).json()["reconnect"]
