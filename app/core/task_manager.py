from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4
from pathlib import Path

from app.core.git_manager import GitManager
from app.database.database import Database


VALID_STATUSES = {
    "pending",
    "in_progress",
    "completed",
    "failed",
    "needs_fix",
    "cancelled",
}

VALID_PRIORITIES = {
    "low",
    "normal",
    "high",
    "critical",
}

VALID_GIT_STATUSES = {
    "not_created",
    "creating",
    "ready",
    "review",
    "accepted",
    "rejected",
    "cleanup_pending",
    "cleaned",
    "failed",
}

DEFAULT_MAX_RETRIES = 3


@dataclass
class Task:
    id: str
    title: str
    description: str
    priority: str = "normal"
    assigned_to: str | None = None
    status: str = "pending"
    result: str | None = None
    created_at: str = field(
        default_factory=lambda: datetime.now(
            timezone.utc
        ).isoformat()
    )
    git_repository_path: str | None = None
    git_worktree_path: str | None = None
    git_branch: str | None = None
    git_base_commit: str | None = None
    git_status: str = "not_created"
    git_original_branch: str | None = None


class TaskManager:
    """Persistent task manager backed by SQLite."""

    def __init__(
        self,
        database: Database,
        git_manager: GitManager | None = None,
    ):
        self.database = database
        self.git_manager = git_manager

    def _to_task(self, row: dict) -> Task:
        return Task(**row)

    async def create_task(
        self,
        title: str,
        description: str,
        priority: str = "normal",
        assigned_to: str | None = None,
    ) -> Task:

        if not title.strip():
            raise ValueError("Task title cannot be empty.")

        if priority not in VALID_PRIORITIES:
            raise ValueError("Invalid task priority.")

        task = Task(
            id=str(uuid4()),
            title=title,
            description=description,
            priority=priority,
            assigned_to=assigned_to,
        )

        await self.database.execute(
            """
            INSERT INTO tasks (
                id, title, description, priority,
                assigned_to, status, result, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task.id,
                task.title,
                task.description,
                task.priority,
                task.assigned_to,
                task.status,
                task.result,
                task.created_at,
            ),
        )

        return task

    async def get_task(self, task_id: str) -> Task:
        row = await self.database.fetch_one(
            "SELECT * FROM tasks WHERE id = ?",
            (task_id,),
        )

        if row is None:
            raise KeyError(f"Task '{task_id}' not found.")

        return self._to_task(row)

    async def list_tasks(self) -> list[Task]:
        rows = await self.database.fetch_all(
            "SELECT * FROM tasks ORDER BY created_at DESC"
        )

        return [self._to_task(row) for row in rows]

    async def claim_task(self, task_id: str) -> Task | None:
        """Atomically claim a pending task."""

        claimed = await self.database.claim_task(task_id)

        if not claimed:
            return None

        return await self.get_task(task_id)

    async def cancel_task(self, task_id: str) -> Task:
        """
        Cancel a pending or running task.

        Execution history is preserved by the database.
        Completed, failed and already-cancelled tasks
        cannot be cancelled.
        """

        task = await self.get_task(task_id)

        if task.status not in {"pending", "in_progress"}:
            raise ValueError(
                f"Task cannot be cancelled from status '{task.status}'."
            )

        cancelled = await self.database.cancel_task(task_id)

        if not cancelled:
            raise ValueError(
                "Task could not be cancelled. "
                "Its status may have changed."
            )

        return await self.get_task(task_id)

    async def get_retry_count(self, task_id: str) -> int:
        """Return the number of previous execution attempts."""

        await self.get_task(task_id)

        row = await self.database.fetch_one(
            """
            SELECT COUNT(*) AS total
            FROM task_executions
            WHERE task_id = ?
            """,
            (task_id,),
        )

        return row["total"]

    async def retry_task(
        self,
        task_id: str,
        max_retries: int = DEFAULT_MAX_RETRIES,
    ) -> Task:
        """
        Return a failed task to pending status.

        max_retries represents additional attempts,
        excluding the original execution.

        Previous execution records are preserved.
        """

        if (
            not isinstance(max_retries, int)
            or isinstance(max_retries, bool)
            or max_retries < 0
        ):
            raise ValueError(
                "Maximum retries must be a non-negative integer."
            )

        task = await self.get_task(task_id)

        if task.status not in ("failed", "needs_fix"):
            raise ValueError(
                "Only failed or needs_fix tasks can be retried."
            )

        retry_count = await self.get_retry_count(task_id)

        maximum_attempts = max_retries + 1

        if retry_count >= maximum_attempts:
            raise ValueError(
                f"Maximum retry limit reached. "
                f"Allowed attempts: {maximum_attempts}."
            )

        await self.database.execute(
            """
            UPDATE tasks
            SET status = 'pending',
                result = NULL
            WHERE id = ?
            AND status IN ('failed', 'needs_fix')
            """,
            (task_id,),
        )

        updated_task = await self.get_task(task_id)

        if updated_task.status != "pending":
            raise ValueError(
                "Task could not be returned to pending status."
            )

        return updated_task

    async def set_git_metadata(
        self,
        task_id: str,
        repository_path: str,
        worktree_path: str,
        branch: str,
        base_commit: str,
        git_status: str = "ready",
        original_branch: str | None = None,
    ) -> Task:
        """Persist the Git workspace metadata for a task."""

        if not all(
            isinstance(value, str) and value.strip()
            for value in (
                repository_path,
                worktree_path,
                branch,
                base_commit,
            )
        ):
            raise ValueError(
                "Git repository, worktree, branch and base commit "
                "must all be non-empty strings."
            )

        if git_status not in VALID_GIT_STATUSES:
            raise ValueError("Invalid Git lifecycle status.")

        await self.get_task(task_id)

        await self.database.execute(
            """
            UPDATE tasks
            SET
                git_repository_path = ?,
                git_worktree_path = ?,
                git_branch = ?,
                git_base_commit = ?,
                git_status = ?,
                git_original_branch = ?
            WHERE id = ?
            """,
            (
                repository_path,
                worktree_path,
                branch,
                base_commit,
                git_status,
                original_branch,
                task_id,
            ),
        )

        return await self.get_task(task_id)

    async def update_git_status(
        self,
        task_id: str,
        git_status: str,
    ) -> Task:
        """Update Git lifecycle status independently of task status."""

        if git_status not in VALID_GIT_STATUSES:
            raise ValueError("Invalid Git lifecycle status.")

        await self.get_task(task_id)

        await self.database.execute(
            """
            UPDATE tasks
            SET git_status = ?
            WHERE id = ?
            """,
            (git_status, task_id),
        )

        return await self.get_task(task_id)

    async def reject_task(self, task_id: str) -> Task:
        """
        Reject a task awaiting review.

        Only the Git lifecycle status changes.
        Execution status, result and Git metadata are preserved.
        The worktree and branch are not deleted.
        """

        task = await self.get_task(task_id)

        if task.git_status != "review":
            raise ValueError(
                "Only tasks awaiting Git review can be rejected."
            )

        await self.database.execute(
            """
            UPDATE tasks
            SET git_status = 'rejected'
            WHERE id = ?
            AND git_status = 'review'
            """,
            (task_id,),
        )

        updated_task = await self.get_task(task_id)

        if updated_task.git_status != "rejected":
            raise ValueError(
                "Task could not be rejected. "
                "Its Git lifecycle status may have changed."
            )

        return updated_task

    async def cleanup_task_worktree(self, task_id: str) -> dict:
        """
        Safely clean up an accepted task's integrated Git worktree.

        The Git branch and task record are preserved. If Git cleanup
        fails, the task remains in cleanup_pending for later inspection
        or recovery.
        """

        if self.git_manager is None:
            raise RuntimeError(
                "Git cleanup is unavailable because no GitManager "
                "was configured."
            )

        task = await self.get_task(task_id)

        if task.git_status != "accepted":
            raise ValueError(
                "Only accepted tasks can have their worktrees cleaned up."
            )

        if not all(
            isinstance(value, str) and value.strip()
            for value in (
                task.git_repository_path,
                task.git_worktree_path,
                task.git_branch,
                task.git_base_commit,
            )
        ):
            raise ValueError(
                "Task is missing required Git workspace metadata."
            )

        expected_branch = f"odysseus/{task.id}"

        if task.git_branch != expected_branch:
            raise ValueError(
                "Task Git branch does not match its expected branch."
            )

        # Atomically claim cleanup. Exactly one request can transition
        # this task from accepted to cleanup_pending.
        claimed = await self.database.claim_task_git_cleanup(task_id)

        if not claimed:
            raise ValueError(
                "Task could not enter cleanup_pending. "
                "It may no longer be accepted or another request "
                "may already have claimed cleanup."
            )

        # Do not catch Git errors here: preserve cleanup_pending so
        # the caller can report the failure and the operation can
        # be investigated without losing the worktree.
        cleanup_result = self.git_manager.remove_task_worktree(
            task.git_repository_path,
            task.git_worktree_path,
            task.id,
        )

        if cleanup_result.get("removed") is not True:
            raise RuntimeError(
                "GitManager did not confirm that the task worktree "
                "was removed."
            )

        if cleanup_result.get("branch_preserved") is not True:
            raise RuntimeError(
                "GitManager did not confirm that the task branch "
                "was preserved."
            )

        await self.database.execute(
            """
            UPDATE tasks
            SET git_status = 'cleaned'
            WHERE id = ?
            AND git_status = 'cleanup_pending'
            """,
            (task_id,),
        )

        cleaned_task = await self.get_task(task_id)

        if cleaned_task.git_status != "cleaned":
            raise RuntimeError(
                "The worktree was removed, but the task's Git status "
                "could not be updated to cleaned."
            )

        return {
            **cleanup_result,
            "git_status": cleaned_task.git_status,
        }

    async def start_execution(
        self,
        task_id: str,
        agent_name: str,
    ) -> dict:
        """Create a new execution-history record."""

        if not agent_name.strip():
            raise ValueError("Agent name cannot be empty.")

        await self.get_task(task_id)

        execution_id = str(uuid4())
        started_at = datetime.now(timezone.utc).isoformat()

        await self.database.execute(
            """
            INSERT INTO task_executions (
                id,
                task_id,
                agent_name,
                status,
                started_at,
                completed_at,
                result,
                error
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                execution_id,
                task_id,
                agent_name,
                "in_progress",
                started_at,
                None,
                None,
                None,
            ),
        )

        return await self.get_execution(execution_id)

    async def get_execution(
        self,
        execution_id: str,
    ) -> dict:
        """Retrieve one execution record."""

        execution = await self.database.fetch_one(
            """
            SELECT *
            FROM task_executions
            WHERE id = ?
            """,
            (execution_id,),
        )

        if execution is None:
            raise KeyError(
                f"Execution '{execution_id}' not found."
            )

        return execution

    async def complete_execution(
        self,
        execution_id: str,
        result: str,
    ) -> dict:
        """Mark an execution as completed."""

        completed_at = datetime.now(timezone.utc).isoformat()

        await self.database.execute(
            """
            UPDATE task_executions
            SET status = 'completed',
                completed_at = ?,
                result = ?,
                error = NULL
            WHERE id = ?
            AND status = 'in_progress'
            """,
            (
                completed_at,
                result,
                execution_id,
            ),
        )

        execution = await self.get_execution(execution_id)

        if execution["status"] != "completed":
            raise ValueError(
                "Execution cannot be completed from its current status."
            )

        return execution

    async def fail_execution(
        self,
        execution_id: str,
        error: str,
    ) -> dict:
        """Mark an execution as failed."""

        completed_at = datetime.now(timezone.utc).isoformat()

        await self.database.execute(
            """
            UPDATE task_executions
            SET status = 'failed',
                completed_at = ?,
                error = ?,
                result = NULL
            WHERE id = ?
            AND status = 'in_progress'
            """,
            (
                completed_at,
                error,
                execution_id,
            ),
        )

        execution = await self.get_execution(execution_id)

        if execution["status"] != "failed":
            raise ValueError(
                "Execution cannot be failed from its current status."
            )

        return execution

    async def get_execution_history(
        self,
        task_id: str,
    ) -> list[dict]:
        """Retrieve all execution attempts for a task."""

        await self.get_task(task_id)

        return await self.database.fetch_all(
            """
            SELECT *
            FROM task_executions
            WHERE task_id = ?
            ORDER BY started_at ASC
            """,
            (task_id,),
        )

    async def update_status(
        self,
        task_id: str,
        status: str,
        result: str | None = None,
    ) -> Task:

        if status not in VALID_STATUSES:
            raise ValueError("Invalid task status.")

        await self.get_task(task_id)

        await self.database.execute(
            """
            UPDATE tasks
            SET status = ?, result = ?
            WHERE id = ?
            """,
            (status, result, task_id),
        )

        return await self.get_task(task_id)

    async def assign_task(
        self,
        task_id: str,
        agent_name: str,
    ) -> Task:

        if not agent_name.strip():
            raise ValueError("Agent name cannot be empty.")

        await self.get_task(task_id)

        await self.database.execute(
            """
            UPDATE tasks
            SET assigned_to = ?
            WHERE id = ?
            """,
            (agent_name, task_id),
        )

        return await self.get_task(task_id)

    async def recover_interrupted_tasks(self) -> int:
        """
        Recover tasks left in progress after an unexpected shutdown.
        """

        interrupted = await self.database.fetch_all(
            """
            SELECT id
            FROM tasks
            WHERE status = 'in_progress'
            """
        )

        if not interrupted:
            return 0

        completed_at = datetime.now(timezone.utc).isoformat()

        interruption_reason = (
            "Execution interrupted because ODYSSEUS stopped "
            "before the task could finish."
        )

        await self.database.execute(
            """
            UPDATE task_executions
            SET status = 'interrupted',
                completed_at = ?,
                error = ?,
                result = NULL
            WHERE status = 'in_progress'
            AND task_id IN (
                SELECT id
                FROM tasks
                WHERE status = 'in_progress'
            )
            """,
            (
                completed_at,
                interruption_reason,
            ),
        )

        await self.database.execute(
            """
            UPDATE tasks
            SET status = 'pending'
            WHERE status = 'in_progress'
            """
        )

        return len(interrupted)


    async def create_task_workspace(
        self,
        task_id: str,
        repository_path: str,
        worktree_root: str,
    ) -> Task:
        """Create and register a dedicated worktree for a pending task."""
        if self.git_manager is None:
            raise RuntimeError("Git worktree support is unavailable.")
        task = await self.get_task(task_id)
        if task.status != "pending":
            raise ValueError("A Git workspace can only be created for a pending task.")
        if task.git_status != "not_created":
            raise ValueError("Task already has a Git workspace lifecycle.")
        worktree_path = str(Path(worktree_root).expanduser().resolve() / task_id)
        Path(worktree_root).expanduser().mkdir(parents=True, exist_ok=True)
        metadata = self.git_manager.create_task_worktree(
            repository_path, worktree_path, task_id
        )
        try:
            return await self.set_git_metadata(
                task_id=task_id,
                repository_path=str(Path(repository_path).resolve()),
                worktree_path=metadata["worktree_path"],
                branch=metadata["branch"],
                base_commit=metadata["base_commit"],
                git_status="ready",
                original_branch=metadata["original_branch"],
            )
        except Exception:
            self.git_manager.rollback_new_task_worktree(
                repository_path, metadata["worktree_path"], task_id
            )
            raise
