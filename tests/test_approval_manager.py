import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.core.approval_manager import ApprovalManager
from app.core.git_manager import GitManager


class FakeTaskManager:
    def __init__(self, task):
        self.task = task

    async def get_task(self, task_id):
        return self.task

    async def update_git_status(self, task_id, status):
        self.task.git_status = status
        return self.task

    async def reject_task(self, task_id):
        self.task.git_status = "rejected"
        return self.task


class FakeDatabase:
    async def execute(self, query, params=()):
        return None


class TestApprovalManager(unittest.IsolatedAsyncioTestCase):
    async def test_approved_worktree_is_merged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            worktrees = root / "worktrees"
            repo.mkdir()
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True)
            (repo / "README.md").write_text("original\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "initial"], check=True, capture_output=True)

            git = GitManager()
            task_id = "approval-test"
            metadata = git.create_task_worktree(repo, worktrees / task_id, task_id)
            (worktrees / task_id / "README.md").write_text("updated\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(worktrees / task_id), "add", "-A"], check=True)
            subprocess.run(
                ["git", "-C", str(worktrees / task_id), "-c", "user.name=Test",
                 "-c", "user.email=test@example.invalid", "commit", "-m", "change"],
                check=True, capture_output=True,
            )
            task = SimpleNamespace(
                id=task_id, git_status="review",
                git_repository_path=str(repo),
                git_worktree_path=metadata["worktree_path"],
                git_branch=metadata["branch"],
                git_base_commit=metadata["base_commit"],
                git_original_branch=metadata["original_branch"],
            )
            manager = ApprovalManager(FakeTaskManager(task), FakeDatabase(), git)
            result = await manager.approve_and_integrate(task_id)
            self.assertTrue(result["integrated"])
            self.assertEqual(task.git_status, "accepted")
            self.assertEqual((repo / "README.md").read_text(encoding="utf-8"), "updated\n")
            # The task worktree remains available for explicit cleanup.
            self.assertTrue((worktrees / task_id).exists())


if __name__ == "__main__":
    unittest.main()
