
import tempfile
import unittest
from pathlib import Path

from app.core.task_manager import TaskManager
from app.database.database import Database


class TestGitTaskMetadata(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

        self.database_path = (
            Path(self.temp_dir.name) / "test_odysseus.db"
        )

        self.database = Database(self.database_path)
        await self.database.initialize()

        self.manager = TaskManager(self.database)

    async def asyncTearDown(self):
        self.temp_dir.cleanup()

    async def create_review_task(self):
        task = await self.manager.create_task(
            title="Review task",
            description="Task awaiting human review.",
        )

        return await self.manager.set_git_metadata(
            task_id=task.id,
            repository_path="/projects/example",
            worktree_path="/task_worktrees/example",
            branch=f"odysseus/{task.id}",
            base_commit="a" * 40,
            git_status="review",
        )

    async def test_migration_adds_git_columns_to_existing_database(self):
        import aiosqlite

        legacy_path = (
            Path(self.temp_dir.name) / "legacy_odysseus.db"
        )

        legacy_database = Database(legacy_path)

        async with aiosqlite.connect(legacy_path) as db:
            await db.execute("""
                CREATE TABLE tasks (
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

            await db.execute(
                """
                INSERT INTO tasks (
                    id, title, description, priority,
                    assigned_to, status, result, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "existing-task",
                    "Existing task",
                    "Preserve this task",
                    "normal",
                    None,
                    "completed",
                    "Previously completed",
                    "2026-01-01T00:00:00+00:00",
                ),
            )

            await db.commit()

        await legacy_database.initialize()

        task = await legacy_database.fetch_one(
            "SELECT * FROM tasks WHERE id = ?",
            ("existing-task",),
        )

        self.assertIsNotNone(task)
        self.assertEqual(task["title"], "Existing task")
        self.assertEqual(task["status"], "completed")
        self.assertEqual(
            task["result"],
            "Previously completed",
        )

        self.assertIsNone(task["git_repository_path"])
        self.assertIsNone(task["git_worktree_path"])
        self.assertIsNone(task["git_branch"])
        self.assertIsNone(task["git_base_commit"])
        self.assertEqual(task["git_status"], "not_created")

    async def test_migration_is_safe_to_run_multiple_times(self):
        await self.database.initialize()
        await self.database.initialize()

        columns = await self.database.fetch_all(
            "PRAGMA table_info(tasks)"
        )

        column_names = {
            column["name"] for column in columns
        }

        expected_columns = {
            "git_repository_path",
            "git_worktree_path",
            "git_branch",
            "git_base_commit",
            "git_status",
        }

        self.assertTrue(
            expected_columns.issubset(column_names)
        )

    async def test_new_task_has_default_git_status(self):
        task = await self.manager.create_task(
            title="Test task",
            description="Test Git metadata defaults.",
        )

        self.assertEqual(task.git_status, "not_created")
        self.assertIsNone(task.git_repository_path)
        self.assertIsNone(task.git_worktree_path)
        self.assertIsNone(task.git_branch)
        self.assertIsNone(task.git_base_commit)

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(
            saved_task.git_status,
            "not_created",
        )

    async def test_git_metadata_persists(self):
        task = await self.manager.create_task(
            title="Git task",
            description="Test metadata persistence.",
        )

        updated_task = await self.manager.set_git_metadata(
            task_id=task.id,
            repository_path="/projects/example",
            worktree_path="/task_worktrees/example",
            branch="odysseus/example",
            base_commit="a" * 40,
        )

        self.assertEqual(
            updated_task.git_repository_path,
            "/projects/example",
        )
        self.assertEqual(
            updated_task.git_worktree_path,
            "/task_worktrees/example",
        )
        self.assertEqual(
            updated_task.git_branch,
            "odysseus/example",
        )
        self.assertEqual(
            updated_task.git_base_commit,
            "a" * 40,
        )
        self.assertEqual(updated_task.git_status, "ready")

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(
            saved_task.git_branch,
            "odysseus/example",
        )

    async def test_git_status_updates_independently(self):
        task = await self.manager.create_task(
            title="Independent status task",
            description="Task and Git statuses are separate.",
        )

        await self.manager.update_status(
            task.id,
            "completed",
            "Task execution finished.",
        )

        updated_task = await self.manager.update_git_status(
            task.id,
            "review",
        )

        self.assertEqual(updated_task.status, "completed")
        self.assertEqual(updated_task.git_status, "review")

    async def test_invalid_git_status_is_rejected(self):
        task = await self.manager.create_task(
            title="Invalid status task",
            description="Test validation.",
        )

        with self.assertRaises(ValueError):
            await self.manager.update_git_status(
                task.id,
                "unknown_status",
            )

    async def test_empty_git_metadata_is_rejected(self):
        task = await self.manager.create_task(
            title="Invalid metadata task",
            description="Test metadata validation.",
        )

        with self.assertRaises(ValueError):
            await self.manager.set_git_metadata(
                task_id=task.id,
                repository_path="",
                worktree_path="/task_worktrees/example",
                branch="odysseus/example",
                base_commit="a" * 40,
            )

    async def test_reject_review_task_preserves_git_metadata(self):
        task = await self.create_review_task()

        rejected = await self.manager.reject_task(task.id)

        self.assertEqual(rejected.git_status, "rejected")
        self.assertEqual(
            rejected.git_repository_path,
            "/projects/example",
        )
        self.assertEqual(
            rejected.git_worktree_path,
            "/task_worktrees/example",
        )
        self.assertEqual(
            rejected.git_branch,
            f"odysseus/{task.id}",
        )
        self.assertEqual(rejected.git_base_commit, "a" * 40)

        saved_task = await self.manager.get_task(task.id)
        self.assertEqual(saved_task.git_status, "rejected")

    async def test_reject_task_preserves_execution_status(self):
        task = await self.create_review_task()

        await self.manager.update_status(
            task.id,
            "completed",
            "Developer work completed.",
        )

        rejected = await self.manager.reject_task(task.id)

        self.assertEqual(rejected.status, "completed")
        self.assertEqual(rejected.git_status, "rejected")
        self.assertEqual(
            rejected.result,
            "Developer work completed.",
        )

    async def test_reject_task_refuses_non_review_status(self):
        task = await self.manager.create_task(
            title="Not ready for review",
            description="This task has not reached review.",
        )

        with self.assertRaises(ValueError):
            await self.manager.reject_task(task.id)

        saved_task = await self.manager.get_task(task.id)
        self.assertEqual(saved_task.git_status, "not_created")


if __name__ == "__main__":
    unittest.main()
