import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4

import pytest
from conftest import browser, credentials, register
from PIL import Image
from test_teams import choose, edit, state, team

pytestmark = pytest.mark.asyncio


def info(wid, data, **other):
    return {
        "workspaceId": wid,
        "name": "report.txt",
        "mime": "text/plain",
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "requestId": uuid4().hex,
        **other,
    }


async def reserve(c, meta):
    r = await c.post("/api/uploads", json=meta)
    assert r.status_code == 200, r.text
    return r.json()["uploadId"]


async def send(c, ticket, data):
    return await c.put(
        "/api/uploads/data",
        content=data,
        headers={"x-upload-id": ticket, "content-type": "application/octet-stream"},
    )


async def commit(c, ticket):
    return await c.post("/api/uploads/complete", json={"uploadId": ticket})


async def upload(c, meta, data):
    ticket = await reserve(c, meta)
    assert (await send(c, ticket, data)).status_code == 204
    response = await commit(c, ticket)
    assert response.status_code == 200, response.text
    return response.json()


async def test_immutable_versions_replay_and_cross_account(app, db):
    async with browser(app) as c, browser(app) as other:
        await register(c, credentials())
        await register(other, credentials("second"))
        wid = (await state(c))["current"]["id"]
        data = b"hello"
        meta = info(wid, data)
        first = await upload(c, meta, data)
        assert (await commit(c, await reserve(c, meta))).json() == first
        assert (await c.post("/api/uploads", json={**meta, "name": "other.txt"})).status_code == 409
        next_meta = info(wid, b"world!", fileId=first["fileId"], baseVersion=1)
        second = await upload(c, next_meta, b"world!")
        assert second["number"] == 2 and first["fileId"] == second["fileId"]
        url = "/api/files/content?versionId=" + first["id"]
        assert (await other.get(url)).status_code == 404
        assert (await other.post("/api/uploads", json=info(wid, b"foreign"))).status_code == 404
        r = await c.get(url)
        assert r.content == data and r.headers["content-disposition"].startswith("attachment")
        listing = (await c.get("/api/files")).json()
        assert len(listing["files"][0]["versions"]) == 2
        assert listing["used"] == 11 and listing["reserved"] == 0
        assert await db.jobs.count_documents({"kind": "notify"}) == 2


async def test_quota_race_and_release(app):
    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        # Reserve the configured quota with in-flight uploads only.
        limits = (await c.get("/api/files")).json()
        size = limits["maxSize"]
        count = limits["limit"] // size
        assert 1 <= count <= 64
        requests = [
            c.post("/api/uploads", json={**info(wid, b"test"), "size": size}) for _ in range(count + 1)
        ]
        results = await asyncio.gather(*requests)
        assert sum(r.status_code == 200 for r in results) == count
        assert sum(r.status_code == 413 for r in results) == 1
        ticket = next(r.json()["uploadId"] for r in results if r.is_success)
        assert (await c.post("/api/uploads/cancel", json={"uploadId": ticket})).is_success
        assert (await c.get("/api/files")).json()["reserved"] == (count - 1) * size


async def test_recheck_permissions_on_commit(app):
    async with browser(app) as owner, browser(app) as member:
        await register(owner, credentials("owner01"))
        await register(member, credentials("writer"))
        wid = await team(owner)
        await choose(owner, wid)
        await edit(owner, "invite", username="writer", role="editor")
        invitation = (await state(member))["inbox"][0]["id"]
        await member.post("/api/workspaces/respond", json={"invitationId": invitation, "accept": True})
        ticket = await reserve(member, info(wid, b"data"))
        assert (await send(member, ticket, b"data")).is_success
        assert (await edit(owner, "member", username="writer", action="revoke")).is_success
        assert (await commit(member, ticket)).status_code == 404
        listing = (await owner.get("/api/files")).json()
        assert listing["files"] == [] and listing["reserved"] == 0


async def test_image_validation_and_private_avatar(app):
    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        payload = b"not a png"
        opts = {"name": "me.png", "mime": "image/png", "avatar": True}
        bad = await reserve(c, info(wid, payload, **opts))
        assert (await send(c, bad, payload)).is_success
        assert (await commit(c, bad)).status_code == 422
        assert (await c.get("/api/files")).json()["reserved"] == 0
        buf = BytesIO()
        Image.new("RGB", (600, 450), "blue").save(buf, "PNG")
        img = buf.getvalue()
        version = await upload(c, info(wid, img, **opts), img)
        assert (await c.get("/api/avatar")).json()["versionId"] == version["id"]
        thumb = await c.get("/api/files/content", params={"versionId": version["id"], "preview": "true"})
        assert thumb.headers["content-type"] == "image/png"
        assert Image.open(BytesIO(thumb.content)).size == (256, 256)
        assert (await c.post("/api/avatar", json={"versionId": None})).is_success
        assert (await c.get("/api/avatar")).json()["versionId"] is None


async def test_worker_restart_and_notifications(app, db):
    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        await upload(c, info(wid, b"test"), b"test")
        from product.worker import Worker
        from zeroone_delivery.jobs.queue import claim, renew

        stale = await claim(db, "previous")
        assert stale and await renew(db, stale)
        await db.jobs.update_one(
            {"_id": stale.request_id},
            {"$set": {"available_at": datetime.now(UTC) - timedelta(seconds=5)}},
        )
        assert not await renew(db, stale)
        worker = Worker(db, app.state.settings, app.state.storage)
        assert await worker.once()
        assert not await Worker(db, app.state.settings, app.state.storage).once()
        inbox = (await c.get("/api/notifications")).json()
        assert inbox["unread"] == len(inbox["items"]) == 1
        assert (
            await c.post("/api/notifications/read", json={"id": inbox["items"][0]["id"]})
        ).status_code == 204
        assert (await c.get("/api/notifications")).json()["unread"] == 0


async def test_conflicting_writers_project_delete_and_delayed_cleanup(app, db):
    from product.worker import Worker

    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        assert (await edit(c, "project", name="Assets")).is_success
        pid = (await state(c))["current"]["projects"][0]["id"]
        first = await upload(c, info(wid, b"one", projectId=pid), b"one")
        assert not (await c.get("/api/files")).json()["files"]
        assert (await choose(c, wid, pid)).is_success
        assert len((await c.get("/api/files")).json()["files"]) == 1
        options = {"fileId": first["fileId"], "baseVersion": 1}
        assert (await c.post("/api/uploads", json=info(wid, b"one", **options))).status_code == 404
        a, b = [await reserve(c, info(wid, data, projectId=pid, **options)) for data in [b"two", b"new"]]
        assert (await send(c, a, b"two")).is_success and (await send(c, b, b"new")).is_success
        responses = await asyncio.gather(commit(c, a), commit(c, b))
        assert sorted(r.status_code for r in responses) == [200, 409]
        assert (await c.post("/api/files/delete", json=options)).status_code == 409
        assert (await c.post("/api/files/delete", json={**options, "baseVersion": 2})).is_success
        assert (await c.get("/api/files/content?versionId=" + first["id"])).status_code == 404
        stalled = await reserve(c, info(wid, b"temp"))
        assert (await send(c, stalled, b"temp")).is_success
        await db.jobs.update_many({"kind": "cleanup"}, {"$set": {"available_at": datetime.now(UTC)}})
        worker = Worker(db, app.state.settings, app.state.storage)
        for _ in range(8):
            if not await worker.once():
                break
        assert {p.name for p in app.state.settings.object_folder.iterdir()} == {".kit-volume"}
        listing = (await c.get("/api/files")).json()
        assert listing["used"] == listing["reserved"] == 0
        assert not await db.notifications.count_documents({})


async def test_private_content_and_mismatched_stream(app):
    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        for data in [b"wrong", b"longer", b""]:
            ticket = await reserve(c, info(wid, b"hello"))
            assert (await send(c, ticket, data)).status_code in (413, 422)
            assert (await commit(c, ticket)).status_code == 409
        assert (await c.get("/api/files")).json()["reserved"] == 0
        assert (
            await c.post("/api/uploads", json=info(wid, b"bad", name="../private.txt"))
        ).status_code == 422
        data = b"A" * 65536
        ticket = await reserve(c, info(wid, data))
        c.headers["x-upload-id"] = ticket
        c.headers["content-type"] = "application/octet-stream"
        c.headers["origin"] = "https://invalid.example"
        assert (await c.put("/api/uploads/data", content=data)).status_code == 403
        from conftest import ORIGIN

        c.headers["origin"] = ORIGIN

        async def chunks():
            yield data[:2048]
            yield data[2048:]

        assert (await c.put("/api/uploads/data", content=chunks())).is_success
        del c.headers["content-type"]
        assert (await commit(c, ticket)).is_success


async def test_library_and_version_pages_are_bounded_by_scope(app, db):
    async with browser(app) as c, browser(app) as outsider:
        await register(c, credentials())
        await register(outsider, credentials("another"))
        wid = (await state(c))["current"]["id"]
        v = await upload(c, info(wid, b"a"), b"a")
        first = await db.files.find_one({})
        version = await db.file_versions.find_one({})
        # Same timestamps exercise the stable secondary order.
        await db.files.insert_many([{**first, "_id": f"{i:032x}"} for i in range(20)])
        await db.file_versions.insert_many(
            [{**version, "file_id": f"{i:032x}", "_id": uuid4().hex} for i in range(20)]
        )
        await db.files.update_one({"_id": v["fileId"]}, {"$set": {"number": 27}})
        await db.file_versions.insert_many(
            [{**version, "_id": uuid4().hex, "number": i} for i in range(2, 28)]
        )
        a = (await c.get("/api/files")).json()
        b = (await c.get("/api/files?before=" + a["older"])).json()
        assert len(a["files"]) == 20 and len(b["files"]) == 1 and b["older"] is None
        assert len(a["files"][0]["versions"]) == 5
        params = {"fileId": v["fileId"], "before": 27}
        page = (await c.get("/api/files/versions", params=params)).json()
        assert [x["number"] for x in page["versions"]] == list(range(26, 6, -1))
        assert (await outsider.get("/api/files/versions", params=params)).status_code == 404


async def test_preview_limits_and_metadata():
    from PIL.PngImagePlugin import PngInfo

    from zeroone_delivery.storage.images import InvalidImage, decode

    metadata = PngInfo()
    metadata.add_text("private", "private-image-tag")
    buf = BytesIO()
    Image.new("RGB", (1600, 1000), "green").save(buf, "PNG", pnginfo=metadata)
    normalized = await decode(buf.getvalue(), "image/png")
    assert (normalized.width, normalized.height) == (768, 480)
    assert b"private-image-tag" not in normalized.data
    with pytest.raises(InvalidImage):
        await decode(buf.getvalue(), "image/jpeg")
    buf = BytesIO()
    Image.new("RGB", (200, 1)).save(buf, "PNG")
    with pytest.raises(InvalidImage):
        await decode(buf.getvalue(), "image/png")


async def test_ticket_while_checking_and_late_cleanup(app, db):
    from product.worker import Worker
    from zeroone_delivery.storage.uploads import cleanup, staged

    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        meta = info(wid, b"late")
        tid = await reserve(c, meta)
        await db.uploads.update_one({"_id": tid}, {"$set": {"state": "checking"}})
        result = await c.post("/api/uploads", json=meta)
        assert result.is_success and result.json()["checking"] and not result.json()["direct"]
        assert (await commit(c, tid)).status_code == 409
        row = await db.uploads.find_one({"_id": tid})
        assert row["state"] == "checking"
        storage = app.state.storage
        await cleanup(db, storage, tid)
        await storage.put_version(staged(row), b"late")
        assert (await db.uploads.find_one({}))["state"] == "cancelled"
        past = datetime.now(UTC) - timedelta(days=2)
        await db.uploads.update_one({}, {"$set": {"expires_at": past}})
        await db.jobs.delete_many({})
        worker = Worker(db, app.state.settings, storage)
        await worker.once()
        assert {p.name for p in app.state.settings.object_folder.iterdir()} == {".kit-volume"}
        assert not await db.uploads.count_documents({})
        assert (await c.get("/api/files")).json()["reserved"] == 0


async def test_archived_project_owner_restore_and_discard(app, db):
    from product.worker import Worker

    async with browser(app) as c, browser(app) as other:
        await register(c, credentials())
        await register(other, credentials("colleague"))
        wid = await team(c)
        await choose(c, wid)
        await edit(c, "invite", username="colleague", role="editor")
        iid = (await state(other))["inbox"][0]["id"]
        await other.post("/api/workspaces/respond", json={"invitationId": iid, "accept": True})
        await choose(other, wid)
        assert (await edit(c, "project", name="History")).is_success
        pid = (await state(c))["current"]["projects"][0]["id"]
        v = await upload(c, info(wid, b"archive", projectId=pid), b"archive")
        assert (await edit(other, "archive", projectId=pid)).is_success
        data = (await state(c))["current"]
        assert data["archivedProjects"][0]["id"] == pid
        assert "delete" in data["permissions"]
        assert not (await state(other))["current"]["archivedProjects"]
        for action in ["restore", "purge"]:
            assert (await edit(other, action, projectId=pid)).status_code == 403
        assert (await edit(c, "restore", projectId=pid)).is_success
        assert (await c.get("/api/files/content?versionId=" + v["id"])).content == b"archive"
        assert (await edit(c, "purge", projectId=pid)).status_code == 404
        late = await reserve(c, info(wid, b"still writing", projectId=pid))
        assert (await edit(c, "archive", projectId=pid)).is_success
        assert (await edit(c, "purge", projectId=pid)).is_success
        assert (await edit(c, "restore", projectId=pid)).status_code == 404
        assert not (await state(c))["current"]["archivedProjects"]
        quota = (await c.get("/api/files")).json()
        assert quota["used"] == quota["reserved"] == 0
        assert (await db.uploads.find_one({"_id": late}))["state"] == "cancelled"
        assert not (await commit(c, late)).is_success
        assert (await c.get("/api/files")).json()["reserved"] == 0
        worker = Worker(db, app.state.settings, app.state.storage)
        while await worker.once():
            pass
        assert await db.jobs.count_documents({"kind": "delete", "state": "done"}) == 1


async def test_final_sweep_preserves_confirmed_versions_and_pending_jobs(app, db):
    from product.worker import Worker

    async with browser(app) as c:
        await register(c, credentials())
        wid = (await state(c))["current"]["id"]
        v = await upload(c, info(wid, b"published"), b"published")
        await db.uploads.update_one({}, {"$set": {"expires_at": datetime.now(UTC) - timedelta(days=2)}})
        await db.jobs.update_one({"kind": "cleanup"}, {"$set": {"state": "done"}})
        worker = Worker(db, app.state.settings, app.state.storage)
        while await worker.once():
            pass
        assert not await db.uploads.count_documents({})
        assert (await c.get("/api/files/content?versionId=" + v["id"])).content == b"published"
        assert (await c.get("/api/files")).json()["used"] == 9
