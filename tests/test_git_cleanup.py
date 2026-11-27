import subprocess
import tempfile
import unittest
from pathlib import Path

from app.core.git_manager import GitManager


class TestGitCleanup(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.repository = Path(self.temp_directory.name)

        self.worktree_directory = tempfile.TemporaryDirectory()
        self.worktree_parent = Path(self.worktree_directory.name)

        self.manager = GitManager()

        self._run_git(["init", "-b", "main"])
        self._run_git(["config", "user.name", "ODYSSEUS Test"])
        self._run_git([
            "config",
            "user.email",
            "odysseus-test@example.com",
        ])

        (self.repository / "test.txt").write_text(
            "Initial content\n",
            encoding="utf-8",
        )

        self._run_git(["add", "test.txt"])
        self._run_git(["commit", "-m", "Initial commit"])

    def tearDown(self):
        self.worktree_directory.cleanup()
        self.temp_directory.cleanup()

    def _run_git(self, arguments, repository=None):
        return subprocess.run(
            [
                "git",
                "-C",
                str(repository or self.repository),
                *arguments,
            ],
            capture_output=True,
            text=True,
            check=True,
        )

    def _create_task(self, task_id):
        worktree = self.worktree_parent / task_id

        result = self.manager.create_task_worktree(
            self.repository,
            worktree,
            task_id,
        )

        return worktree, result

    def _commit_task_change(self, worktree):
        (worktree / "test.txt").write_text(
            "Developer change\n",
            encoding="utf-8",
        )

        self._run_git(["add", "test.txt"], worktree)
        self._run_git(
            ["commit", "-m", "Developer change"],
            worktree,
        )

    def test_removes_integrated_clean_worktree(self):
        worktree, created = self._create_task("cleanup-success")

        self._commit_task_change(worktree)

        self._run_git([
            "merge",
            "--ff-only",
            created["branch"],
        ])

        self.manager.remove_task_worktree(
            self.repository,
            worktree,
            "cleanup-success",
        )

        self.assertFalse(worktree.exists())

        branches = self._run_git(
            ["branch", "--list", created["branch"]]
        ).stdout

        self.assertIn(created["branch"], branches)

    def test_refuses_uncommitted_changes(self):
        worktree, _ = self._create_task("cleanup-dirty")

        (worktree / "unfinished.txt").write_text(
            "Unfinished work\n",
            encoding="utf-8",
        )

        with self.assertRaises(RuntimeError):
            self.manager.remove_task_worktree(
                self.repository,
                worktree,
                "cleanup-dirty",
            )

        self.assertTrue(worktree.exists())
        self.assertTrue((worktree / "unfinished.txt").exists())

    def test_refuses_unintegrated_commits(self):
        worktree, _ = self._create_task("cleanup-unmerged")

        self._commit_task_change(worktree)

        with self.assertRaises(RuntimeError):
            self.manager.remove_task_worktree(
                self.repository,
                worktree,
                "cleanup-unmerged",
            )

        self.assertTrue(worktree.exists())

    def test_rejects_worktree_from_another_repository(self):
        worktree, _ = self._create_task("cleanup-wrong-repo")

        other_directory = tempfile.TemporaryDirectory()
        self.addCleanup(other_directory.cleanup)

        other_repository = Path(other_directory.name)

        self._run_git(
            ["init", "-b", "main"],
            other_repository,
        )

        with self.assertRaises((PermissionError, RuntimeError)):
            self.manager.remove_task_worktree(
                other_repository,
                worktree,
                "cleanup-wrong-repo",
            )

        self.assertTrue(worktree.exists())

    def test_rejects_wrong_task_branch(self):
        worktree, _ = self._create_task("cleanup-wrong-branch")

        self._run_git(
            ["switch", "-c", "odysseus/unexpected"],
            worktree,
        )

        with self.assertRaises(RuntimeError):
            self.manager.remove_task_worktree(
                self.repository,
                worktree,
                "cleanup-wrong-branch",
            )

        self.assertTrue(worktree.exists())

    def test_rejects_symlinked_ancestor_directory(self):
        worktree, _ = self._create_task("cleanup-symlink-parent")

        symlink_parent = self.worktree_parent / "symlink-parent"
        symlink_parent.symlink_to(
            self.worktree_parent,
            target_is_directory=True,
        )

        requested_path = (
            symlink_parent / "cleanup-symlink-parent"
        )

        with self.assertRaises(PermissionError):
            self.manager.remove_task_worktree(
                self.repository,
                requested_path,
                "cleanup-symlink-parent",
            )

        self.assertTrue(worktree.exists())


if __name__ == "__main__":
    unittest.main()
