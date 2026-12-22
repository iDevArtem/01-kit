from datetime import UTC, datetime, timedelta

import pytest

from migrations import v001_identity
from migrations.runner import STAMP, migrate, ready


@pytest.mark.asyncio
async def test_unique_username_and_session_expiry(db):
    await migrate(db)
    assert (await db.sessions.index_information())["expires_at_1"]["expireAfterSeconds"] == 0
    assert (await db.users.index_information())["username_key_1"]["unique"] is True


@pytest.mark.asyncio
async def test_lease_prevents_concurrent_run_then_resumes_at_checkpoint(db):
    collection, field, options = v001_identity.INDEXES[0]
    await db[collection].create_index(field, **options)
    now = datetime.now(UTC)
    await db.schema_migrations.insert_one(
        {
            **STAMP,
            "version": 0,
            "next": 1,
            "lease": {"owner": "other", "until": now + timedelta(minutes=1)},
        }
    )
    with pytest.raises(RuntimeError, match="locked"):
        await migrate(db)
    assert not await ready(db)
    await db.schema_migrations.update_one({}, {"$set": {"lease.until": now - timedelta(seconds=1)}})
    assert await migrate(db)
    assert await ready(db)
    state = await db.schema_migrations.find_one({})
    assert state["next"] == len(v001_identity.INDEXES)
    assert state["lease"] is None
