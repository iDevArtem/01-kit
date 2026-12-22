"""Immutable v2 workspace backfill and indexes, resumable after any account."""

from datetime import UTC, datetime

INDEXES = [
    ("users", "email", {"sparse": True, "unique": True}),
    ("members", ("user_id", "status"), {}),
    ("members", ("workspace_id", "user_id"), {"unique": True}),
    ("workspaces", "personal_for", {"sparse": True, "unique": True}),
    ("projects", "workspace_id", {}),
    ("invitations", ("workspace_id", "recipient"), {"unique": True}),
    ("invitations", "recipient", {}),
    ("invitations", "expires_at", {"expireAfterSeconds": 0}),
    ("signup_codes", "expires_at", {"expireAfterSeconds": 0}),
    ("challenges", "expires_at", {"expireAfterSeconds": 0}),
    ("events", ("workspace_id", "at"), {}),
    ("events", ("actor_id", "at"), {}),
]


async def backfill(db, checkpoint, last):
    while True:
        query = {"_id": {"$gt": last}} if last else {}
        users = await db.users.find(query, {"_id": 1}).sort("_id", 1).limit(100).to_list()
        if not users:
            return
        for row in users:
            uid = row["_id"]
            wid = "personal-" + uid
            await db.workspaces.update_one(
                {"_id": wid, "personal_for": uid, "owner_id": uid, "personal": True},
                {"$setOnInsert": {"name": "", "version": 1, "created_at": datetime.now(UTC)}},
                upsert=True,
            )
            await db.members.update_one(
                {"workspace_id": wid, "user_id": uid, "role": "owner", "status": "active"},
                {"$setOnInsert": {"created_at": datetime.now(UTC)}},
                upsert=True,
            )
        last = users[-1]["_id"]
        await checkpoint({"last_user": last})


async def verify(db):
    for name in ("workspaces", "members"):
        if name == "workspaces":
            query = {
                "personal": True,
                "$expr": {
                    "$and": [
                        {"$eq": ["$owner_id", "$personal_for"]},
                        {"$eq": ["$_id", {"$concat": ["personal-", "$owner_id"]}]},
                    ]
                },
            }
        else:
            query = {
                "role": "owner",
                "status": "active",
                "$expr": {"$eq": ["$workspace_id", {"$concat": ["personal-", "$user_id"]}]},
            }
        if await db[name].count_documents(query) != await db.users.count_documents({}):
            raise RuntimeError("Incomplete personal workspace migration")
