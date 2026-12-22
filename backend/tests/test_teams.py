import asyncio
from uuid import uuid4

import pytest
from conftest import browser, credentials, register

pytestmark = pytest.mark.asyncio


async def state(client):
    response = await client.get("/api/workspaces")
    assert response.status_code == 200
    return response.json()


async def team(c):
    current = await state(c)
    assert len(current["spaces"]) == 1 and current["spaces"][0]["personal"]
    body = {"name": "Studio", "requestId": str(uuid4())}
    result = await c.post("/api/workspaces", json=body)
    assert result.status_code == 200
    assert (await c.post("/api/workspaces", json=body)).json() == result.json()
    return result.json()["id"]


async def choose(c, space, project=None):
    return await c.post(
        "/api/workspaces/select",
        json={"revision": (await state(c))["revision"], "workspaceId": space, "projectId": project},
    )


async def edit(c, endpoint, **values):
    current = (await state(c))["current"]
    return await c.post(
        "/api/workspaces/" + endpoint,
        json={"workspaceId": current["id"], "version": current["version"], **values},
    )


async def test_team_ownership_and_isolation(app):
    async with browser(app) as a, browser(app) as b, browser(app) as outsider:
        for c, name in [(a, "anna"), (b, "ben"), (outsider, "outsider")]:
            await register(c, credentials(name))
        space = await team(a)
        assert (await choose(a, space)).is_success
        assert (await choose(b, space)).status_code == 404
        assert (await edit(a, "invite", username="Ben", role="viewer")).is_success
        invite = (await state(b))["inbox"][0]["id"]
        accept = {"invitationId": invite, "accept": True}
        assert (await outsider.post("/api/workspaces/respond", json=accept)).status_code == 404
        results = await asyncio.gather(
            *(b.post("/api/workspaces/respond", json=accept) for _ in range(2))
        )
        assert sum(r.is_success for r in results) == 1
        assert (await choose(b, space)).is_success
        assert (await edit(b, "project", name="Blocked")).status_code == 403
        assert (await edit(a, "member", username="ben", action="role", role="editor")).is_success
        assert (await edit(b, "project", name="Private")).is_success
        project = (await state(b))["current"]["projects"][0]["id"]
        assert (await choose(b, space, project)).is_success
        assert (
            await choose(outsider, (await state(outsider))["current"]["id"], project)
        ).status_code == 404
        assert "Private" not in str(await state(outsider))
        assert (await edit(b, "transfer", username="anna")).status_code == 403
        assert (await edit(a, "transfer", username="ben")).is_success
        assert (await state(b))["current"]["role"] == "owner"
        assert (await state(a))["current"]["role"] == "admin"
        assert (await edit(a, "member", username="ben", action="revoke")).status_code == 403
        assert (await edit(b, "member", username="anna", action="suspend")).is_success
        assert (await state(a))["current"]["personal"]
        assert (await choose(a, space)).status_code == 404
        assert (await edit(b, "member", username="anna", action="resume")).is_success
        assert (await choose(a, space)).is_success
        assert (await edit(b, "member", username="anna", action="revoke")).is_success
        assert "Studio" not in str(await state(a))
        assert "ownership.transferred" in str((await state(b))["current"]["audit"])


async def test_v1_upgrade_is_restartable(db):
    from migrations.runner import STAMP, migrate, ready
    from migrations.v001_identity import INDEXES

    for collection, field, options in INDEXES:
        await db[collection].create_index(field, **options)
    await db.schema_migrations.insert_one({**STAMP, "version": 1, "next": len(INDEXES), "lease": None})
    await db.users.insert_one(
        {"_id": "legacy", "username": "legacy", "username_key": "legacy", "version": 8}
    )
    assert not await ready(db)
    assert await migrate(db)
    assert not await migrate(db)
    assert await ready(db)
    assert await db.workspaces.count_documents({"owner_id": "legacy", "personal": True}) == 1
    assert await db.members.count_documents({"user_id": "legacy", "role": "owner"}) == 1
    assert (await db.users.find_one({}))["version"] == 8


async def test_personal_is_private_and_team_edits_are_scoped(app, db):
    from datetime import UTC, datetime, timedelta

    async with browser(app) as a, browser(app) as b:
        await register(a, credentials("owner_a"))
        await register(b, credentials("guest_b"))
        assert (await edit(a, "invite", username="guest_b", role="editor")).status_code == 403
        assert (await edit(a, "project", name="Private")).is_success
        personal = (await state(a))["current"]
        wid = await team(a)
        assert (await choose(a, wid)).is_success
        assert (
            await edit(a, "project", projectId=personal["projects"][0]["id"], name="Wrong")
        ).status_code == 404
        assert (await edit(a, "invite", username="guest_b", role="owner")).status_code == 422
        for revoke in (True, False):
            assert (await edit(a, "invite", username="guest_b", role="admin")).is_success
            iid = (await state(b))["inbox"][0]["id"]
            if revoke:
                assert (await edit(a, "cancel", invitationId=iid)).is_success
            else:
                await db.invitations.update_one(
                    {"_id": iid}, {"$set": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)}}
                )
            assert (
                await b.post("/api/workspaces/respond", json={"invitationId": iid, "accept": True})
            ).status_code == 404
        rev = (await state(a))["revision"]
        results = await asyncio.gather(
            *(
                a.post("/api/workspaces/select", json={"workspaceId": key, "revision": rev})
                for key in [wid, personal["id"]]
            )
        )
        assert sorted(r.status_code for r in results) == [204, 409]


async def test_owner_race_and_admin_boundaries(app, db):
    async with browser(app) as owner, browser(app) as one, browser(app) as two:
        await register(owner, credentials("founder"))
        wid = await team(owner)
        assert (await choose(owner, wid)).is_success
        for c, name, role in ((one, "first", "admin"), (two, "second", "viewer")):
            await register(c, credentials(name))
            assert (await edit(owner, "invite", username=name, role=role)).is_success
            inv = (await state(c))["inbox"][0]
            assert (
                await c.post("/api/workspaces/respond", json={"invitationId": inv["id"], "accept": True})
            ).is_success
            assert (await choose(c, wid)).is_success
        assert (
            await edit(one, "member", username="second", action="role", role="admin")
        ).status_code == 403
        assert (await edit(one, "delete")).status_code == 403
        assert (await edit(one, "rename", name="Renamed")).is_success
        assert not (await state(two))["current"]["audit"]
        version = (await state(owner))["current"]["version"]
        results = await asyncio.gather(
            *(
                owner.post(
                    "/api/workspaces/transfer",
                    json={"workspaceId": wid, "version": version, "username": name},
                )
                for name in ["first", "second"]
            )
        )
        assert sum(r.is_success for r in results) == 1
        members = await db.members.find(
            {"workspace_id": wid, "role": "owner", "status": "active"}
        ).to_list()
        assert len(members) == 1
        assert members[0]["user_id"] == (await db.workspaces.find_one({"_id": wid}))["owner_id"]
        assert (
            await db.events.count_documents({"workspace_id": wid, "action": "ownership.transferred"})
            == 1
        )
        winner = one if results[0].is_success else two
        assert (await edit(winner, "delete")).is_success
        assert all(x["id"] != wid for x in (await state(owner))["spaces"])
        assert (await choose(one, wid)).status_code == 404


async def test_admin_cannot_cancel_owner_invitation_for_another_admin(app):
    async with browser(app) as owner, browser(app) as admin, browser(app) as other:
        for client, name in [(owner, "anna"), (admin, "ben"), (other, "cora")]:
            await register(client, credentials(name))
        wid = await team(owner)
        assert (await choose(owner, wid)).is_success
        assert (await edit(owner, "invite", username="ben", role="admin")).is_success
        invitation = (await state(admin))["inbox"][0]["id"]
        assert (
            await admin.post(
                "/api/workspaces/respond", json={"invitationId": invitation, "accept": True}
            )
        ).is_success
        assert (await choose(admin, wid)).is_success
        assert (await edit(owner, "invite", username="cora", role="admin")).is_success
        iid = (await state(other))["inbox"][0]["id"]
        assert (await edit(admin, "cancel", invitationId=iid)).status_code == 403
        assert (await edit(owner, "cancel", invitationId=iid)).is_success


async def test_unknown_permissions_closed():
    from zeroone_delivery.workspaces.access import role_can

    assert not role_can("owner", "other")
    assert not role_can("unknown", "read")
    assert not role_can("viewer", "write")
    assert not role_can("editor", "manage")
    assert not role_can("admin", "transfer")
    assert role_can("owner", "transfer")


async def test_archive_is_owner_only_and_restores_without_invites(app, db):
    async with browser(app) as a, browser(app) as b:
        await register(a, credentials("anna"))
        await register(b, credentials("ben"))
        root = (await state(a))["current"]["id"]
        wid = await team(a)
        await choose(a, wid)
        await edit(a, "invite", username="ben", role="admin")
        invite = (await state(b))["inbox"][0]["id"]
        await b.post("/api/workspaces/respond", json={"invitationId": invite, "accept": True})
        assert (await choose(b, wid)).is_success
        await edit(a, "project", name="Keep")
        assert (await edit(a, "delete")).is_success
        (item,) = (await state(a))["archivedSpaces"]
        assert item["name"] == "Studio" and not (await state(b))["archivedSpaces"]
        body = {"workspaceId": wid, "version": item["version"]}
        restore = "/api/workspaces/archive/restore"
        assert (await b.post(restore, json=body)).status_code == 404
        assert (await a.post(restore, json={**body, "workspaceId": root})).status_code == 404
        assert (await a.post(restore, json={**body, "version": 1})).status_code == 409
        assert (await a.post(restore, json=body)).is_success
        assert (await a.post(restore, json=body)).status_code == 404
        assert (await choose(b, wid)).is_success
        assert (await state(b))["current"]["projects"][0]["name"] == "Keep"
        assert (await db.events.find_one({"action": "workspace.restored"}))["workspace_id"] == wid


async def test_purge_requires_confirmation_and_removes_only_archived_team(app, db):
    from test_files import info, reserve, upload

    from product.worker import Worker
    from zeroone_delivery.core.features import features

    async with browser(app) as a, browser(app) as b:
        await register(a, credentials("anna"))
        await register(b, credentials("ben"))
        root = (await state(a))["current"]["id"]
        await upload(a, info(root, b"keep"), b"keep")
        create = {"name": "Studio", "requestId": str(uuid4())}
        wid = (await a.post("/api/workspaces", json=create)).json()["id"]
        await choose(a, wid)
        await upload(a, info(wid, b"root"), b"root")
        await edit(a, "project", name="Old")
        pid = (await state(a))["current"]["projects"][0]["id"]
        await upload(a, info(wid, b"old", projectId=pid), b"old")
        await edit(a, "archive", projectId=pid)
        ticket = await reserve(a, info(wid, b"pending"))
        scope = {"workspace_id": wid}
        await db.api_keys.insert_one({**scope, "digest": "fixture"})
        await db.connections.insert_one({**scope, "secret": "fixture"})
        assert (await edit(a, "delete")).is_success
        (item,) = (await state(a))["archivedSpaces"]
        body = {"workspaceId": wid, "version": item["version"], "confirmName": "Studio"}
        purge = "/api/workspaces/archive/purge"
        assert (await b.post(purge, json=body)).status_code == 404
        assert (await a.post(purge, json={**body, "confirmName": "Other"})).status_code == 409
        assert (await a.post(purge, json={**body, "version": 1})).status_code == 409
        before = app.state.accounts.modules
        app.state.accounts.modules = features({"profile": "team", "modules": {"storage": False}})
        assert (await a.post(purge, json=body)).status_code == 409
        app.state.accounts.modules = before
        assert (await state(a))["archivedSpaces"] == [item]
        results = await asyncio.gather(*(a.post(purge, json=body) for _ in range(2)))
        assert sorted(r.status_code for r in results) == [204, 404]
        assert not (await state(a))["archivedSpaces"]
        assert (await a.post("/api/workspaces", json=create)).status_code == 409
        assert (await db.uploads.find_one({"_id": ticket}))["state"] == "cancelled"
        assert await db.jobs.count_documents({"kind": "delete"}) == 2
        for table in ("members", "projects", "api_keys", "connections", "invitations"):
            assert not await db[table].find_one(scope)
        worker = Worker(db, app.state.settings, app.state.storage)
        while await worker.once():
            pass
        assert await db.jobs.count_documents({"kind": "delete", "state": "done"}) == 2
        assert (await db.workspaces.find_one({"_id": root}))["used"] == 4
        assert await db.events.count_documents({**scope, "action": "workspace.purged"}) == 1
