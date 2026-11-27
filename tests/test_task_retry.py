
import asyncio
import tempfile
from pathlib import Path

from app.database.database import Database
from app.core.task_manager import TaskManager


async def fail_attempt(task_manager, task_id, attempt_number):
    claimed_task = await task_manager.claim_task(task_id)

    assert claimed_task is not None, (
        f"Attempt {attempt_number}: task could not be claimed."
    )

    execution = await task_manager.start_execution(
        task_id,
        "Developer",
    )

    await task_manager.fail_execution(
        execution["id"],
        f"Simulated failure for attempt {attempt_number}.",
    )

    await task_manager.update_status(
        task_id,
        "failed",
    )


async def main():
    with tempfile.TemporaryDirectory() as temp_dir:
        database_path = Path(temp_dir) / "test_retry.db"

        database = Database(database_path)
        await database.initialize()

        task_manager = TaskManager(database)

        print("===== CREATE TEST TASK =====")

        task = await task_manager.create_task(
            title="Test task retry system",
            description="Verify retry limits and execution history.",
            priority="high",
            assigned_to="Developer",
        )

        print(f"Task ID: {task.id}")

        print("\n===== TEST INITIAL FAILURE =====")

        await fail_attempt(task_manager, task.id, 1)

        retry_count = await task_manager.get_retry_count(task.id)

        assert retry_count == 1
        print(f"Execution attempts: {retry_count}")

        print("\n===== TEST THREE ALLOWED RETRIES =====")

        for attempt_number in range(2, 5):
            retried_task = await task_manager.retry_task(
                task.id,
                max_retries=3,
            )

            assert retried_task.status == "pending"

            print(
                f"Retry {attempt_number - 1} accepted. "
                f"Task status: {retried_task.status}"
            )

            await fail_attempt(
                task_manager,
                task.id,
                attempt_number,
            )

        print("\n===== TEST RETRY LIMIT =====")

        try:
            await task_manager.retry_task(
                task.id,
                max_retries=3,
            )
        except ValueError as error:
            print(f"Retry correctly rejected: {error}")
        else:
            raise AssertionError(
                "Retry should have been rejected after four total attempts."
            )

        print("\n===== VERIFY EXECUTION HISTORY =====")

        history = await task_manager.get_execution_history(task.id)

        assert len(history) == 4

        for index, execution in enumerate(history, start=1):
            print(
                f"Attempt {index}: "
                f"{execution['status']} | "
                f"{execution['agent_name']}"
            )

            assert execution["status"] == "failed"

        print(f"Total preserved executions: {len(history)}")

        print("\n===== TEST COMPLETED TASK CANNOT BE RETRIED =====")

        completed_task = await task_manager.create_task(
            title="Test completed task",
            description="Completed tasks must not be retried.",
        )

        await task_manager.claim_task(completed_task.id)

        execution = await task_manager.start_execution(
            completed_task.id,
            "Developer",
        )

        await task_manager.complete_execution(
            execution["id"],
            "Successfully completed.",
        )

        await task_manager.update_status(
            completed_task.id,
            "completed",
            "Successfully completed.",
        )

        try:
            await task_manager.retry_task(completed_task.id)
        except ValueError:
            print("Completed task correctly rejected.")
        else:
            raise AssertionError(
                "Completed task should not be retryable."
            )

        print("\n===== ALL RETRY TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())
