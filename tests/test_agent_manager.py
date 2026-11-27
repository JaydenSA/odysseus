import asyncio

from app.agents.jarvis import Jarvis
from app.core.agent_manager import AgentManager
from app.database.database import Database
from app.models.llama_client import LlamaClient


async def main():
    database = Database()
    await database.initialize()

    manager = AgentManager(database)
    jarvis = Jarvis(LlamaClient())

    print("===== CHECK EXISTING AGENTS =====")

    existing_agents = await manager.list_agents()

    for item in existing_agents:
        print(f"Found: {item['name']} - {item['role']}")

    print("\n===== REGISTER AGENT =====")

    try:
        await manager.register(jarvis)
        print(f"Registered: {jarvis.name}")
    except ValueError:
        print("Jarvis already exists in the database.")

    print("\n===== GET AGENT =====")

    if "jarvis" not in manager.agents:
        manager.agents["jarvis"] = jarvis

    agent = manager.get("JARVIS")
    print(f"Retrieved: {agent.name}")

    print("\n===== CHECK DUPLICATE =====")

    try:
        await manager.register(jarvis)
    except ValueError as error:
        print(f"Duplicate prevented: {error}")

    print("\n===== LIST DATABASE AGENTS =====")

    agents = await manager.list_agents()

    for item in agents:
        print(item)

    print("\n===== VERIFY PERSISTENCE =====")

    restarted_manager = AgentManager(database)
    saved_agents = await restarted_manager.list_agents()

    for item in saved_agents:
        print(f"Recovered: {item['name']} - {item['role']}")

    print("\n===== TEST COMPLETE =====")


if __name__ == "__main__":
    asyncio.run(main())
