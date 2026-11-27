"""Human approval and safe integration of completed Developer worktrees."""
import subprocess
from pathlib import Path
from datetime import datetime, timezone


class ApprovalManager:
    def __init__(self, task_manager, database, git_manager):
        self.task_manager = task_manager
        self.database = database
        self.git_manager = git_manager

    async def inspect(self, task_id: str) -> dict:
        task = await self.task_manager.get_task(task_id)
        if task.git_status not in {"review", "rejected"}:
            raise ValueError("Task is not awaiting Git review.")
        required = (
            task.git_repository_path, task.git_worktree_path,
            task.git_branch, task.git_base_commit,
        )
        if not all(required):
            raise ValueError("Task is missing Git worktree metadata.")
        return self.git_manager.inspect_task_worktree(
            task.git_repository_path,
            task.git_worktree_path,
            task.git_base_commit,
        )

    async def reject(self, task_id: str, reviewer: str = "local-user") -> dict:
        task = await self.task_manager.reject_task(task_id)
        await self._audit(task_id, "rejected", reviewer, "Task rejected; worktree retained.")
        return {"task_id": task_id, "git_status": task.git_status, "worktree_retained": True}

    async def approve_and_integrate(self, task_id: str, reviewer: str = "local-user") -> dict:
        task = await self.task_manager.get_task(task_id)
        if task.git_status != "review":
            raise ValueError("Only tasks awaiting review can be approved.")
        inspection = await self.inspect(task_id)
        if inspection["has_uncommitted_changes"]:
            raise ValueError("Cannot integrate a worktree with uncommitted changes.")
        if not inspection["changed_file_count"] and inspection["current_commit"] == task.git_base_commit:
            raise ValueError("There are no task changes to integrate.")
        repository = Path(task.git_repository_path).resolve()
        worktree = Path(task.git_worktree_path).resolve()
        if self.git_manager.get_current_branch(repository) == task.git_branch:
            raise ValueError("The original repository is unexpectedly on the task branch.")
        if not task.git_original_branch:
            raise ValueError("Task is missing its recorded original Git branch.")
        current_branch = self.git_manager.get_current_branch(repository)
        if current_branch != task.git_original_branch:
            raise ValueError(
                "The original repository is no longer on the branch used to create this task."
            )
        current_head = self.git_manager._run_git(repository, ["rev-parse", "HEAD"])
        if current_head != task.git_base_commit:
            raise ValueError(
                "The original repository changed since this task started. "
                "Rebase/recreate the task worktree before approval."
            )
        if self.git_manager.has_uncommitted_changes(repository):
            raise ValueError("The original repository has uncommitted changes.")
        if self.git_manager.get_current_branch(worktree) != f"odysseus/{task_id}":
            raise ValueError("Task worktree branch does not match task metadata.")
        result = subprocess.run(
            ["git", "-C", str(repository), "merge", "--no-ff", "--no-edit", task.git_branch],
            capture_output=True, text=True, timeout=self.git_manager.COMMAND_TIMEOUT,
            check=False,
        )
        if result.returncode != 0:
            subprocess.run(
                ["git", "-C", str(repository), "merge", "--abort"],
                capture_output=True, text=True, timeout=self.git_manager.COMMAND_TIMEOUT,
                check=False,
            )
            raise RuntimeError(
                "Git integration failed; merge was aborted and the worktree was retained. "
                + (result.stderr.strip()[-2000:] or "No Git error details were returned.")
            )
        await self.task_manager.update_git_status(task_id, "accepted")
        await self._audit(task_id, "approved_and_integrated", reviewer, current_head)
        return {
            "task_id": task_id,
            "git_status": "accepted",
            "branch": task.git_branch,
            "integrated": True,
            "commit": self.git_manager._run_git(repository, ["rev-parse", "HEAD"]),
            "worktree_retained": True,
        }

    async def _audit(self, task_id: str, action: str, actor: str, details: str):
        await self.database.execute(
            """INSERT INTO audit_events (id, task_id, action, actor, details, created_at)
               VALUES (lower(hex(randomblob(16))), ?, ?, ?, ?, ?)""",
            (task_id, action, actor, details, datetime.now(timezone.utc).isoformat()),
        )
