
import asyncio

from app.database.database import Database


async def main():
    database = Database()

    print("===== INITIALIZE DATABASE =====")

    await database.initialize()
    print(f"Database: {database.database_path}")
    print("Database initialized successfully.")

    print("\n===== INSERT TEST AGENT =====")

    await database.execute(
        """
        INSERT OR REPLACE INTO agents (name, role, created_at)
        VALUES (?, ?, ?)
        """,
        ("Jarvis", "Primary Assistant and Coordinator", "2026-11-17"),
    )

    agent = await database.fetch_one(
        "SELECT * FROM agents WHERE name = ?",
        ("Jarvis",),
    )

    print(agent)

    print("\n===== VERIFY PERSISTENCE =====")

    agents = await database.fetch_all(
        "SELECT * FROM agents"
    )

    print(f"Agents stored: {len(agents)}")


if __name__ == "__main__":
    asyncio.run(main())
