from app.agents.base import BaseAgent
from app.database.database import Database


class AgentManager:
    """Persistent registry for ODYSSEUS agents."""

    def __init__(self, database: Database):
        self.database = database
        self.agents: dict[str, BaseAgent] = {}

    async def register(self, agent: BaseAgent) -> None:
        key = agent.name.lower()

        if key in self.agents:
            raise ValueError(
                f"Agent '{agent.name}' is already registered."
            )

        existing = await self.database.fetch_one(
            "SELECT name FROM agents WHERE name = ? COLLATE NOCASE",
            (agent.name,),
        )

        if existing:
            raise ValueError(
                f"Agent '{agent.name}' is already registered."
            )

        await self.database.execute(
            """
            INSERT INTO agents (name, role, created_at)
            VALUES (?, ?, ?)
            """,
            (
                agent.name,
                agent.role,
                __import__("datetime").datetime.now(
                    __import__("datetime").timezone.utc
                ).isoformat(),
            ),
        )

        self.agents[key] = agent

    def get(self, name: str) -> BaseAgent:
        key = name.lower()

        if key not in self.agents:
            raise KeyError(
                f"Agent '{name}' is not currently loaded."
            )

        return self.agents[key]

    async def list_agents(self) -> list[dict]:
        return await self.database.fetch_all(
            "SELECT name, role, created_at FROM agents ORDER BY name"
        )

    def remove(self, name: str) -> None:
        key = name.lower()

        if key not in self.agents:
            raise KeyError(
                f"Agent '{name}' is not currently loaded."
            )

        del self.agents[key]

    async def unregister(self, name: str) -> None:
        existing = await self.database.fetch_one(
            "SELECT name FROM agents WHERE name = ? COLLATE NOCASE",
            (name,),
        )

        if existing is None:
            raise KeyError(
                f"Agent '{name}' was not found."
            )

        await self.database.execute(
            "DELETE FROM agents WHERE name = ? COLLATE NOCASE",
            (name,),
        )

        self.agents.pop(name.lower(), None)
