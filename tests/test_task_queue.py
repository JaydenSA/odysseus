
import asyncio
import tempfile
from pathlib import Path

from app.core.task_manager import TaskManager
from app.core.task_queue import TaskQueue
from app.database.database import Database


async def main():
    with tempfile.TemporaryDirectory() as temp_dir:
        database_path = Path(temp_dir) / "test_odysseus.db"

        database = Database(database_path)
        await database.initialize()

        task_manager = TaskManager(database)
        task_queue = TaskQueue(task_manager)

        print("===== CREATE TEST TASKS =====")

        priorities = [
            ("Normal task", "normal"),
            ("Low priority task", "low"),
            ("Critical task", "critical"),
            ("High priority task", "high"),
            ("Second critical task", "critical"),
        ]

        created_tasks = {}

        for title, priority in priorities:
            task = await task_manager.create_task(
                title=title,
                description=f"Testing {priority} priority.",
                priority=priority,
            )

            await task_manager.assign_task(
                task_id=task.id,
                agent_name="Developer",
            )

            created_tasks[title] = task

            print(f"Created: {title} ({priority})")

        print("\n===== TEST PRIORITY ORDER =====")

        queue = await task_queue.get_queue()

        for position, task in enumerate(queue, start=1):
            print(
                f"{position}. {task.title} "
                f"({task.priority})"
            )

        expected_order = [
            "Critical task",
            "Second critical task",
            "High priority task",
            "Normal task",
            "Low priority task",
        ]

        actual_order = [
            task.title
            for task in queue
        ]

        assert actual_order == expected_order, (
            f"Incorrect priority order: {actual_order}"
        )

        print("Priority ordering: PASSED")

        print("\n===== TEST NEXT TASK =====")

        next_task = await task_queue.get_next_task()

        assert next_task is not None
        assert next_task.title == "Critical task"

        print(f"Next task: {next_task.title}")
        print("Next task selection: PASSED")

        print("\n===== TEST QUEUE SIZE =====")

        queue_size = await task_queue.get_queue_size()

        assert queue_size == 5

        print(f"Queue size: {queue_size}")
        print("Queue size: PASSED")

        print("\n===== TEST EMPTY QUEUE =====")

        for task in created_tasks.values():
            await task_manager.update_status(
                task_id=task.id,
                status="completed",
            )

        empty_queue = await task_queue.get_queue()

        assert len(empty_queue) == 0

        print("Empty queue correctly detected.")

        print("\n===== ALL TASK QUEUE TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())
