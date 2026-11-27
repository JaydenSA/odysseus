
import asyncio
import tempfile
from pathlib import Path

from app.database.database import Database
from app.core.task_manager import TaskManager


async def main():
    with tempfile.TemporaryDirectory() as temp_dir:

        database_path = Path(temp_dir) / "test_recovery.db"

        database = Database(database_path)
        await database.initialize()

        task_manager = TaskManager(database)

        print("===== CREATE TEST TASK =====")

        task = await task_manager.create_task(
            title="Interrupted Recovery Test",
            description="Verify recovery after unexpected shutdown.",
            priority="high",
            assigned_to="Developer",
        )

        print(f"Task ID: {task.id}")

        print("\n===== SIMULATE INTERRUPTED EXECUTION =====")

        claimed_task = await task_manager.claim_task(task.id)

        assert claimed_task is not None
        assert claimed_task.status == "in_progress"

        execution = await task_manager.start_execution(
            task_id=task.id,
            agent_name="Developer",
        )

        print(f"Execution ID: {execution['id']}")
        print(f"Initial status: {execution['status']}")

        assert execution["status"] == "in_progress"

        print("\n===== RECOVER INTERRUPTED TASKS =====")

        recovered_count = (
            await task_manager.recover_interrupted_tasks()
        )

        print(f"Recovered tasks: {recovered_count}")

        assert recovered_count == 1

        print("\n===== VERIFY TASK RECOVERY =====")

        recovered_task = await task_manager.get_task(task.id)

        print(f"Task status: {recovered_task.status}")
        print(f"Assigned agent: {recovered_task.assigned_to}")

        assert recovered_task.status == "pending"
        assert recovered_task.assigned_to == "Developer"

        print("\n===== VERIFY EXECUTION RECOVERY =====")

        recovered_execution = await task_manager.get_execution(
            execution["id"]
        )

        print(f"Execution status: {recovered_execution['status']}")
        print(f"Completed at: {recovered_execution['completed_at']}")
        print(f"Error: {recovered_execution['error']}")

        assert recovered_execution["status"] == "interrupted"
        assert recovered_execution["completed_at"] is not None
        assert recovered_execution["error"] is not None
        assert recovered_execution["result"] is None

        print("\n===== VERIFY EXECUTION HISTORY =====")

        history = await task_manager.get_execution_history(task.id)

        assert len(history) == 1
        assert history[0]["status"] == "interrupted"

        print(f"Total executions: {len(history)}")
        print("Execution history correctly preserved.")

        print("\n===== VERIFY SECOND RECOVERY IS SAFE =====")

        second_recovery = (
            await task_manager.recover_interrupted_tasks()
        )

        print(f"Additional recovered tasks: {second_recovery}")

        assert second_recovery == 0

        print("\n===== ALL RECOVERY TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())

