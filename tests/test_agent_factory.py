import asyncio

from app.core.agent_manager import AgentManager
from app.agents.factory import AgentFactory
from app.database.database import Database
from app.models.llama_client import LlamaClient


async def main():
    database = Database()
    await database.initialize()

    manager = AgentManager(database)
    factory = AgentFactory(LlamaClient())

    print("===== CREATE AGENT =====")

    jarvis = factory.create("Jarvis")

    print(f"Created: {jarvis.name}")
    print(f"Role: {jarvis.role}")

    print("\n===== TEST UNKNOWN AGENT =====")

    try:
        factory.create("UnknownAgent")
    except ValueError as error:
        print(f"Correctly rejected: {error}")

    print("\n===== RESTORE REGISTERED AGENTS =====")

    loaded_agents = await factory.load_registered_agents(
        manager
    )

    for agent in loaded_agents:
        print(f"Loaded: {agent.name} - {agent.role}")

    print("\n===== VERIFY AGENT MANAGER =====")

    agent = manager.get("Jarvis")

    print(f"Retrieved: {agent.name}")
    print(f"Role: {agent.role}")

    print("\n===== TEST COMPLETE =====")


if __name__ == "__main__":
    asyncio.run(main())

