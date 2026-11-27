
import asyncio
import tempfile
from pathlib import Path

from app.core.orchestrator import Orchestrator
from app.core.task_manager import TaskManager
from app.database.database import Database


class FakeAgent:
    """Agent that waits until its execution is cancelled."""

    def __init__(self):
        self.name = "Developer"
        self.started = asyncio.Event()
        self.cancelled = False

    async def run(self, user_message, conversation_id=None):
        self.started.set()

        try:
            await asyncio.Event().wait()

        except asyncio.CancelledError:
            self.cancelled = True
            raise


class FakeAgentManager:
    """Provides the fake agent to the Orchestrator."""

    def __init__(self, agent):
        self.agent = agent

    def get(self, agent_name):
        if agent_name != self.agent.name:
            raise KeyError(agent_name)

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
            title="Test Running Task Cancellation",
            description="Test whether a running agent can be interrupted.",
        )

        await task_manager.assign_task(
            task_id=task.id,
            agent_name="Developer",
        )

        print(f"Task ID: {task.id}")

        print("\n===== START AGENT EXECUTION =====")

        execution_task = asyncio.create_task(
            orchestrator.execute_task(task.id)
        )

        await asyncio.wait_for(
            fake_agent.started.wait(),
            timeout=5,
        )

        print("Agent started successfully.")
        print("Agent is now waiting for cancellation.")

        print("\n===== CANCEL RUNNING TASK =====")

        cancelled_task = await orchestrator.cancel_task(
            task.id
        )

        print(f"Cancellation status: {cancelled_task.status}")

        result = await asyncio.wait_for(
            execution_task,
            timeout=5,
        )

        print(f"Execution result status: {result.status}")

        print("\n===== VERIFY CANCELLATION =====")

        history = await task_manager.get_execution_history(
            task.id
        )

        assert fake_agent.cancelled, (
            "The agent did not receive the cancellation signal."
        )

        assert result.status == "cancelled", (
            f"Expected cancelled, received {result.status}."
        )

        assert cancelled_task.status == "cancelled"

        assert history[-1]["status"] == "cancelled", (
            "Execution history was not marked as cancelled."
        )

        assert task.id not in orchestrator.active_executions, (
            "Active execution was not cleaned up."
        )

        print("Agent interruption: PASSED")
        print("Task status: PASSED")
        print("Execution history: PASSED")
        print("Active execution cleanup: PASSED")

        print("\n===== ALL ORCHESTRATOR CANCELLATION TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())
