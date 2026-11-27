
import asyncio
import tempfile
import unittest
from pathlib import Path

from app.core.task_manager import TaskManager
from app.database.database import Database


class TestDatabaseGitCleanup(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "cleanup_test.db"

        self.database = Database(database_path)
        await self.database.initialize()

        self.manager = TaskManager(self.database)

    async def asyncTearDown(self):
        self.temp_dir.cleanup()

    async def test_only_one_simultaneous_cleanup_claim_succeeds(self):
        task = await self.manager.create_task(
            title="Concurrent cleanup test",
            description="Verify atomic Git cleanup claiming.",
        )

        await self.manager.set_git_metadata(
            task_id=task.id,
            repository_path="/projects/example",
            worktree_path="/task_worktrees/example",
            branch=f"odysseus/{task.id}",
            base_commit="a" * 40,
            git_status="accepted",
        )

        results = await asyncio.gather(
            self.database.claim_task_git_cleanup(task.id),
            self.database.claim_task_git_cleanup(task.id),
        )

        self.assertCountEqual(results, [True, False])

        saved_task = await self.manager.get_task(task.id)

        self.assertEqual(
            saved_task.git_status,
            "cleanup_pending",
        )

        third_claim = await self.database.claim_task_git_cleanup(
            task.id
        )

        self.assertFalse(third_claim)


if __name__ == "__main__":
    unittest.main()
