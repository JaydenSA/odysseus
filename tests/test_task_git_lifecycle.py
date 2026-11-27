
import tempfile
import unittest
from pathlib import Path

from app.core.task_manager import TaskManager
from app.database.database import Database


class FakeGitManager:
    def __init__(self, result=None, error=None):
        self.result = result or {
            "removed": True,
            "branch_preserved": True,
        }
        self.error = error
        self.calls = []

    def remove_task_worktree(
        self,
        repository_path,
        worktree_path,
        task_id,
    ):
        self.calls.append(
            (repository_path, worktree_path, task_id)
        )

        if self.error is not None:
            raise self.error

        return {
            **self.result,
            "task_id": task_id,
            "branch": f"odysseus/{task_id}",
            "worktree_path": worktree_path,
        }


class TestTaskGitLifecycle(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

        self.database_path = (
            Path(self.temp_dir.name) / "lifecycle.db"
        )

        self.database = Database(self.database_path)
        await self.database.initialize()

        self.git_manager = FakeGitManager()

        self.manager = TaskManager(
            self.database,
            self.git_manager,
        )

    async def asyncTearDown(self):
        self.temp_dir.cleanup()

    async def create_task(self, git_status="accepted"):
        task = await self.manager.create_task(
            title="Lifecycle cleanup task",
            description="Test safe Git worktree cleanup.",
        )

        return await self.manager.set_git_metadata(
            task_id=task.id,
            repository_path="/temporary/repository",
            worktree_path=f"/temporary/worktrees/{task.id}",
            branch=f"odysseus/{task.id}",
            base_commit="a" * 40,
            git_status=git_status,
        )

    async def test_successful_cleanup_marks_task_cleaned(self):
        task = await self.create_task()

        result = await self.manager.cleanup_task_worktree(
            task.id
        )

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(saved_task.git_status, "cleaned")
        self.assertEqual(saved_task.status, "pending")
        self.assertEqual(
            saved_task.git_branch,
            f"odysseus/{task.id}",
        )
        self.assertTrue(result["removed"])
        self.assertTrue(result["branch_preserved"])
        self.assertEqual(result["git_status"], "cleaned")

        self.assertEqual(
            self.git_manager.calls,
            [(
                "/temporary/repository",
                f"/temporary/worktrees/{task.id}",
                task.id,
            )],
        )

    async def test_cleanup_refuses_task_not_accepted(self):
        task = await self.create_task(git_status="review")

        with self.assertRaises(ValueError):
            await self.manager.cleanup_task_worktree(
                task.id
            )

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(saved_task.git_status, "review")
        self.assertEqual(self.git_manager.calls, [])

    async def test_cleanup_refuses_missing_git_metadata(self):
        task = await self.manager.create_task(
            title="Missing metadata",
            description="No Git workspace was registered.",
        )

        await self.manager.update_git_status(
            task.id,
            "accepted",
        )

        with self.assertRaises(ValueError):
            await self.manager.cleanup_task_worktree(
                task.id
            )

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(saved_task.git_status, "accepted")
        self.assertEqual(self.git_manager.calls, [])

    async def test_git_cleanup_error_preserves_cleanup_pending(self):
        task = await self.create_task()

        self.git_manager.error = RuntimeError(
            "Worktree still contains uncommitted changes."
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "uncommitted changes",
        ):
            await self.manager.cleanup_task_worktree(
                task.id
            )

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(
            saved_task.git_status,
            "cleanup_pending",
        )
        self.assertEqual(len(self.git_manager.calls), 1)

    async def test_cleanup_requires_git_removal_confirmation(self):
        task = await self.create_task()

        self.git_manager.result = {
            "removed": False,
            "branch_preserved": True,
        }

        with self.assertRaisesRegex(
            RuntimeError,
            "did not confirm",
        ):
            await self.manager.cleanup_task_worktree(
                task.id
            )

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(
            saved_task.git_status,
            "cleanup_pending",
        )

    async def test_cleanup_requires_branch_preservation_confirmation(self):
        task = await self.create_task()

        self.git_manager.result = {
            "removed": True,
            "branch_preserved": False,
        }

        with self.assertRaisesRegex(
            RuntimeError,
            "branch was preserved",
        ):
            await self.manager.cleanup_task_worktree(
                task.id
            )

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(
            saved_task.git_status,
            "cleanup_pending",
        )

    async def test_cleanup_unavailable_without_git_manager(self):
        task = await self.create_task()

        manager_without_git = TaskManager(self.database)

        with self.assertRaisesRegex(
            RuntimeError,
            "no GitManager",
        ):
            await manager_without_git.cleanup_task_worktree(
                task.id
            )

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(saved_task.git_status, "accepted")

    async def test_cleanup_refuses_unexpected_branch_metadata(self):
        task = await self.create_task()

        await self.database.execute(
            """
            UPDATE tasks
            SET git_branch = ?
            WHERE id = ?
            """,
            ("odysseus/some-other-task", task.id),
        )

        with self.assertRaisesRegex(
            ValueError,
            "does not match",
        ):
            await self.manager.cleanup_task_worktree(
                task.id
            )

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(saved_task.git_status, "accepted")
        self.assertEqual(self.git_manager.calls, [])


if __name__ == "__main__":
    unittest.main()
