"""v5. Bound storage is required for file workers. Reap exhausted leases by state."""

INDEXES = [("jobs", ("state", "attempts", "available_at"), {})]
