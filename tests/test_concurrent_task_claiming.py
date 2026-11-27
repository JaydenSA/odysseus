
import asyncio
import tempfile
from pathlib import Path

from app.core.orchestrator import Orchestrator
from app.core.task_manager import TaskManager
from app.database.database import Database


class FakeAgent:
    def __init__(self):
        self.name = "Jarvis"
        self.call_count = 0

    async def run(
        self,
        user_message: str,
        conversation_id: str,
    ) -> str:
        self.call_count += 1

        await asyncio.sleep(0.1)

        return "Task completed successfully."


class FakeAgentManager:
    def __init__(self, agent):
        self.agent = agent

    def get(self, name):
        if name != self.agent.name:
            raise KeyError(name)

        return self.agent


async def main():
    with tempfile.TemporaryDirectory() as temp_dir:
        database_path = Path(temp_dir) / "test_odysseus.db"

        database = Database(database_path)
        await database.initialize()

        task_manager = TaskManager(database)

        fake_agent = FakeAgent()
        agent_manager = FakeAgentManager(fake_agent)

        orchestrator = Orchestrator(
            agent_manager=agent_manager,
            task_manager=task_manager,
            request_router=None,
        )

        print("===== CREATE TEST TASK =====")

        task = await task_manager.create_task(
            title="Concurrent Claim Test",
            description="Verify that only one worker executes this task.",
        )

        task = await task_manager.assign_task(
            task_id=task.id,
            agent_name="Jarvis",
        )

        print(f"Task ID: {task.id}")

        print("\n===== TEST SIMULTANEOUS EXECUTION =====")

        results = await asyncio.gather(
            orchestrator.execute_next_task(),
            orchestrator.execute_next_task(),
            return_exceptions=True,
        )

        errors = [
            result
            for result in results
            if isinstance(result, Exception)
        ]

        assert not errors, f"Unexpected errors: {errors}"

        print("No unexpected execution errors: PASSED")

        print("\n===== VERIFY SINGLE EXECUTION =====")

        assert fake_agent.call_count == 1

        print(
            f"Agent execution count: {fake_agent.call_count}"
        )

        print("Task executed exactly once: PASSED")

        print("\n===== VERIFY FINAL TASK STATUS =====")

        final_task = await task_manager.get_task(task.id)

        assert final_task.status == "completed"

        print(f"Final status: {final_task.status}")
        print("Final task status: PASSED")

        print("\n===== VERIFY EXECUTION HISTORY =====")

        history = await task_manager.get_execution_history(
            task.id
        )

        assert len(history) == 1

        print(f"Execution records: {len(history)}")
        print("Single execution record: PASSED")

        print("\n===== ALL CONCURRENT CLAIM TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())
