"""Initial schema. This file is immutable once the migration is applied."""

INDEXES = [
    ("users", "username_key", {"unique": True}),
    ("sessions", "token_digest", {"unique": True}),
    ("sessions", "user_id", {}),
    ("sessions", "expires_at", {"expireAfterSeconds": 0}),
    ("rate_limits", "bucket_key", {"unique": True}),
    ("rate_limits", "expires_at", {"expireAfterSeconds": 0}),
]
