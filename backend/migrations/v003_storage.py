"""v3 private files, background jobs and notification delivery."""

INDEXES = [
    ("uploads", ("user_id", "request_id"), {"unique": True}),
    ("files", ("workspace_id", "project_id", "deleted_at", "updated_at", "_id"), {}),
    ("file_versions", ("file_id", "number"), {"unique": True}),
    ("jobs", ("state", "available_at"), {}),
    ("jobs", "purge_at", {"expireAfterSeconds": 0}),
    ("workers", "expires_at", {"expireAfterSeconds": 0}),
    ("notifications", ("user_id", "created_at", "_id"), {}),
    ("notifications", ("user_id", "read_at"), {}),
]
