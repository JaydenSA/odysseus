
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.task_manager import TaskManager, Task


class TaskQueue:
    """Manages pending tasks and their execution priority."""

    PRIORITY_ORDER = {
        "critical": 1,
        "high": 2,
        "normal": 3,
        "low": 4,
    }

    def __init__(self, task_manager: TaskManager):
        self.task_manager = task_manager

    def _priority_rank(self, priority: str) -> int:
        """Return the numerical priority of a task."""

        return self.PRIORITY_ORDER.get(
            priority.lower(),
            5,
        )

    async def get_queue(self) -> list[Task]:
        """Return all eligible pending tasks in priority order."""

        tasks = await self.task_manager.list_tasks()

        pending_tasks = [
            task
            for task in tasks
            if task.status == "pending"
            and task.assigned_to is not None
        ]

        return sorted(
            pending_tasks,
            key=lambda task: (
                self._priority_rank(task.priority),
                task.created_at,
                task.id,
            ),
        )

    async def get_next_task(self) -> Task | None:
        """Return the highest-priority eligible task."""

        queue = await self.get_queue()

        if not queue:
            return None

        return queue[0]

    async def get_queue_size(self) -> int:
        """Return the number of eligible pending tasks."""

        queue = await self.get_queue()

        return len(queue)
