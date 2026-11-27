
import subprocess
import tempfile
import unittest
from pathlib import Path

from app.core.git_manager import GitManager


class TestGitManager(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.repository_path = Path(self.temp_directory.name)

        self.worktree_directory = tempfile.TemporaryDirectory()
        self.worktree_parent = Path(self.worktree_directory.name)

        self.git_manager = GitManager()

        self._run_git(["init", "-b", "main"])
        self._run_git(["config", "user.name", "ODYSSEUS Test"])
        self._run_git([
            "config",
            "user.email",
            "odysseus-test@example.com",
        ])

        self.test_file = self.repository_path / "test.txt"
        self.test_file.write_text(
            "Initial content\n",
            encoding="utf-8",
        )

        self._run_git(["add", "test.txt"])
        self._run_git(["commit", "-m", "Initial test commit"])

    def tearDown(self):
        self.worktree_directory.cleanup()
        self.temp_directory.cleanup()

    def _run_git(self, arguments):
        """Run Git directly inside the original test repository."""

        return subprocess.run(
            ["git", "-C", str(self.repository_path), *arguments],
            capture_output=True,
            text=True,
            check=True,
        )

    def _run_worktree_git(self, worktree_path, arguments):
        """Run Git directly inside a task worktree."""

        return subprocess.run(
            ["git", "-C", str(worktree_path), *arguments],
            capture_output=True,
            text=True,
            check=True,
        )

    def _create_worktree(self, task_id):
        """Create a task worktree and return its path and metadata."""

        target = self.worktree_parent / task_id

        result = self.git_manager.create_task_worktree(
            self.repository_path,
            target,
            task_id,
        )

        return target, result

    def test_detects_git_repository(self):
        self.assertTrue(
            self.git_manager.is_repository(self.repository_path)
        )

    def test_detects_non_git_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(
                self.git_manager.is_repository(directory)
            )

    def test_detects_missing_directory_as_non_repository(self):
        missing_path = self.repository_path / "missing"

        self.assertFalse(
            self.git_manager.is_repository(missing_path)
        )

    def test_get_current_branch(self):
        branch = self.git_manager.get_current_branch(
            self.repository_path
        )

        self.assertEqual(branch, "main")

    def test_get_status(self):
        status = self.git_manager.get_status(
            self.repository_path
        )

        self.assertIn("main", status)

    def test_clean_repository_has_no_uncommitted_changes(self):
        self.assertFalse(
            self.git_manager.has_uncommitted_changes(
                self.repository_path
            )
        )

    def test_detects_unstaged_changes(self):
        self.test_file.write_text(
            "Modified content\n",
            encoding="utf-8",
        )

        self.assertTrue(
            self.git_manager.has_uncommitted_changes(
                self.repository_path
            )
        )

    def test_detects_staged_changes(self):
        self.test_file.write_text(
            "Staged content\n",
            encoding="utf-8",
        )

        self._run_git(["add", "test.txt"])

        self.assertTrue(
            self.git_manager.has_uncommitted_changes(
                self.repository_path
            )
        )

    def test_get_latest_commit(self):
        commit = self.git_manager.get_latest_commit(
            self.repository_path
        )

        self.assertIn("Initial test commit", commit)

        commit_hash = commit.split(" ", 1)[0]

        self.assertEqual(len(commit_hash), 40)

    def test_get_unstaged_diff(self):
        self.test_file.write_text(
            "Modified content\n",
            encoding="utf-8",
        )

        diff = self.git_manager.get_diff(
            self.repository_path
        )

        self.assertIn("-Initial content", diff)
        self.assertIn("+Modified content", diff)

    def test_get_staged_diff(self):
        self.test_file.write_text(
            "Staged content\n",
            encoding="utf-8",
        )

        self._run_git(["add", "test.txt"])

        diff = self.git_manager.get_diff(
            self.repository_path,
            staged=True,
        )

        self.assertIn("-Initial content", diff)
        self.assertIn("+Staged content", diff)

    def test_rejects_write_commands(self):
        with self.assertRaises(PermissionError):
            self.git_manager._run_git(
                self.repository_path,
                ["reset", "--hard"],
            )

    def test_rejects_write_capable_diff_options(self):
        output_path = self.repository_path / "unexpected.txt"

        with self.assertRaises(PermissionError):
            self.git_manager._run_git(
                self.repository_path,
                ["diff", f"--output={output_path}"],
            )

        self.assertFalse(output_path.exists())

    def test_rejects_write_capable_log_options(self):
        output_path = self.repository_path / "unexpected.txt"

        with self.assertRaises(PermissionError):
            self.git_manager._run_git(
                self.repository_path,
                ["log", f"--output={output_path}"],
            )

        self.assertFalse(output_path.exists())

    def test_rejects_empty_command(self):
        with self.assertRaises(PermissionError):
            self.git_manager._run_git(
                self.repository_path,
                [],
            )

    def test_rejects_invalid_argument_types(self):
        with self.assertRaises(ValueError):
            self.git_manager._run_git(
                self.repository_path,
                ["diff", 123],
            )

    def test_rejects_non_list_arguments(self):
        with self.assertRaises(ValueError):
            self.git_manager._run_git(
                self.repository_path,
                "diff",
            )

    def test_rejects_missing_repository_path(self):
        with self.assertRaises(FileNotFoundError):
            self.git_manager.get_status(
                self.repository_path / "missing"
            )

    def test_rejects_file_as_repository_path(self):
        with self.assertRaises(NotADirectoryError):
            self.git_manager.get_status(self.test_file)

    def test_creates_task_worktree(self):
        target = self.worktree_parent / "task-001"

        result = self.git_manager.create_task_worktree(
            self.repository_path,
            target,
            "task-001",
        )

        self.assertTrue(target.is_dir())
        self.assertEqual(result["task_id"], "task-001")
        self.assertEqual(
            result["branch"],
            "odysseus/task-001",
        )
        self.assertEqual(result["original_branch"], "main")
        self.assertEqual(
            result["worktree_path"],
            str(target),
        )

    def test_records_starting_commit(self):
        expected_commit = self._run_git(
            ["rev-parse", "HEAD"]
        ).stdout.strip()

        result = self.git_manager.create_task_worktree(
            self.repository_path,
            self.worktree_parent / "task-002",
            "task-002",
        )

        self.assertEqual(
            result["base_commit"],
            expected_commit,
        )

    def test_original_branch_remains_unchanged(self):
        self.git_manager.create_task_worktree(
            self.repository_path,
            self.worktree_parent / "task-003",
            "task-003",
        )

        self.assertEqual(
            self.git_manager.get_current_branch(
                self.repository_path
            ),
            "main",
        )

    def test_task_changes_do_not_modify_original_repository(self):
        target = self.worktree_parent / "task-004"

        self.git_manager.create_task_worktree(
            self.repository_path,
            target,
            "task-004",
        )

        task_file = target / "developer-change.txt"
        task_file.write_text(
            "Task-specific change\n",
            encoding="utf-8",
        )

        self.assertFalse(
            (self.repository_path / "developer-change.txt").exists()
        )

        self.assertFalse(
            self.git_manager.has_uncommitted_changes(
                self.repository_path
            )
        )

    def test_rejects_worktree_creation_with_uncommitted_changes(self):
        self.test_file.write_text(
            "User's existing change\n",
            encoding="utf-8",
        )

        with self.assertRaises(RuntimeError):
            self.git_manager.create_task_worktree(
                self.repository_path,
                self.worktree_parent / "task-005",
                "task-005",
            )

    def test_rejects_invalid_task_id(self):
        with self.assertRaises(ValueError):
            self.git_manager.create_task_worktree(
                self.repository_path,
                self.worktree_parent / "task-006",
                "../unsafe",
            )

    def test_rejects_worktree_inside_original_repository(self):
        with self.assertRaises(PermissionError):
            self.git_manager.create_task_worktree(
                self.repository_path,
                self.repository_path / "task-worktree",
                "task-007",
            )

    def test_rejects_existing_worktree_path(self):
        target = self.worktree_parent / "existing"
        target.mkdir()

        with self.assertRaises(FileExistsError):
            self.git_manager.create_task_worktree(
                self.repository_path,
                target,
                "task-008",
            )

    def test_rejects_duplicate_task_branch(self):
        self._run_git([
            "branch",
            "odysseus/task-009",
        ])

        with self.assertRaises(RuntimeError):
            self.git_manager.create_task_worktree(
                self.repository_path,
                self.worktree_parent / "task-009",
                "task-009",
            )

    def test_rejects_worktree_target_that_is_symlink(self):
        real_target = self.worktree_parent / "real-target"
        real_target.mkdir()

        symlink_target = self.worktree_parent / "symlink-target"
        symlink_target.symlink_to(real_target)

        with self.assertRaises(PermissionError):
            self.git_manager.create_task_worktree(
                self.repository_path,
                symlink_target,
                "task-010",
            )

        self.assertTrue(real_target.is_dir())

    def test_rejects_symlink_parent_directory(self):
        real_parent = self.worktree_parent / "real-parent"
        real_parent.mkdir()

        symlink_parent = self.worktree_parent / "symlink-parent"
        symlink_parent.symlink_to(real_parent)

        with self.assertRaises(PermissionError):
            self.git_manager.create_task_worktree(
                self.repository_path,
                symlink_parent / "task-011",
                "task-011",
            )

        self.assertEqual(list(real_parent.iterdir()), [])

    def test_rejects_symlink_pointing_into_original_repository(self):
        symlink_target = self.worktree_parent / "repository-link"
        symlink_target.symlink_to(self.repository_path)

        with self.assertRaises(PermissionError):
            self.git_manager.create_task_worktree(
                self.repository_path,
                symlink_target / "task-012",
                "task-012",
            )

        self.assertFalse(
            (self.repository_path / "task-012").exists()
        )

    def test_rejects_symlinked_ancestor_directory(self):
        real_parent = self.worktree_parent / "real-ancestor"
        real_parent.mkdir()

        nested_parent = real_parent / "nested"
        nested_parent.mkdir()

        symlink_ancestor = self.worktree_parent / "ancestor-link"
        symlink_ancestor.symlink_to(real_parent)

        with self.assertRaises(PermissionError):
            self.git_manager.create_task_worktree(
                self.repository_path,
                symlink_ancestor / "nested" / "task-013",
                "task-013",
            )

        self.assertEqual(list(nested_parent.iterdir()), [])

    # ---------------------------------------------------------
    # TASK WORKTREE INSPECTION TESTS
    # ---------------------------------------------------------

    def test_inspects_clean_task_worktree(self):
        target, created = self._create_worktree("inspect-clean")

        result = self.git_manager.inspect_task_worktree(
            self.repository_path,
            target,
            created["base_commit"],
        )

        self.assertEqual(result["branch"], "odysseus/inspect-clean")
        self.assertEqual(result["base_commit"], created["base_commit"])
        self.assertEqual(result["current_commit"], created["base_commit"])
        self.assertEqual(result["changed_files"], [])
        self.assertEqual(result["changed_file_count"], 0)
        self.assertFalse(result["has_uncommitted_changes"])
        self.assertEqual(result["staged_diff"], "")
        self.assertEqual(result["unstaged_diff"], "")
        self.assertEqual(result["total_diff_from_base"], "")

    def test_inspects_unstaged_modification(self):
        target, created = self._create_worktree("inspect-unstaged")

        (target / "test.txt").write_text(
            "Developer modification\n",
            encoding="utf-8",
        )

        result = self.git_manager.inspect_task_worktree(
            self.repository_path,
            target,
            created["base_commit"],
        )

        self.assertTrue(result["has_uncommitted_changes"])
        self.assertEqual(result["changed_file_count"], 1)
        self.assertEqual(result["changed_files"][0]["path"], "test.txt")
        self.assertEqual(result["changed_files"][0]["change_type"], "modified")
        self.assertFalse(result["changed_files"][0]["staged"])
        self.assertTrue(result["changed_files"][0]["unstaged"])
        self.assertIn("Developer modification", result["unstaged_diff"])
        self.assertIn("Developer modification", result["total_diff_from_base"])

    def test_inspects_staged_modification(self):
        target, created = self._create_worktree("inspect-staged")

        (target / "test.txt").write_text(
            "Staged developer modification\n",
            encoding="utf-8",
        )

        self._run_worktree_git(target, ["add", "test.txt"])

        result = self.git_manager.inspect_task_worktree(
            self.repository_path,
            target,
            created["base_commit"],
        )

        self.assertTrue(result["has_uncommitted_changes"])
        self.assertEqual(result["changed_file_count"], 1)
        self.assertTrue(result["changed_files"][0]["staged"])
        self.assertFalse(result["changed_files"][0]["unstaged"])
        self.assertIn("Staged developer modification", result["staged_diff"])

    def test_inspects_untracked_file(self):
        target, created = self._create_worktree("inspect-untracked")

        (target / "new-file.txt").write_text(
            "New developer file\n",
            encoding="utf-8",
        )

        result = self.git_manager.inspect_task_worktree(
            self.repository_path,
            target,
            created["base_commit"],
        )

        self.assertEqual(result["changed_file_count"], 1)
        self.assertEqual(result["changed_files"][0]["path"], "new-file.txt")
        self.assertEqual(result["changed_files"][0]["change_type"], "untracked")
        self.assertTrue(result["has_uncommitted_changes"])

    def test_inspects_deleted_file(self):
        target, created = self._create_worktree("inspect-deleted")

        (target / "test.txt").unlink()

        result = self.git_manager.inspect_task_worktree(
            self.repository_path,
            target,
            created["base_commit"],
        )

        self.assertEqual(result["changed_file_count"], 1)
        self.assertEqual(result["changed_files"][0]["change_type"], "deleted")
        self.assertTrue(result["changed_files"][0]["unstaged"])

    def test_total_diff_includes_committed_task_changes(self):
        target, created = self._create_worktree("inspect-committed")

        (target / "test.txt").write_text(
            "Committed developer modification\n",
            encoding="utf-8",
        )

        self._run_worktree_git(target, ["add", "test.txt"])
        self._run_worktree_git(
            target,
            ["commit", "-m", "Developer task change"],
        )

        result = self.git_manager.inspect_task_worktree(
            self.repository_path,
            target,
            created["base_commit"],
        )

        self.assertNotEqual(result["current_commit"], created["base_commit"])
        self.assertEqual(result["changed_files"], [])
        self.assertFalse(result["has_uncommitted_changes"])
        self.assertIn(
            "Committed developer modification",
            result["total_diff_from_base"],
        )

    def test_rejects_invalid_base_commit(self):
        target, _ = self._create_worktree("inspect-invalid-base")

        with self.assertRaises(ValueError):
            self.git_manager.inspect_task_worktree(
                self.repository_path,
                target,
                "not-a-valid-commit",
            )

    def test_rejects_nonexistent_base_commit(self):
        target, _ = self._create_worktree("inspect-missing-base")

        with self.assertRaises(RuntimeError):
            self.git_manager.inspect_task_worktree(
                self.repository_path,
                target,
                "a" * 40,
            )


if __name__ == "__main__":
    unittest.main()
