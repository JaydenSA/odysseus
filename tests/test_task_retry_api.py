
import asyncio
import tempfile

from pathlib import Path

import httpx

from fastapi import FastAPI

from app.api.tasks import router as tasks_router
from app.core.task_manager import TaskManager
from app.database.database import Database


async def create_failed_attempt(
    task_manager,
    task_id,
    attempt_number,
):
    claimed_task = await task_manager.claim_task(task_id)

    assert claimed_task is not None

    execution = await task_manager.start_execution(
        task_id,
        "Developer",
    )

    await task_manager.fail_execution(
        execution["id"],
        f"Simulated failure {attempt_number}.",
    )

    await task_manager.update_status(
        task_id,
        "failed",
    )


async def main():
    with tempfile.TemporaryDirectory() as temp_dir:

        database_path = Path(temp_dir) / "test_retry_api.db"

        database = Database(database_path)
        await database.initialize()

        task_manager = TaskManager(database)

        app = FastAPI()

        app.include_router(
            tasks_router,
            prefix="/api",
        )

        app.state.task_manager = task_manager

        transport = httpx.ASGITransport(app=app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:

            print("===== CREATE TEST TASK =====")

            task = await task_manager.create_task(
                title="API retry test",
                description="Test the retry API endpoint.",
                assigned_to="Developer",
            )

            print(f"Task ID: {task.id}")

            print("\n===== TEST INITIAL FAILURE =====")

            await create_failed_attempt(
                task_manager,
                task.id,
                1,
            )

            print("Task marked as failed.")

            print("\n===== TEST API RETRY =====")

            response = await client.post(
                f"/api/tasks/{task.id}/retry"
            )

            assert response.status_code == 200, (
                response.status_code,
                response.text,
            )

            response_data = response.json()

            assert response_data["task"]["status"] == "pending"

            print("HTTP status:", response.status_code)
            print("Task status:", response_data["task"]["status"])

            print("\n===== TEST RETRY LIMIT THROUGH API =====")

            for attempt_number in range(2, 5):

                await create_failed_attempt(
                    task_manager,
                    task.id,
                    attempt_number,
                )

                if attempt_number < 4:
                    response = await client.post(
                        f"/api/tasks/{task.id}/retry"
                    )

                    assert response.status_code == 200

                    print(
                        f"Retry {attempt_number - 1}: "
                        f"accepted"
                    )

            response = await client.post(
                f"/api/tasks/{task.id}/retry"
            )

            assert response.status_code == 400

            print("HTTP status:", response.status_code)
            print("Retry limit correctly enforced.")

            print("\n===== VERIFY EXECUTION HISTORY =====")

            history_response = await client.get(
                f"/api/tasks/{task.id}/executions"
            )

            assert history_response.status_code == 200

            history_data = history_response.json()

            assert history_data["total"] == 4

            print(
                "Preserved execution records:",
                history_data["total"],
            )

            print("\n===== TEST COMPLETED TASK =====")

            completed_task = await task_manager.create_task(
                title="Completed task test",
                description="This task must not be retryable.",
            )

            await task_manager.update_status(
                completed_task.id,
                "completed",
                "Successfully completed.",
            )

            response = await client.post(
                f"/api/tasks/{completed_task.id}/retry"
            )

            assert response.status_code == 400

            print("Completed task correctly rejected.")

            print("\n===== TEST MISSING TASK =====")

            response = await client.post(
                "/api/tasks/non-existent-task/retry"
            )

            assert response.status_code == 404

            print("Missing task correctly returned HTTP 404.")

        print("\n===== ALL RETRY API TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())
