import os

import aiosqlite
from pathlib import Path
from datetime import datetime, timezone


DATABASE_PATH = Path(
    os.getenv("ODYSSEUS_DATABASE_PATH", "").strip()
    or Path(__file__).resolve().parents[2] / "odysseus.db"
).expanduser()


class Database:
    def __init__(self, database_path=DATABASE_PATH):
        self.database_path = database_path

    async def initialize(self):
        async with aiosqlite.connect(self.database_path) as db:

            await db.execute("""
                CREATE TABLE IF NOT EXISTS agents (
                    name TEXT PRIMARY KEY,
                    role TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            await db.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    assigned_to TEXT,
                    status TEXT NOT NULL,
                    result TEXT,
                    created_at TEXT NOT NULL
                )
            """)

            # Additive migration: preserve existing task records.
            cursor = await db.execute(
                "PRAGMA table_info(tasks)"
            )

            existing_columns = {
                row[1] for row in await cursor.fetchall()
            }

            migrations = {
                "git_repository_path": (
                    "ALTER TABLE tasks "
                    "ADD COLUMN git_repository_path TEXT"
                ),
                "git_worktree_path": (
                    "ALTER TABLE tasks "
                    "ADD COLUMN git_worktree_path TEXT"
                ),
                "git_branch": (
                    "ALTER TABLE tasks "
                    "ADD COLUMN git_branch TEXT"
                ),
                "git_base_commit": (
                    "ALTER TABLE tasks "
                    "ADD COLUMN git_base_commit TEXT"
                ),
                "git_status": (
                    "ALTER TABLE tasks "
                    "ADD COLUMN git_status TEXT "
                    "NOT NULL DEFAULT 'not_created'"
                ),
                "git_original_branch": (
                    "ALTER TABLE tasks "
                    "ADD COLUMN git_original_branch TEXT"
                ),
            }

            for column, statement in migrations.items():
                if column not in existing_columns:
                    await db.execute(statement)

            await db.execute("""
                CREATE TABLE IF NOT EXISTS task_executions (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    result TEXT,
                    error TEXT
                )
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_task_executions_task_id
                ON task_executions (
                    task_id,
                    started_at
                )
            """)

            await db.execute("""
                CREATE TABLE IF NOT EXISTS conversation_messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_conversation_messages
                ON conversation_messages (
                    conversation_id,
                    agent_name,
                    created_at
                )
            """)

            await db.execute("""
                CREATE TABLE IF NOT EXISTS discord_user_conversations (
                    discord_user_id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)

            # Persistent project memory and audit trail. These tables are
            # additive and do not modify or delete existing user records.
            await db.execute("""
                CREATE TABLE IF NOT EXISTS project_memory (
                    id TEXT PRIMARY KEY,
                    project TEXT NOT NULL,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_project_memory_project_created
                ON project_memory (project, created_at)
            """)

            await db.execute("""
                CREATE TABLE IF NOT EXISTS audit_events (
                    id TEXT PRIMARY KEY,
                    task_id TEXT,
                    action TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details TEXT,
                    created_at TEXT NOT NULL
                )
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_audit_events_task_created
                ON audit_events (task_id, created_at)
            """)

            await db.execute("""
                CREATE TABLE IF NOT EXISTS task_events (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    details TEXT,
                    created_at TEXT NOT NULL
                )
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_task_events_task_created
                ON task_events (task_id, created_at)
            """)

            await db.commit()

    async def execute(self, query, parameters=()):
        async with aiosqlite.connect(self.database_path) as db:
            cursor = await db.execute(query, parameters)
            await db.commit()
            return cursor.lastrowid

    async def fetch_all(self, query, parameters=()):
        async with aiosqlite.connect(self.database_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(query, parameters)
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def fetch_one(self, query, parameters=()):
        async with aiosqlite.connect(self.database_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(query, parameters)
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def claim_task(self, task_id: str) -> bool:
        """
        Atomically claim a pending task.

        Returns True if this request successfully claimed it.
        Returns False if the task is unavailable or already claimed.
        """

        async with aiosqlite.connect(self.database_path) as db:

            cursor = await db.execute(
                """
                UPDATE tasks
                SET status = 'in_progress'
                WHERE id = ?
                AND status = 'pending'
                """,
                (task_id,),
            )

            await db.commit()

            return cursor.rowcount == 1

    async def claim_task_git_cleanup(
        self,
        task_id: str,
    ) -> bool:
        """
        Atomically claim Git worktree cleanup for a task.

        Only one request can transition a task from accepted
        to cleanup_pending.

        Returns True if this request claimed cleanup.
        Returns False if the task was not accepted or another
        request already claimed it.
        """

        async with aiosqlite.connect(self.database_path) as db:

            cursor = await db.execute(
                """
                UPDATE tasks
                SET git_status = 'cleanup_pending'
                WHERE id = ?
                AND git_status = 'accepted'
                """,
                (task_id,),
            )

            await db.commit()

            return cursor.rowcount == 1

    async def cancel_task(self, task_id: str) -> bool:
        """
        Atomically cancel a pending or running task.

        Active execution-history records are marked as cancelled.
        Previous execution records are preserved.

        Returns True if the task was cancelled.
        Returns False if it could not be cancelled.
        """

        now = datetime.now(timezone.utc).isoformat()

        async with aiosqlite.connect(self.database_path) as db:

            cursor = await db.execute(
                """
                UPDATE tasks
                SET status = 'cancelled'
                WHERE id = ?
                AND status IN ('pending', 'in_progress')
                """,
                (task_id,),
            )

            if cursor.rowcount != 1:
                await db.rollback()
                return False

            await db.execute(
                """
                UPDATE task_executions
                SET
                    status = 'cancelled',
                    completed_at = ?,
                    error = ?
                WHERE task_id = ?
                AND status = 'in_progress'
                """,
                (
                    now,
                    "Task was cancelled.",
                    task_id,
                ),
            )

            await db.commit()

            return True

    async def get_discord_conversation_id(
        self,
        discord_user_id: str,
    ) -> str | None:

        result = await self.fetch_one(
            """
            SELECT conversation_id
            FROM discord_user_conversations
            WHERE discord_user_id = ?
            """,
            (discord_user_id,),
        )

        return result["conversation_id"] if result else None

    async def set_discord_conversation_id(
        self,
        discord_user_id: str,
        conversation_id: str,
    ) -> None:

        now = datetime.now(timezone.utc).isoformat()

        await self.execute(
            """
            INSERT INTO discord_user_conversations (
                discord_user_id,
                conversation_id,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(discord_user_id)
            DO UPDATE SET
                conversation_id = excluded.conversation_id,
                updated_at = excluded.updated_at
            """,
            (
                discord_user_id,
                conversation_id,
                now,
                now,
            ),
        )

    async def delete_discord_conversation_mapping(
        self,
        discord_user_id: str,
    ) -> None:

        await self.execute(
            """
            DELETE FROM discord_user_conversations
            WHERE discord_user_id = ?
            """,
            (discord_user_id,),
        )
