
import asyncio

from app.core.task_manager import TaskManager
from app.database.database import Database


async def main():
    database = Database()
    await database.initialize()

    manager = TaskManager(database)

    print("===== CREATE TASK =====")

    task = await manager.create_task(
        title="Build ODYSSEUS developer agent",
        description="Create the first software development specialist.",
        priority="high",
    )

    print(f"ID: {task.id}")
    print(f"Title: {task.title}")
    print(f"Priority: {task.priority}")
    print(f"Status: {task.status}")

    print("\n===== ASSIGN TASK =====")

    task = await manager.assign_task(
        task.id,
        "Developer",
    )

    print(f"Assigned to: {task.assigned_to}")

    print("\n===== UPDATE STATUS =====")

    task = await manager.update_status(
        task.id,
        "in_progress",
    )

    print(f"Status: {task.status}")

    print("\n===== COMPLETE TASK =====")

    task = await manager.update_status(
        task.id,
        "completed",
        result="Developer agent foundation created.",
    )

    print(f"Status: {task.status}")
    print(f"Result: {task.result}")

    print("\n===== VERIFY PERSISTENCE =====")

    # Create a fresh manager, simulating a restart.
    restarted_manager = TaskManager(database)

    recovered_task = await restarted_manager.get_task(task.id)

    print(f"Recovered task: {recovered_task.title}")
    print(f"Recovered status: {recovered_task.status}")

    print("\n===== LIST TASKS =====")

    tasks = await restarted_manager.list_tasks()

    print(f"Total stored tasks: {len(tasks)}")

    for item in tasks:
        print(item)


if __name__ == "__main__":
    asyncio.run(main())
