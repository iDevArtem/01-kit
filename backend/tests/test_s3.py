import asyncio
import base64
import json
from io import BytesIO

import pytest
from botocore.exceptions import ClientError
from botocore.response import StreamingBody
from botocore.stub import Stubber
from conftest import browser, credentials, register
from pydantic import SecretStr
from test_files import commit, info, state

from zeroone_delivery.core.config import S3Options
from zeroone_delivery.storage import ObjectRef
from zeroone_delivery.storage.s3 import S3Storage


def test_s3_shared_key_hash_and_failure() -> None:
    cfg = S3Options(
        s3_bucket="test",
        s3_prefix="private",
        s3_endpoint="https://s3.invalid",
        s3_access_key_id=SecretStr("fixture"),
        s3_secret_access_key=SecretStr("fixture"),
        s3_region="us-east-1",
    )
    ref = ObjectRef.describe(b"file", "owner", "text/plain")
    key = {"Key": "private/" + ref.version, "Bucket": "test"}

    async def check() -> None:
        api = S3Storage(cfg)
        with Stubber(api.client) as stub:
            query = {"Bucket": "test", "Prefix": "private/", "MaxKeys": 1}
            for listing, empty in (({"KeyCount": 0}, True), ({"KeyCount": 1}, False), ({}, False)):
                stub.add_response("list_objects_v2", listing, query)
                assert await api.empty() is empty
            put = {**key, "Body": b"file", "ContentType": "text/plain", "IfNoneMatch": "*"}
            stub.add_response("put_object", {}, put)
            stub.add_client_error(
                "put_object", "PreconditionFailed", http_status_code=412, expected_params=put
            )
            await api.put_version(ref, b"file")
            with pytest.raises(FileExistsError):
                await api.put_version(ref, b"file")
            stub.assert_no_pending_responses()
        await api.close()
        worker = S3Storage(cfg)
        with Stubber(worker.client) as stub:
            for data in (b"file", b"fake"):
                stub.add_response("get_object", {"Body": StreamingBody(BytesIO(data), 4)}, key)
            stub.add_client_error(
                "get_object", "ServiceUnavailable", http_status_code=503, expected_params=key
            )
            assert await worker.get(ref) == b"file"
            with pytest.raises(ValueError):
                await worker.get(ref)
            with pytest.raises(ClientError):
                await worker.get(ref)
            stub.assert_no_pending_responses()
        await worker.close()

    asyncio.run(check())


DIRECT = S3Options(
    s3_bucket="test",
    s3_prefix="private",
    s3_endpoint="https://s3.invalid",
    s3_access_key_id="fixture",
    s3_secret_access_key="fixture",
    direct=True,
)


@pytest.fixture(autouse=True)
def isolated_bucket(monkeypatch):
    check = S3Storage.check

    async def verify(storage):
        with Stubber(storage.client) as stub:
            stub.add_response("head_bucket", {}, {"Bucket": storage.bucket})
            await check(storage)
            stub.assert_no_pending_responses()

    monkeypatch.setattr(S3Storage, "check", verify)


@pytest.mark.asyncio
@pytest.mark.parametrize("app", [{"s3": DIRECT}], indirect=True)
@pytest.mark.parametrize(
    ("payload", "mime"),
    [
        (b"hello", "text/plain"),
        (b"wrong", "text/plain"),
        (b"longer", "text/plain"),
        (b"hello", "image/jpeg"),
    ],
)
async def test_direct_upload_checks_real_bytes_and_promotes_to_separate_key(app, db, payload, mime):
    legitimate = payload == b"hello" and mime == "text/plain"
    storage = app.state.storage
    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        result = (await c.post("/api/uploads", json=info(wid, b"hello"))).json()
        ticket = result["uploadId"]
        row = await db.uploads.find_one({"_id": ticket})
        signed = result["direct"]["fields"]
        policy = json.loads(base64.b64decode(signed["policy"]))
        key = "private/" + row["stage"]
        assert signed["key"] == key and {"key": key} in policy["conditions"]
        assert ["content-length-range", 5, 5] in policy["conditions"]
        assert {"Content-Type": "text/plain"} in policy["conditions"]
        assert row["original"] != row["stage"]
        with Stubber(storage.client) as stub:
            stub.add_response(
                "get_object",
                {"Body": StreamingBody(BytesIO(payload), len(payload)), "ContentType": mime},
                {"Bucket": "test", "Key": key},
            )
            if legitimate:
                stub.add_response(
                    "put_object",
                    {},
                    {
                        "Bucket": "test",
                        "Key": "private/" + row["original"],
                        "Body": payload,
                        "ContentType": "text/plain",
                        "IfNoneMatch": "*",
                    },
                )
            assert (await commit(c, ticket)).status_code == (200 if legitimate else 422)
            stub.assert_no_pending_responses()
        files = (await c.get("/api/files")).json()
        assert files["reserved"] == 0 and files["used"] == (5 if legitimate else 0)


@pytest.mark.asyncio
async def test_discard_removes_late_versions_only_for_reserved_key():
    cfg = S3Options(
        s3_bucket="test",
        s3_prefix="private",
        s3_endpoint="https://s3.invalid",
        s3_access_key_id="fixture",
        s3_secret_access_key="fixture",
    )
    api = S3Storage(cfg)
    ident = "a" * 32
    key = {"Key": "private/" + ident, "Bucket": "test"}
    with Stubber(api.client) as stub:
        for version in ["late", "original"]:
            stub.add_response("head_object", {"ETag": "etag", "VersionId": version}, key)
            stub.add_response("delete_object", {}, dict(key, VersionId=version, IfMatch="etag"))
        stub.add_client_error("head_object", "404", http_status_code=404, expected_params=key)
        await api.discard(ident)
        stub.assert_no_pending_responses()
    await api.close()


def test_worker_readiness_distinguishes_s3_destinations_without_credentials():
    from product.worker import worker_config
    from zeroone_delivery.core.config import Settings

    cfg = Settings(
        origin="http://127.0.0.1:3210",
        mongo_uri="mongodb://127.0.0.1:27017/?replicaSet=kit_local&directConnection=true",
        database="kit_development",
        session_secret="x" * 48,
        s3=S3Options(
            s3_bucket="files",
            s3_prefix="restore_one",
            s3_endpoint="https://s3.invalid",
            s3_access_key_id=SecretStr("private-fixture-id"),
            s3_secret_access_key=SecretStr("private-fixture-key"),
        ),
    )
    expected = worker_config(cfg, [])
    assert "private-fixture" not in str(expected)
    for change in (
        {"s3_prefix": "restore_two"},
        {"s3_endpoint": "https://other.invalid"},
        {"s3_bucket": "other"},
    ):
        other = cfg.model_copy(update={"s3": cfg.s3.model_copy(update=change)})
        assert worker_config(other, []) != expected
    assert worker_config(cfg.model_copy(update={"s3": None}), []) != expected


@pytest.mark.asyncio
@pytest.mark.parametrize("app", [{"s3": DIRECT}], indirect=True)
async def test_s3_binding_blocks_other_prefix_but_permits_secret_rotation(app, db):
    from product.operations import provision_storage
    from product.worker import Worker
    from zeroone_delivery.jobs.queue import enqueue
    from zeroone_delivery.storage import require_binding

    original = app.state.settings
    await enqueue(db, None, "cleanup", "staging")
    wrong = DIRECT.model_copy(update={"s3_prefix": "another"})
    cfg = original.model_copy(update={"s3": wrong})
    with pytest.raises(OSError, match="storage"):
        await provision_storage(db, cfg)
    stale = S3Storage(wrong)
    rotated = S3Storage(DIRECT.model_copy(update={"s3_secret_access_key": SecretStr("rotated")}))
    try:
        with Stubber(stale.client), pytest.raises(OSError, match="storage"):
            await Worker(db, cfg, stale).once()
        assert (await db.jobs.find_one({}))["attempts"] == 0
        await require_binding(db, rotated)
        assert (await db.storage_bindings.find_one({}))["target"] == {
            "s3_endpoint": "https://s3.invalid",
            "s3_bucket": "test",
            "s3_prefix": "private",
        }
        assert await Worker(db, original, app.state.storage).once()
    finally:
        await stale.close()
        await rotated.close()
