from datetime import UTC, datetime, timedelta

import pytest
from conftest import browser, credentials, register
from test_files import info, upload
from test_teams import choose, edit, state, team

from product.worker import Worker
from zeroone_delivery.jobs.queue import LostLease, claim, finish
from zeroone_delivery.notifications import delivery

pytestmark = pytest.mark.asyncio


async def test_channel_selection_retry_mail_and_reconcile(app, db, tmp_path, monkeypatch):
    async with browser(app) as c:
        await register(c, {**credentials(), "locale": "uk"})
        worker = Worker(db, app.state.settings, app.state.storage)
        assert (await c.get("/health/worker")).status_code == 503
        await worker.pulse()
        assert (await c.get("/health/worker")).status_code == 200
        wid = (await state(c))["current"]["id"]
        channels = {"emailEnabled": True, "inApp": False}
        assert (await c.post("/api/notifications/channels", json=channels)).status_code == 409
        await db.users.update_one({}, {"$set": {"email": "verified@example.org"}})
        assert (await c.post("/api/notifications/channels", json=channels)).is_success
        v = await upload(c, info(wid, b"hello"), b"hello")
        assert await worker.once()
        assert not (await c.get("/api/notifications")).json()["items"]
        original = delivery.send

        async def lose_response(*args):
            await original(*args)
            raise TimeoutError()

        with monkeypatch.context() as m:
            m.setattr(delivery, "send", lose_response)
            assert await worker.once()
        job = await db.jobs.find_one({"kind": "email"})
        assert job["state"] == "queued" and job["last_error"] == "TimeoutError"
        file = tmp_path / "mail" / (v["id"] + ".eml")
        original_time = file.stat().st_mtime_ns
        assert "Збережено" in file.read_text() and "report.txt" not in file.read_text()
        assert not await worker.once()
        await db.jobs.update_one({"_id": job["_id"]}, {"$set": {"available_at": datetime.now(UTC)}})
        assert await Worker(db, app.state.settings, app.state.storage).once()
        assert file.stat().st_mtime_ns == original_time
        assert await db.jobs.count_documents({"state": "done", "kind": "email"}) == 1
        await upload(c, info(wid, b"other"), b"other")
        assert await worker.once()
        await db.users.update_one({}, {"$set": {"email": "another@example.org"}})
        assert await worker.once()
        assert len(list(file.parent.glob("*.eml"))) == 1


async def test_inbox_isolation_cursor_and_worker_fencing(app, db):
    async with browser(app) as a, browser(app) as b:
        await register(a, credentials())
        await register(b, credentials("second"))
        wid = (await state(a))["current"]["id"]
        v = await upload(a, info(wid, b"a"), b"a")
        old = await claim(db, "old")
        past = datetime.now(UTC) - timedelta(seconds=2)
        await db.jobs.update_one(old.guard(), {"$set": {"available_at": past}})
        new = await claim(db, "new")
        assert new and old.token != new.token
        with pytest.raises(LostLease):
            await finish(db, old)
        await Worker(db, app.state.settings, app.state.storage).execute(new)
        assert (await a.get("/api/notifications/unread")).json()["unread"] == 1
        assert (await b.post("/api/notifications/read", json={"id": v["id"]})).is_success
        assert (await b.get("/api/notifications?before=" + v["id"])).status_code == 404
        row = await db.notifications.find_one({})
        await db.notifications.insert_many([{**row, "_id": f"{i:032x}"} for i in range(30)])
        page = (await a.get("/api/notifications")).json()
        assert page["unread"] == 31 and len(page["items"]) == 30
        tail = (await a.get("/api/notifications?before=" + page["older"])).json()
        assert not tail["older"] and len(tail["items"]) == 1 and tail["items"][0] not in page["items"]
        assert (await a.post("/api/notifications/read", json={"id": None})).is_success
        assert (await a.get("/api/notifications/unread")).json()["unread"] == 0


async def test_pending_notification_rechecks_membership(app, db):
    async with browser(app) as a, browser(app) as b:
        await register(a, credentials())
        await register(b, credentials("second"))
        wid = await team(a)
        await choose(a, wid)
        await edit(a, "invite", username="second", role="editor")
        token = (await state(b))["inbox"][0]["id"]
        await b.post("/api/workspaces/respond", json={"invitationId": token, "accept": True})
        v = await upload(b, info(wid, b"a"), b"a")
        assert (await edit(a, "member", username="second", action="revoke")).is_success
        assert (await b.get("/api/files/content?versionId=" + v["id"])).status_code == 404
        assert await Worker(db, app.state.settings, app.state.storage).once()
        assert await db.jobs.count_documents({"kind": "notify", "state": "done"}) == 1
        assert await db.notifications.count_documents({}) == 0


@pytest.mark.parametrize("lost", [True, False])
async def test_smtp_attempt_not_repeated_after_restart(app, db, monkeypatch, lost):
    from unittest.mock import MagicMock

    from zeroone_delivery.core import smtp
    from zeroone_delivery.core.config import SmtpOptions

    cfg = SmtpOptions(
        smtp_user="fixture",
        smtp_password="fixture",
        smtp_host="mail.invalid",
        smtp_from="app@example.org",
    )
    app.state.settings = app.state.settings.model_copy(update={"smtp": cfg})
    transport = MagicMock()
    if lost:
        transport.send_message.side_effect = TimeoutError()
    connect = MagicMock(return_value=transport)
    monkeypatch.setattr(smtp.smtplib, "SMTP_SSL", connect)
    async with browser(app) as c:
        await register(c, credentials())
        await db.users.update_one(
            {},
            {"$set": {"email": "verified@example.org", "email_driver": "local", "email_enabled": True}},
        )
        inbox = (await c.get("/api/notifications")).json()
        assert not inbox["emailEnabled"] and not inbox["localMail"]
        assert (
            await c.post("/api/notifications/channels", json={"inApp": True, "emailEnabled": True})
        ).is_success
        wid = (await state(c))["current"]["id"]
        v = await upload(c, info(wid, b"abc"), b"abc")
        worker = Worker(db, app.state.settings, app.state.storage)
        assert await worker.once() and await worker.once()
        row = await db.jobs.find_one({"kind": "email"})
        assert row["state"] == ("uncertain" if lost else "done")
        assert not await Worker(db, app.state.settings, app.state.storage).once()
        assert connect.call_args.kwargs["context"].check_hostname
        transport.send_message.assert_called_once()
        msg = transport.send_message.call_args.args[0]
        assert msg["Message-ID"] == "<" + v["id"] + "@example.org>"
        assert msg["To"] == "verified@example.org"
        assert transport.close.called


async def test_channel_revision_and_partial_changes(app, db):
    async with browser(app) as c:
        await register(c, credentials())
        await db.users.update_one({}, {"$set": {"email": "checked@example.org"}})
        endpoint = "/api/notifications"
        base = (await c.get(endpoint)).json()["revision"]
        url = endpoint + "/channels"
        assert (await c.post(url, json={"revision": base, "emailEnabled": True})).is_success
        assert (await c.post(url, json={"revision": base, "inApp": False})).status_code == 409
        fresh = (await c.get(endpoint)).json()
        assert fresh["emailEnabled"] and fresh["inApp"] and fresh["revision"] > base
        assert (await c.post(url, json={"revision": fresh["revision"], "inApp": False})).is_success
        final = (await c.get(endpoint)).json()
        assert final["emailEnabled"] and not final["inApp"]
        assert (await c.post(url, json={"revision": final["revision"]})).status_code == 422
        assert (await c.post(url, json={"inApp": True, "emailEnabled": False})).status_code == 409


async def test_operator_review_guards_and_audit(app, db):
    from product.jobs import inspect_jobs, resolve_job
    from zeroone_delivery.jobs.queue import begin_external, enqueue

    await enqueue(db, None, "email", "a" * 32)
    lease = await claim(db, "old")
    await begin_external(db, lease, None)
    kinds = Worker(db, app.state.settings, None).kinds

    async def inspect():
        rows = await inspect_jobs(db, kinds)
        return rows[0]["token"]

    async def act(action, token, **kwargs):
        return await resolve_job(db, kinds, lease.request_id, token, action, "op-1", **kwargs)

    with pytest.raises(ValueError):
        await act("cancel", await inspect())
    await db.jobs.update_one({}, {"$set": {"available_at": datetime.now(UTC) - timedelta(minutes=10)}})
    token = await inspect()
    with pytest.raises(ValueError):
        await act("retry", token)
    await act("retry", token, not_delivered=True)
    assert not await inspect_jobs(db, kinds)
    with pytest.raises(LostLease):
        await finish(db, lease, submitted=True)
    await db.jobs.update_one({}, {"$set": {"state": "failed"}})
    with pytest.raises(ValueError):
        await act("cancel", token)
    await act("retry", await inspect())
    await db.jobs.update_one({}, {"$set": {"state": "failed"}})
    await act("cancel", await inspect())
    await db.jobs.update_one({}, {"$set": {"state": "uncertain"}})
    await act("confirm", await inspect())
    assert await db.jobs.count_documents({"state": "done"}) == 1
    assert await db.events.count_documents({"actor": "op-1"}) == 4


async def test_product_queue_and_notifications_without_storage(app, db):
    from product.jobs import enqueue_product
    from zeroone_delivery.core.features import features

    async with browser(app) as c:
        await register(c, credentials())
        uid = (await db.users.find_one({}))["_id"]
        cfg = app.state.settings.model_copy(
            update={
                "modules": features(
                    {"profile": "minimal", "modules": {"worker": True, "notifications": True}}
                )
            }
        )

        async def handle(db, tx, target):
            await delivery.announce(
                db, tx, target, uid, delivery.Event(template="account.v1", number=1), cfg
            )

        worker = Worker(db, cfg, None, handlers={"welcome": handle})
        await enqueue_product(db, None, "welcome", "a" * 32)
        assert await worker.once()
        assert (await c.get("/api/notifications")).json()["unread"] == 1
        assert not await worker.once()
        from zeroone_delivery.jobs.queue import enqueue

        await enqueue(db, None, "notify", "b" * 32)
        assert not await worker.once()
        assert await db.jobs.count_documents({"state": "queued"}) == 1


async def test_product_exception_rolls_back_and_other_jobs_continue(app, db):
    from product.jobs import enqueue_product

    async def handle(db, tx, target):
        await db.events.insert_one({"_id": target}, session=tx)
        if target.startswith("a"):
            raise KeyError("missing field")

    worker = Worker(db, app.state.settings, app.state.storage, handlers={"sync": handle})
    bad = "a" * 32
    await enqueue_product(db, None, "sync", bad)
    assert await worker.once()
    job = await db.jobs.find_one({"target": bad})
    assert (job["state"], job["attempts"], job["last_error"]) == ("queued", 1, "KeyError")
    assert not await db.events.find_one({"_id": bad})
    await enqueue_product(db, None, "sync", "b" * 32)
    assert await worker.once()
    assert await db.events.find_one({"_id": "b" * 32})
    for _ in range(5):
        await db.jobs.update_one(
            {"target": bad}, {"$set": {"available_at": datetime(2000, 1, 1, tzinfo=UTC)}}
        )
        assert await worker.once()
    assert (await db.jobs.find_one({"target": bad}))["state"] == "failed"


async def test_crashes_exhaust_leases_without_replaying_external_jobs(app, db):
    from product.jobs import inspect_jobs
    from zeroone_delivery.jobs.queue import begin_external, enqueue

    overdue = datetime.now(UTC) - timedelta(minutes=5)
    await enqueue(db, None, "email", "external")
    await begin_external(db, await claim(db, "sender"), None)
    await db.jobs.update_one({}, {"$set": {"attempts": 6, "available_at": overdue}})
    await enqueue(db, None, "delete", "file")
    for _ in range(6):
        stale = await claim(db, "interrupted")
        assert stale.kind == "delete"
        await db.jobs.update_one(stale.guard(), {"$set": {"available_at": overdue}})
    assert await claim(db, "replacement") is None
    assert {r["state"]: r["attempts"] for r in await inspect_jobs(db, ["delete", "email"])} == {
        "failed": 6,
        "uncertain": 6,
    }
    with pytest.raises(LostLease):
        await finish(db, stale)
    await enqueue(db, None, "delete", "other")
    assert (await claim(db, "replacement")).request_id == "delete:other"
