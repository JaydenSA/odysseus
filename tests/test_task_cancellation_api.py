
import asyncio
import tempfile
from pathlib import Path

import httpx
from fastapi import FastAPI

from app.api.tasks import router as tasks_router
from app.core.orchestrator import Orchestrator
from app.core.task_manager import TaskManager
from app.database.database import Database


class FakeAgentManager:
    def get(self, agent_name):
        raise KeyError(agent_name)


async def main():
    with tempfile.TemporaryDirectory() as temp_dir:
        database_path = Path(temp_dir) / "test_odysseus.db"

        database = Database(database_path)
        await database.initialize()

        task_manager = TaskManager(database)

        orchestrator = Orchestrator(
            agent_manager=FakeAgentManager(),
            task_manager=task_manager,
            request_router=None,
        )

        app = FastAPI()
        app.include_router(tasks_router, prefix="/api")

        app.state.orchestrator = orchestrator
        app.state.task_manager = task_manager

        transport = httpx.ASGITransport(app=app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:

            print("===== TEST PENDING TASK CANCELLATION =====")

            task = await task_manager.create_task(
                title="API Cancellation Test",
                description="Test cancellation through the HTTP API.",
            )

            response = await client.post(
                f"/api/tasks/{task.id}/cancel"
            )

            print(f"HTTP status: {response.status_code}")

            data = response.json()

            assert response.status_code == 200
            assert data["task"]["status"] == "cancelled"
            assert data["message"] == "Task successfully cancelled."

            print("Pending task successfully cancelled.")

            print("\n===== TEST MISSING TASK =====")

            response = await client.post(
                "/api/tasks/nonexistent-task-id/cancel"
            )

            print(f"HTTP status: {response.status_code}")

            assert response.status_code == 404

            print("Missing task correctly returned HTTP 404.")

            print("\n===== TEST COMPLETED TASK =====")

            completed_task = await task_manager.create_task(
                title="Completed Task Test",
                description="This task must not be cancelled.",
            )

            await task_manager.update_status(
                task_id=completed_task.id,
                status="completed",
                result="Test completed.",
            )

            response = await client.post(
                f"/api/tasks/{completed_task.id}/cancel"
            )

            print(f"HTTP status: {response.status_code}")

            assert response.status_code == 400

            unchanged_task = await task_manager.get_task(
                completed_task.id
            )

            assert unchanged_task.status == "completed"

            print("Completed task correctly protected.")

            print("\n===== VERIFY EXECUTION HISTORY =====")

            history = await task_manager.get_execution_history(
                task.id
            )

            assert len(history) == 0

            print("Pending task has no execution history, as expected.")

        print("\n===== ALL TASK CANCELLATION API TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())
