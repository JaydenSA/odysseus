"""Append-only audit log stored in SQLite (additive table)."""

import json
from datetime import datetime, timezone
from uuid import uuid4

SENSITIVE_KEYS = {"token", "secret", "password", "api_key", "authorization"}


def _scrub(value):
    if isinstance(value, dict):
        return {
            k: ("[redacted]" if str(k).lower() in SENSITIVE_KEYS else _scrub(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


class AuditLog:
    def __init__(self, database):
        self.database = database

    async def initialize(self):
        """Extend the existing audit_events table additively with a category."""
        await self.database.execute(
            """CREATE TABLE IF NOT EXISTS audit_events (
                   id TEXT PRIMARY KEY, task_id TEXT, action TEXT NOT NULL,
                   actor TEXT NOT NULL, details TEXT, created_at TEXT NOT NULL)"""
        )
        columns = {
            row["name"] for row in
            await self.database.fetch_all("PRAGMA table_info(audit_events)")
        }
        if "category" not in columns:
            await self.database.execute(
                "ALTER TABLE audit_events ADD COLUMN category TEXT NOT NULL DEFAULT 'task'"
            )

    async def record(self, category: str, action: str, details: dict | None = None,
                     actor: str = "system") -> None:
        await self.database.execute(
            "INSERT INTO audit_events (id, task_id, action, actor, details, created_at, category)"
            " VALUES (?, NULL, ?, ?, ?, ?, ?)",
            (
                str(uuid4()), action, actor,
                json.dumps(_scrub(details or {}), default=str)[:8000],
                datetime.now(timezone.utc).isoformat(), category,
            ),
        )

    async def recent(self, limit: int = 100, category: str | None = None) -> list[dict]:
        limit = max(1, min(limit, 500))
        columns = "id, created_at, actor, category, action, details"
        if category:
            rows = await self.database.fetch_all(
                f"SELECT {columns} FROM audit_events WHERE category = ? "
                "ORDER BY created_at DESC LIMIT ?", (category, limit))
        else:
            rows = await self.database.fetch_all(
                f"SELECT {columns} FROM audit_events ORDER BY created_at DESC LIMIT ?", (limit,))
        return [{**r, "details": json.loads(r["details"] or "{}")} for r in rows]
