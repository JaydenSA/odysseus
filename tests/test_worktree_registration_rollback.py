import subprocess
import tempfile
import unittest
from pathlib import Path

from app.core.git_manager import GitManager


class TestWorktreeRegistrationRollback(unittest.TestCase):
    def test_removes_new_worktree_and_branch_when_registration_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True)
            (repo / "README.md").write_text("base\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "initial"], check=True, capture_output=True)

            worktree = root / "worktrees" / "rollback-task"
            git = GitManager()
            git.create_task_worktree(repo, worktree, "rollback-task")
            result = git.rollback_new_task_worktree(repo, worktree, "rollback-task")
            self.assertTrue(result["removed"])
            self.assertFalse(worktree.exists())
            branches = subprocess.run(
                ["git", "-C", str(repo), "branch", "--list", "odysseus/rollback-task"],
                check=True, capture_output=True, text=True,
            ).stdout
            self.assertEqual(branches.strip(), "")


if __name__ == "__main__":
    unittest.main()
