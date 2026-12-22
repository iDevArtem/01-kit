import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from conftest import browser, credentials, register
from test_files import info, upload
from test_teams import choose, edit, state, team

pytestmark = pytest.mark.asyncio


async def test_scope_rotation_and_revoke(app, db):
    async with browser(app) as c, browser(app) as other:
        account = credentials()
        await register(c, account)
        pwd = {"password": account["password"]}
        wid = (await state(c))["current"]["id"]
        meta = {
            **pwd,
            "name": "Readonly",
            "workspaceId": wid,
            "days": 1,
            "scopes": ["context:read"],
            "requestId": uuid4().hex,
        }
        result = await c.post("/api/keys", json=meta)
        assert result.is_success, result.text
        assert (await c.post("/api/keys", json=meta)).status_code == 409
        access = result.json()
        key = access["key"]
        assert access["secret"] not in str(await db.api_keys.find_one({}))
        listing = await c.get("/api/keys")
        assert access["secret"] not in listing.text and "digest" not in listing.text
        assert (await c.get("/api/v1/context")).status_code == 401
        other.headers["authorization"] = "Bearer " + access["secret"]
        assert (await other.get("/api/v1/context")).json()["workspaceId"] == wid
        assert (await other.get("/api/v1/files")).status_code == 403
        assert (await other.get("/api/keys")).status_code == 401
        ref = {"id": key["id"], "generation": 1}
        rs = await asyncio.gather(*(c.post("/api/keys/rotate", json={**ref, **pwd}) for _ in range(2)))
        assert sorted(r.status_code for r in rs) == [200, 409]
        assert (await other.get("/api/v1/context")).status_code == 401
        other.headers["authorization"] = "Bearer " + next(r.json()["secret"] for r in rs if r.is_success)
        assert (await other.get("/api/v1/context")).is_success
        assert (await c.post("/api/keys/revoke", json={**ref, "generation": 2})).is_success
        assert (await other.get("/api/v1/context")).status_code == 401
        events = await db.events.find({"action": {"$regex": "^key"}}).to_list()
        assert len(events) == 3 and access["secret"] not in str(events)


async def test_project_key_dies_with_actor_and_checks_expiry(app, db):
    async with browser(app) as a, browser(app) as b:
        await register(a, credentials())
        account = credentials("another")
        await register(b, account)
        wid = await team(a)
        await choose(a, wid)
        await edit(a, "project", name="Private")
        pid = (await state(a))["current"]["projects"][0]["id"]
        await edit(a, "invite", username="another", role="admin")
        token = (await state(b))["inbox"][0]["id"]
        await b.post("/api/workspaces/respond", json={"invitationId": token, "accept": True})
        await upload(a, info(wid, b"root"), b"root")
        v = await upload(a, info(wid, b"scoped", projectId=pid), b"scoped")
        body = {
            "password": account["password"],
            "workspaceId": wid,
            "projectId": pid,
            "name": "Assets",
            "days": 1,
            "scopes": ["files:read"],
            "requestId": uuid4().hex,
        }
        issued = await b.post("/api/keys", json=body)
        assert issued.is_success, issued.text
        access = {"Authorization": "Bearer " + issued.json()["secret"]}
        assert (await a.get("/api/v1/files", headers=access)).json() == [
            {"fileId": v["fileId"], "version": 1, "bytes": 6}
        ]
        assert (await edit(a, "member", username="another", action="suspend")).is_success
        assert (await a.get("/api/v1/files", headers=access)).status_code == 404
        assert (await edit(a, "member", username="another", action="resume")).is_success
        assert (await a.get("/api/v1/files", headers=access)).is_success
        assert (await edit(a, "member", username="another", action="revoke")).is_success
        assert (await a.get("/api/v1/files", headers=access)).status_code == 404
        assert (await b.post("/api/keys", json={**body, "requestId": uuid4().hex})).status_code == 404
        assert (await edit(a, "invite", username="another", role="admin")).is_success
        token = (await state(b))["inbox"][0]["id"]
        assert (
            await b.post("/api/workspaces/respond", json={"invitationId": token, "accept": True})
        ).is_success
        assert (await a.get("/api/v1/files", headers=access)).status_code == 404
        assert (await choose(a, wid, pid)).is_success
        key = (await a.get("/api/keys")).json()["keys"][0]
        assert key["revoked"] and key["generation"] == 2
        # Simulate a pre-fix key issued in the previous membership.
        await db.api_keys.update_one(
            {"_id": key["id"]}, {"$set": {"revoked_at": None}, "$unset": {"membership_revoked": ""}}
        )
        assert (await a.get("/api/v1/files", headers=access)).status_code == 404
        fresh = await b.post("/api/keys", json={**body, "requestId": uuid4().hex})
        assert fresh.is_success
        access = {"Authorization": "Bearer " + fresh.json()["secret"]}
        assert (await a.get("/api/v1/files", headers=access)).is_success
        await db.api_keys.update_one(
            {"_id": fresh.json()["key"]["id"]},
            {"$set": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)}},
        )
        assert (await a.get("/api/v1/files", headers=access)).status_code == 401


async def test_member_removal_preserves_other_scopes_and_rotated_keys(app):
    async with browser(app) as owner, browser(app) as admin:
        a, b = credentials("anna"), credentials("ben")
        await register(owner, a)
        await register(admin, b)
        wid = await team(owner)
        await choose(owner, wid)
        assert (await edit(owner, "invite", username="ben", role="admin")).is_success
        iid = (await state(admin))["inbox"][0]["id"]
        assert (
            await admin.post("/api/workspaces/respond", json={"invitationId": iid, "accept": True})
        ).is_success

        async def issue(space):
            response = await admin.post(
                "/api/keys",
                json={
                    "name": "Read",
                    "days": 1,
                    "workspaceId": space,
                    "requestId": uuid4().hex,
                    "scopes": ["context:read"],
                    "password": b["password"],
                },
            )
            assert response.is_success
            return response.json()

        personal = await issue((await state(admin))["current"]["id"])
        shared = await issue(wid)
        rotated = await owner.post(
            "/api/keys/rotate",
            json={
                "id": shared["key"]["id"],
                "generation": 1,
                "password": a["password"],
            },
        )
        assert rotated.is_success
        assert (await edit(owner, "member", username="ben", action="revoke")).is_success
        for key in (personal, rotated.json()):
            headers = {"Authorization": "Bearer " + key["secret"]}
            assert (await owner.get("/api/v1/context", headers=headers)).is_success
