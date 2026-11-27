
import asyncio
import tempfile
from pathlib import Path

from app.database.database import Database
from app.core.task_manager import TaskManager


async def main():
    with tempfile.TemporaryDirectory() as temp_dir:

        database_path = Path(temp_dir) / "test_odysseus.db"

        database = Database(database_path)
        await database.initialize()

        task_manager = TaskManager(database)

        print("===== CREATE TEST TASK =====")

        task = await task_manager.create_task(
            title="Execution History Test",
            description="Verify execution history tracking.",
            priority="high",
            assigned_to="Developer",
        )

        print(f"Task ID: {task.id}")

        print("\n===== TEST SUCCESSFUL EXECUTION =====")

        first_execution = await task_manager.start_execution(
            task_id=task.id,
            agent_name="Developer",
        )

        print(f"Execution ID: {first_execution['id']}")
        print(f"Initial status: {first_execution['status']}")

        completed = await task_manager.complete_execution(
            execution_id=first_execution["id"],
            result="Execution completed successfully.",
        )

        print(f"Final status: {completed['status']}")
        print(f"Result: {completed['result']}")

        assert completed["status"] == "completed"
        assert completed["completed_at"] is not None

        print("\n===== TEST FAILED EXECUTION =====")

        second_execution = await task_manager.start_execution(
            task_id=task.id,
            agent_name="Developer",
        )

        print(f"Execution ID: {second_execution['id']}")

        failed = await task_manager.fail_execution(
            execution_id=second_execution["id"],
            error="Simulated execution failure.",
        )

        print(f"Final status: {failed['status']}")
        print(f"Error: {failed['error']}")

        assert failed["status"] == "failed"
        assert failed["completed_at"] is not None

        print("\n===== VERIFY SEPARATE EXECUTION RECORDS =====")

        history = await task_manager.get_execution_history(
            task.id
        )

        print(f"Total executions: {len(history)}")

        for execution in history:
            print(
                f"{execution['id']} | "
                f"{execution['status']} | "
                f"{execution['agent_name']}"
            )

        assert len(history) == 2
        assert history[0]["id"] != history[1]["id"]
        assert history[0]["status"] == "completed"
        assert history[1]["status"] == "failed"

        print("\n===== ALL EXECUTION HISTORY TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())
