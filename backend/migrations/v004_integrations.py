"""v4. No user backfill or network calls."""

INDEXES = [
    ("external_ids", ("provider", "subject"), {"unique": True}),
    ("external_ids", ("user_id", "provider"), {"unique": True}),
    ("external_ids", "telegram_id", {"unique": True, "sparse": True}),
    ("auth_flows", "expires_at", {"expireAfterSeconds": 0}),
    ("telegram_updates", "expires_at", {"expireAfterSeconds": 0}),
    ("api_keys", "digest", {"unique": True}),
    ("api_keys", ("workspace_id", "project_id", "created_at"), {}),
    ("connections", "workspace_id", {"unique": True}),
]
