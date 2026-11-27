
import asyncio

from app.agents.factory import AgentFactory
from app.core.agent_manager import AgentManager
from app.core.orchestrator import Orchestrator
from app.core.router import RequestRouter
from app.core.task_manager import TaskManager
from app.database.database import Database
from app.models.llama_client import LlamaClient


async def main():
    database = Database()
    await database.initialize()

    agent_manager = AgentManager(database)
    task_manager = TaskManager(database)

    model_client = LlamaClient()
    factory = AgentFactory(model_client)

    # Restore registered agents without creating duplicates.
    await factory.load_registered_agents(agent_manager)

    request_router = RequestRouter(model_client)

    orchestrator = Orchestrator(
        agent_manager=agent_manager,
        task_manager=task_manager,
        request_router=request_router,
    )

    print("===== TEST TASK CREATION =====")

    result = await orchestrator.create_task(
        title="Test Orchestrator",
        description="Verify task creation and tracking.",
        priority="normal",
    )

    print(f"Status: {result['status']}")
    print(f"Task ID: {result['task'].id}")

    print("\n===== TEST AVAILABLE AGENT =====")

    result = await orchestrator.create_task(
        title="Jarvis Assignment Test",
        description="Test assignment to the loaded Jarvis agent.",
        assigned_to="Jarvis",
    )

    print(f"Status: {result['status']}")
    print(f"Assigned to: {result['task'].assigned_to}")

    print("\n===== TEST UNAVAILABLE AGENT =====")

    result = await orchestrator.create_task(
        title="Researcher Assignment Test",
        description="Test assignment to an unavailable agent.",
        assigned_to="Researcher",
    )

    print(f"Status: {result['status']}")
    print(f"Requested agent: {result['requested_agent']}")
    print(f"Actual assignment: {result['task'].assigned_to}")

    print("\n===== TEST TASK RETRIEVAL =====")

    tasks = await orchestrator.list_tasks()

    print(f"Total tasks: {len(tasks)}")

    print("\n===== TEST COMPLETE =====")


if __name__ == "__main__":
    asyncio.run(main())
