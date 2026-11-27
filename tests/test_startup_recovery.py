
import asyncio
import tempfile
from pathlib import Path

from app.database.database import Database
from app.core.task_manager import TaskManager


async def main():
    with tempfile.TemporaryDirectory() as temp_dir:

        database_path = Path(temp_dir) / "startup_recovery.db"

        print("===== FIRST APPLICATION INSTANCE =====")

        first_database = Database(database_path)
        await first_database.initialize()

        first_task_manager = TaskManager(first_database)

        task = await first_task_manager.create_task(
            title="Startup Recovery Test",
            description="Verify recovery after application restart.",
            priority="high",
            assigned_to="Developer",
        )

        print(f"Task created: {task.id}")

        claimed_task = await first_task_manager.claim_task(
            task.id
        )

        assert claimed_task is not None
        assert claimed_task.status == "in_progress"

        execution = await first_task_manager.start_execution(
            task_id=task.id,
            agent_name="Developer",
        )

        print(f"Execution created: {execution['id']}")
        print(f"Task status before restart: {claimed_task.status}")
        print(f"Execution status before restart: {execution['status']}")

        assert execution["status"] == "in_progress"

        print("\n===== SIMULATE APPLICATION RESTART =====")

        del first_task_manager
        del first_database

        second_database = Database(database_path)
        await second_database.initialize()

        second_task_manager = TaskManager(second_database)

        print("New database instance initialized.")
        print("Running startup recovery...")

        recovered_count = (
            await second_task_manager.recover_interrupted_tasks()
        )

        print(f"Recovered tasks: {recovered_count}")

        assert recovered_count == 1

        print("\n===== VERIFY RECOVERED TASK =====")

        recovered_task = await second_task_manager.get_task(
            task.id
        )

        print(f"Task status: {recovered_task.status}")
        print(f"Assigned agent: {recovered_task.assigned_to}")

        assert recovered_task.status == "pending"
        assert recovered_task.assigned_to == "Developer"

        print("\n===== VERIFY RECOVERED EXECUTION =====")

        recovered_execution = await second_task_manager.get_execution(
            execution["id"]
        )

        print(f"Execution status: {recovered_execution['status']}")
        print(f"Completed at: {recovered_execution['completed_at']}")
        print(f"Error: {recovered_execution['error']}")

        assert recovered_execution["status"] == "interrupted"
        assert recovered_execution["completed_at"] is not None
        assert recovered_execution["error"] is not None

        print("\n===== VERIFY PERSISTENCE =====")

        history = await second_task_manager.get_execution_history(
            task.id
        )

        assert len(history) == 1
        assert history[0]["id"] == execution["id"]
        assert history[0]["status"] == "interrupted"

        print(f"Execution records preserved: {len(history)}")

        print("\n===== VERIFY RECOVERY IS IDEMPOTENT =====")

        second_recovery = (
            await second_task_manager.recover_interrupted_tasks()
        )

        print(f"Additional recovered tasks: {second_recovery}")

        assert second_recovery == 0

        print("\n===== ALL STARTUP RECOVERY TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())
