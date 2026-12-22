import secrets
import tomllib
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from pymongo import AsyncMongoClient

from local_mongo import free_port, local_uri, replica
from migrations.runner import migrate
from product import config
from product.api import build_api
from product.operations import provision_storage
from zeroone_delivery.core import features
from zeroone_delivery.core.config import Settings


@pytest.fixture
def reference_profiles(tmp_path, monkeypatch):
    """Exercise preset defaults independently of the product's kit.toml overrides."""
    from pathlib import Path

    source = Path(features.__file__).with_name("profiles.toml")
    (tmp_path / "kit.toml").write_text(tomllib.loads(source.read_text())["settings"])
    monkeypatch.setattr(config, "ROOT", tmp_path)


@pytest.fixture(scope="session")
def mongo_uri(tmp_path_factory):
    port = free_port()
    with replica(tmp_path_factory.mktemp("kit-replica"), port):
        yield local_uri(port)


@pytest_asyncio.fixture
async def db(mongo_uri):
    async with AsyncMongoClient(mongo_uri, tz_aware=True, serverSelectionTimeoutMS=2500) as client:
        yield client["test_" + uuid4().hex]


ORIGIN = "http://127.0.0.1:3210"


@pytest_asyncio.fixture
async def app(db, mongo_uri, tmp_path, request):
    await migrate(db)
    params = getattr(request, "param", "open")
    options = params if isinstance(params, dict) else {"registration": params}
    settings = Settings(
        origin=ORIGIN,
        product_name=config.PRODUCT["name"],
        **options,
        mail_folder=tmp_path / "mail",
        object_folder=tmp_path / "objects",
        mongo_uri=mongo_uri,
        database=db.name,
        session_secret=secrets.token_urlsafe(32),
    )
    await provision_storage(db, settings)
    api = build_api(settings)
    async with api.router.lifespan_context(api):
        yield api


@asynccontextmanager
async def browser(app):
    async with AsyncClient(
        transport=ASGITransport(app), base_url=ORIGIN, headers={"origin": ORIGIN}
    ) as client:
        r = await client.get("/api/session")
        assert r.status_code == 200
        assert r.json()["user"] is None
        assert "httponly" in r.headers["set-cookie"].lower()
        client.headers["x-csrf-token"] = r.json()["csrfToken"]
        yield client


def credentials(name="Test_User"):
    return {"username": name, "password": secrets.token_urlsafe(24)}


async def register(client, body):
    result = await client.post("/api/auth/register", json=body)
    assert result.status_code == 201
    state = result.json()
    assert state["csrfToken"] != client.headers["x-csrf-token"]
    client.headers["x-csrf-token"] = state["csrfToken"]
    return state
