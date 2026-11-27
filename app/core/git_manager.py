import re
import subprocess
from pathlib import Path


class GitManager:
    """Provides safe Git inspection and isolated task worktrees."""

    COMMAND_TIMEOUT = 10

    ALLOWED_COMMANDS = {
        ("rev-parse", "--is-inside-work-tree"),
        ("rev-parse", "--show-toplevel"),
        ("rev-parse", "--git-common-dir"),
        ("rev-parse", "HEAD"),
        ("branch", "--show-current"),
        ("status", "--short", "--branch"),
        ("status", "--porcelain"),
        ("log", "-1", "--format=%H %s"),
        ("diff",),
        ("diff", "--cached"),
    }

    TASK_ID_PATTERN = re.compile(
        r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}"
    )

    COMMIT_PATTERN = re.compile(
        r"(?:[a-fA-F0-9]{40}|[a-fA-F0-9]{64})"
    )

    def __init__(self):
        self.git_executable = "git"

    @staticmethod
    def _validate_worktree_target(
        repository: Path,
        worktree_path: str | Path,
    ) -> Path:
        """Validate a worktree path without following symlinks."""

        requested = Path(worktree_path).expanduser()

        if not requested.is_absolute():
            requested = Path.cwd() / requested

        requested = Path(
            Path(requested.anchor),
            *requested.parts[1:],
        )

        current = Path(requested.anchor)

        for part in requested.parts[1:]:
            current = current / part

            if current.is_symlink():
                raise PermissionError(
                    "Task worktree paths cannot contain symlinks."
                )

        target = requested.parent.resolve() / requested.name

        try:
            target.relative_to(repository)
        except ValueError:
            pass
        else:
            raise PermissionError(
                "Task worktrees cannot be created inside "
                "the original repository."
            )

        if target.exists() or target.is_symlink():
            raise FileExistsError(
                f"Task worktree path already exists: {target}"
            )

        return target

    @staticmethod
    def _reject_symlinked_path_components(
        requested_path: str | Path,
    ) -> Path:
        """Reject symlinks in every existing component of a requested path."""

        requested = Path(requested_path).expanduser()

        if not requested.is_absolute():
            requested = Path.cwd() / requested

        requested = Path(
            requested.anchor,
            *requested.parts[1:],
        )

        current = Path(requested.anchor)

        for part in requested.parts[1:]:
            current = current / part

            if current.is_symlink():
                raise PermissionError(
                    "Task worktree paths cannot contain symlinks."
                )

        return requested

    def _run_git(
        self,
        repository_path: str | Path,
        arguments: list[str],
    ) -> str:
        """Execute an explicitly approved read-only Git command."""

        if not isinstance(arguments, list):
            raise ValueError("Git arguments must be a list.")

        if not all(isinstance(arg, str) for arg in arguments):
            raise ValueError("Git arguments must be strings.")

        allowed = tuple(arguments) in self.ALLOWED_COMMANDS

        if (
            not allowed
            and len(arguments) == 2
            and arguments[0] == "diff"
            and self.COMMIT_PATTERN.fullmatch(arguments[1])
        ):
            allowed = True

        if (
            not allowed
            and len(arguments) == 3
            and arguments[0] == "diff"
            and arguments[1] == "--name-only"
            and self.COMMIT_PATTERN.fullmatch(arguments[2])
        ):
            allowed = True

        if not allowed:
            raise PermissionError(
                "This Git command or its arguments are not allowed."
            )

        repository = Path(repository_path).resolve()

        if not repository.exists():
            raise FileNotFoundError(
                f"Repository path does not exist: {repository}"
            )

        if not repository.is_dir():
            raise NotADirectoryError(
                f"Repository path is not a directory: {repository}"
            )

        try:
            result = subprocess.run(
                [
                    self.git_executable,
                    "-C",
                    str(repository),
                    *arguments,
                ],
                capture_output=True,
                text=True,
                timeout=self.COMMAND_TIMEOUT,
                check=False,
            )

        except subprocess.TimeoutExpired as error:
            raise TimeoutError(
                "Git command exceeded the allowed time."
            ) from error

        except OSError as error:
            raise RuntimeError(
                "Unable to execute Git."
            ) from error

        if result.returncode != 0:
            raise RuntimeError(
                result.stderr.strip()
                or "Git command failed."
            )

        return result.stdout.rstrip("\n")

    @staticmethod
    def _parse_changed_files(status_output: str) -> list[dict]:
        """Convert Git porcelain status into structured file changes."""

        changed_files = []

        for line in status_output.splitlines():
            if len(line) < 4:
                continue

            index_status = line[0]
            working_status = line[1]
            file_path = line[3:]

            if " -> " in file_path:
                file_path = file_path.split(" -> ", 1)[1]

            status_codes = {index_status, working_status}

            if "?" in status_codes:
                change_type = "untracked"
            elif "D" in status_codes:
                change_type = "deleted"
            elif "A" in status_codes:
                change_type = "added"
            elif "R" in status_codes:
                change_type = "renamed"
            else:
                change_type = "modified"

            changed_files.append({
                "path": file_path,
                "change_type": change_type,
                "staged": index_status not in (" ", "?"),
                "unstaged": working_status not in (" ", "?"),
                "status": line[:2],
            })

        return changed_files

    def is_repository(
        self,
        repository_path: str | Path,
    ) -> bool:
        """Check whether a directory belongs to a Git repository."""

        try:
            result = self._run_git(
                repository_path,
                ["rev-parse", "--is-inside-work-tree"],
            )
            return result == "true"

        except (
            RuntimeError,
            FileNotFoundError,
            NotADirectoryError,
        ):
            return False

    def get_current_branch(
        self,
        repository_path: str | Path,
    ) -> str:
        """Return the current Git branch."""

        return self._run_git(
            repository_path,
            ["branch", "--show-current"],
        )

    def get_status(
        self,
        repository_path: str | Path,
    ) -> str:
        """Return the repository's working-tree status."""

        return self._run_git(
            repository_path,
            ["status", "--short", "--branch"],
        )

    def has_uncommitted_changes(
        self,
        repository_path: str | Path,
    ) -> bool:
        """Check for staged or unstaged changes."""

        status = self._run_git(
            repository_path,
            ["status", "--porcelain"],
        )
        return bool(status)

    def get_latest_commit(
        self,
        repository_path: str | Path,
    ) -> str:
        """Return the latest commit hash and message."""

        return self._run_git(
            repository_path,
            ["log", "-1", "--format=%H %s"],
        )

    def get_diff(
        self,
        repository_path: str | Path,
        staged: bool = False,
    ) -> str:
        """Return unstaged or staged changes."""

        arguments = ["diff"]

        if staged:
            arguments.append("--cached")

        return self._run_git(repository_path, arguments)

    def inspect_task_worktree(
        self,
        repository_path: str | Path,
        worktree_path: str | Path,
        base_commit: str,
    ) -> dict:
        """Inspect changes in an isolated task worktree."""

        if not isinstance(base_commit, str):
            raise ValueError("Base commit must be a string.")

        if not self.COMMIT_PATTERN.fullmatch(base_commit):
            raise ValueError("Base commit must be a valid Git hash.")

        repository = Path(repository_path).resolve()
        worktree = Path(worktree_path).expanduser().resolve()

        if not self.is_repository(repository):
            raise RuntimeError(
                "The supplied original directory is not a Git repository."
            )

        if not self.is_repository(worktree):
            raise RuntimeError(
                "The supplied task directory is not a Git repository."
            )

        repository_root = Path(
            self._run_git(repository, ["rev-parse", "--show-toplevel"])
        ).resolve()

        worktree_root = Path(
            self._run_git(worktree, ["rev-parse", "--show-toplevel"])
        ).resolve()

        if repository != repository_root:
            raise ValueError(
                "The original path must be the repository root."
            )

        if worktree != worktree_root:
            raise ValueError(
                "The task path must be the worktree root."
            )

        if worktree == repository or worktree.is_relative_to(repository):
            raise PermissionError(
                "Task inspection must use a separate worktree."
            )

        original_common_dir = Path(
            self._run_git(repository, ["rev-parse", "--git-common-dir"])
        )

        task_common_dir = Path(
            self._run_git(worktree, ["rev-parse", "--git-common-dir"])
        )

        if not original_common_dir.is_absolute():
            original_common_dir = (
                repository / original_common_dir
            ).resolve()
        else:
            original_common_dir = original_common_dir.resolve()

        if not task_common_dir.is_absolute():
            task_common_dir = (
                worktree / task_common_dir
            ).resolve()
        else:
            task_common_dir = task_common_dir.resolve()

        if original_common_dir != task_common_dir:
            raise PermissionError(
                "The supplied task directory does not belong "
                "to the original repository."
            )

        branch = self.get_current_branch(worktree)

        if not branch.startswith("odysseus/"):
            raise RuntimeError(
                "The supplied directory is not an ODYSSEUS task branch."
            )

        current_commit = self._run_git(
            worktree, ["rev-parse", "HEAD"]
        )

        status_output = self._run_git(
            worktree, ["status", "--porcelain"]
        )

        staged_diff = self._run_git(
            worktree, ["diff", "--cached"]
        )

        unstaged_diff = self._run_git(
            worktree, ["diff"]
        )

        total_diff = self._run_git(
            worktree, ["diff", base_commit]
        )
        committed_changed_paths = self._run_git(
            worktree, ["diff", "--name-only", base_commit]
        ).splitlines()

        changed_files = self._parse_changed_files(status_output)

        return {
            "branch": branch,
            "base_commit": base_commit,
            "current_commit": current_commit,
            "status": self.get_status(worktree),
            "changed_files": changed_files,
            "staged_diff": staged_diff,
            "unstaged_diff": unstaged_diff,
            "total_diff_from_base": total_diff,
            "has_uncommitted_changes": bool(status_output),
            "changed_file_count": len(changed_files),
            "total_changed_file_count": len(set(
                [item["path"] for item in changed_files] + committed_changed_paths
            )),
            "committed_changed_files": committed_changed_paths,
        }

    def create_task_worktree(
        self,
        repository_path: str | Path,
        worktree_path: str | Path,
        task_id: str,
    ) -> dict:
        """Create an isolated Git branch and working directory."""

        if not isinstance(task_id, str):
            raise ValueError("Task ID must be a string.")

        if not self.TASK_ID_PATTERN.fullmatch(task_id):
            raise ValueError(
                "Task ID must start with a letter or number "
                "and contain only letters, numbers, hyphens "
                "or underscores. Maximum length is 64 characters."
            )

        repository = Path(repository_path).resolve()

        if not self.is_repository(repository):
            raise RuntimeError(
                "The supplied directory is not a Git repository."
            )

        repository_root = Path(
            self._run_git(repository, ["rev-parse", "--show-toplevel"])
        ).resolve()

        if repository != repository_root:
            raise ValueError(
                "The supplied path must be the repository root."
            )

        if self.has_uncommitted_changes(repository):
            raise RuntimeError(
                "Cannot create a task worktree while the original "
                "repository has uncommitted changes."
            )

        original_branch = self.get_current_branch(repository)

        if not original_branch:
            raise RuntimeError(
                "Cannot create a task worktree from a detached HEAD."
            )

        base_commit = self._run_git(
            repository, ["rev-parse", "HEAD"]
        )

        target = self._validate_worktree_target(
            repository, worktree_path
        )

        target.parent.mkdir(parents=True, exist_ok=True)

        target = self._validate_worktree_target(
            repository, target
        )

        branch_name = f"odysseus/{task_id}"

        try:
            result = subprocess.run(
                [
                    self.git_executable,
                    "-C",
                    str(repository),
                    "worktree",
                    "add",
                    "-b",
                    branch_name,
                    str(target),
                    base_commit,
                ],
                capture_output=True,
                text=True,
                timeout=self.COMMAND_TIMEOUT,
                check=False,
            )

        except subprocess.TimeoutExpired as error:
            raise TimeoutError(
                "Git worktree creation exceeded the allowed time."
            ) from error

        except OSError as error:
            raise RuntimeError(
                "Unable to create the Git task worktree."
            ) from error

        if result.returncode != 0:
            raise RuntimeError(
                result.stderr.strip()
                or "Git worktree creation failed."
            )

        return {
            "task_id": task_id,
            "branch": branch_name,
            "original_branch": original_branch,
            "base_commit": base_commit,
            "worktree_path": str(target),
        }

    def remove_task_worktree(
        self,
        repository_path: str | Path,
        worktree_path: str | Path,
        task_id: str,
    ) -> dict:
        """Safely remove an integrated, clean task worktree.

        The task branch is deliberately preserved.
        """

        if not isinstance(task_id, str):
            raise ValueError("Task ID must be a string.")

        if not self.TASK_ID_PATTERN.fullmatch(task_id):
            raise ValueError("Invalid task ID.")

        repository = Path(repository_path).expanduser().resolve()
        requested_worktree = self._reject_symlinked_path_components(
            worktree_path
        )
        worktree = requested_worktree.resolve()

        if not self.is_repository(repository):
            raise RuntimeError(
                "The supplied original directory is not a Git repository."
            )

        if not self.is_repository(worktree):
            raise RuntimeError(
                "The supplied task directory is not a Git worktree."
            )

        repository_root = Path(
            self._run_git(repository, ["rev-parse", "--show-toplevel"])
        ).resolve()

        worktree_root = Path(
            self._run_git(worktree, ["rev-parse", "--show-toplevel"])
        ).resolve()

        if repository != repository_root:
            raise ValueError(
                "The original path must be the repository root."
            )

        if worktree != worktree_root:
            raise ValueError(
                "The task path must be the worktree root."
            )

        if worktree == repository or worktree.is_relative_to(repository):
            raise PermissionError(
                "Cannot remove a worktree inside the original repository."
            )

        expected_branch = f"odysseus/{task_id}"
        actual_branch = self.get_current_branch(worktree)

        if actual_branch != expected_branch:
            raise RuntimeError(
                "The task worktree is not on its expected branch."
            )

        self.inspect_task_worktree(
            repository,
            worktree,
            self._run_git(worktree, ["rev-parse", "HEAD"]),
        )

        if self.has_uncommitted_changes(worktree):
            raise RuntimeError(
                "Cannot remove a task worktree with uncommitted changes."
            )

        # A task branch can only be cleaned up after its current commit
        # is already an ancestor of the original repository's HEAD.
        task_commit = self._run_git(
            worktree, ["rev-parse", "HEAD"]
        )

        try:
            result = subprocess.run(
                [
                    self.git_executable,
                    "-C",
                    str(repository),
                    "merge-base",
                    "--is-ancestor",
                    task_commit,
                    "HEAD",
                ],
                capture_output=True,
                text=True,
                timeout=self.COMMAND_TIMEOUT,
                check=False,
            )

        except subprocess.TimeoutExpired as error:
            raise TimeoutError(
                "Git integration verification exceeded the allowed time."
            ) from error

        except OSError as error:
            raise RuntimeError(
                "Unable to verify task integration."
            ) from error

        if result.returncode == 1:
            raise RuntimeError(
                "Cannot remove a task worktree before its commits "
                "are integrated into the original repository."
            )

        if result.returncode != 0:
            raise RuntimeError(
                result.stderr.strip()
                or "Unable to verify task integration."
            )

        # No --force option: Git performs its own final safety checks.
        try:
            result = subprocess.run(
                [
                    self.git_executable,
                    "-C",
                    str(repository),
                    "worktree",
                    "remove",
                    "--",
                    str(worktree),
                ],
                capture_output=True,
                text=True,
                timeout=self.COMMAND_TIMEOUT,
                check=False,
            )

        except subprocess.TimeoutExpired as error:
            raise TimeoutError(
                "Git worktree removal exceeded the allowed time."
            ) from error

        except OSError as error:
            raise RuntimeError(
                "Unable to remove the Git task worktree."
            ) from error

        if result.returncode != 0:
            raise RuntimeError(
                result.stderr.strip()
                or "Git worktree removal failed."
            )

        return {
            "task_id": task_id,
            "branch": expected_branch,
            "worktree_path": str(worktree),
            "removed": True,
            "branch_preserved": True,
        }


    def rollback_new_task_worktree(
        self,
        repository_path: str | Path,
        worktree_path: str | Path,
        task_id: str,
    ) -> dict:
        """Remove a newly created, still-clean worktree and its branch.

        This is only for compensating a failed registration immediately
        after creation; normal task cleanup always preserves the branch.
        """
        repository = Path(repository_path).expanduser().resolve()
        requested = self._reject_symlinked_path_components(worktree_path)
        worktree = requested.resolve()
        expected_branch = f"odysseus/{task_id}"
        if not self.is_repository(repository) or not self.is_repository(worktree):
            raise RuntimeError("Repository or task worktree is unavailable.")
        if Path(self._run_git(repository, ["rev-parse", "--show-toplevel"])).resolve() != repository:
            raise ValueError("Repository path must be its root.")
        if Path(self._run_git(worktree, ["rev-parse", "--show-toplevel"])).resolve() != worktree:
            raise ValueError("Worktree path must be its root.")
        if self.get_current_branch(worktree) != expected_branch:
            raise PermissionError("Refusing to roll back an unexpected branch.")
        if self.has_uncommitted_changes(worktree):
            raise RuntimeError("Refusing to remove a worktree containing changes.")
        result = subprocess.run(
            [self.git_executable, "-C", str(repository), "worktree", "remove", "--force", "--", str(worktree)],
            capture_output=True, text=True, timeout=self.COMMAND_TIMEOUT, check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "Worktree rollback failed.")
        branch_result = subprocess.run(
            [self.git_executable, "-C", str(repository), "branch", "-D", expected_branch],
            capture_output=True, text=True, timeout=self.COMMAND_TIMEOUT, check=False,
        )
        if branch_result.returncode != 0:
            raise RuntimeError(branch_result.stderr.strip() or "Task branch rollback failed.")
        return {"removed": True, "branch_deleted": True}
