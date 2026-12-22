import pytest
from conftest import browser, credentials, register
from pydantic import ValidationError

from zeroone_delivery.core.features import Connections, features, load_connections


def test_configuration_rejects_invalid_modules_and_reads_only_enabled_secrets():
    for modules in [
        {"apiKeys": True},
        {"storage": True},
        {"miniApp": True},
        {"notifications": True},
        {"telegramDelivery": True},
        {"unknown": True},
        {"google": "false"},
    ]:
        with pytest.raises(ValidationError):
            features({"profile": "minimal", "modules": modules})
    with pytest.raises(ValueError):
        features({"profile": "other"})
    config = features({"profile": "minimal"})
    assert load_connections(config, {"KIT_CONNECTION_KEYS": "invalid"}) == Connections()
    extended = features({"profile": "extended"})
    with pytest.raises(ValueError):
        Connections().validate_for(extended)
    with pytest.raises(ValueError):
        load_connections(extended, {})
    assert not config.worker


def test_extended_checks_bot_identity_and_private_key_ring():
    from test_bots import ENV

    m = features({"profile": "extended"})
    load_connections(m, ENV).validate_for(m)
    for bad in [
        {"KIT_TELEGRAM_CLIENT_ID": "999999"},
        {"KIT_TELEGRAM_BOT_TOKEN": "invalid"},
        {"KIT_TELEGRAM_WEBHOOK_SECRET": "short"},
        {"KIT_CONNECTION_KEY_ID": "unknown"},
        {"KIT_CONNECTION_KEYS": '{"k1":"AQID"}'},
        {"KIT_CONNECTION_KEYS": '{"k1":"invalid"}'},
    ]:
        with pytest.raises(ValueError):
            load_connections(m, ENV | bad).validate_for(m)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "app",
    [{"modules": features({"profile": p})} for p in ["minimal", "standard", "team"]],
    indirect=True,
)
async def test_profile_surface_and_provisioning(app, db):
    m = app.state.settings.modules
    async with browser(app) as c:
        assert (await c.get("/api/features")).json() == m.model_dump()
        assert (await c.get("/health/ready")).is_success
        await register(c, credentials())
        assert await db.workspaces.count_documents({"personal": True}) == 1
        for path, enabled in [
            ("files", m.storage),
            ("avatar", m.storage),
            ("notifications", m.notifications),
            ("workspaces", m.collaboration),
            ("keys", m.apiKeys),
            ("external", False),
            ("bots", False),
        ]:
            assert (await c.get("/api/" + path)).status_code == (200 if enabled else 404)
        assert bool(app.state.storage) == m.storage
        assert ("/health/worker" in app.openapi()["paths"]) == m.worker


@pytest.mark.asyncio
async def test_existing_team_data_hidden_if_collaboration_is_disabled(app, db):
    from httpx import ASGITransport, AsyncClient
    from test_files import commit, info, reserve, send, upload
    from test_teams import choose, team

    from product.api import build_api

    async with browser(app) as c:
        await register(c, credentials())
        wid = await team(c)
        await choose(c, wid)
        v = await upload(c, info(wid, b"shared"), b"shared")
        pending = await reserve(c, info(wid, b"pending"))
        await send(c, pending, b"pending")
        settings = app.state.settings.model_copy(update={"modules": features({"profile": "standard"})})
        standard = build_api(settings)
        async with (
            standard.router.lifespan_context(standard),
            AsyncClient(
                transport=ASGITransport(standard),
                base_url=settings.origin,
                headers={"origin": settings.origin, "x-csrf-token": c.headers["x-csrf-token"]},
                cookies=c.cookies,
            ) as other,
        ):
            assert (await other.get("/api/files")).json()["files"] == []
            assert (await other.get("/api/files/content?versionId=" + v["id"])).status_code == 404
            assert (
                await other.get("/api/files/versions", params={"fileId": v["fileId"], "before": 2})
            ).status_code == 404
            assert (
                await other.post("/api/files/delete", json={"fileId": v["fileId"], "baseVersion": 1})
            ).status_code == 404
            assert (await other.post("/api/uploads", json=info(wid, b"a"))).status_code == 404
            assert (await commit(other, pending)).status_code == 404
        assert (await c.get("/api/files/content?versionId=" + v["id"])).content == b"shared"


def test_independent_features():
    jobs = features({"profile": "minimal", "modules": {"worker": True}})
    assert jobs.worker and not jobs.storage
    notes = features({"profile": "minimal", "modules": {"notifications": True, "worker": True}})
    assert notes.notifications and not notes.storage
    assert not features({"profile": "core"}).identity
    with pytest.raises(ValueError):
        features({"profile": "core", "modules": {"collaboration": True}})


@pytest.mark.asyncio
async def test_no_identity_api(app, db):
    from httpx import ASGITransport, AsyncClient

    from product.api import build_api

    server = build_api(app.state.settings.model_copy(update={"modules": features({"profile": "core"})}))
    async with (
        server.router.lifespan_context(server),
        AsyncClient(transport=ASGITransport(server), base_url="http://test") as c,
    ):
        assert (await c.get("/health/ready")).is_success
        assert (await c.get("/api/session")).status_code == 404
        assert not (await c.get("/api/features")).json()["identity"]
        assert not await db.sessions.count_documents({})


def test_disabled_mail_does_not_need_smtp(reference_profiles, monkeypatch):
    from test_operations import environment

    from product.api import build_api
    from product.runtime import server_settings

    env = {k: v for k, v in environment().items() if not k.startswith("KIT_SMTP")}
    cfg = server_settings(env | {"KIT_ACCOUNT_EMAIL": "false"})
    assert not cfg.account_smtp and not cfg.smtp
    assert "/api/security/email/start" not in build_api(cfg).openapi()["paths"]
    with pytest.raises(ValueError):
        server_settings(env | {"KIT_ACCOUNT_EMAIL": "typo"})
    env.pop("KIT_SESSION_SECRET")
    env.pop("KIT_FACTOR_KEYS")
    from product.config import PRODUCT

    monkeypatch.setitem(PRODUCT, "web", True)
    with pytest.raises(ValueError, match="Web requires identity"):
        server_settings(env | {"KIT_PROFILE": "core"})
    monkeypatch.setitem(PRODUCT, "web", False)
    assert not server_settings(env | {"KIT_PROFILE": "core"}).modules.identity


@pytest.mark.asyncio
async def test_worker_profile_change_cannot_report_ready(app, db):
    from product.operations import monitor
    from product.worker import Worker, active_worker
    from zeroone_delivery.jobs.queue import enqueue

    cfg = app.state.settings
    await Worker(db, cfg, app.state.storage).pulse()
    await enqueue(db, None, "cleanup", "a" * 32)
    other = cfg.model_copy(
        update={"modules": features({"profile": "minimal", "modules": {"worker": True}})}
    )
    assert not await active_worker(db, other)
    assert (await monitor(db, other, cfg.object_folder, None))["queue"]["blocked"] == 1
