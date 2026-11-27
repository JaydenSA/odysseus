
from app.agents.jarvis import Jarvis
from app.agents.developer import Developer
from app.agents.specialists import Researcher, QAEngineer, ProjectManager, SecurityReviewer
from app.core.agent_manager import AgentManager
from app.models.llama_client import LlamaClient


class AgentFactory:
    """Creates and restores ODYSSEUS agent instances."""

    def __init__(self, model_client: LlamaClient):
        self.model_client = model_client

        # Available agent types.
        self.agent_types = {
            "jarvis": Jarvis,
            "developer": Developer,
            "researcher": Researcher,
            "qa engineer": QAEngineer,
            "project manager": ProjectManager,
            "security reviewer": SecurityReviewer,
        }

    def create(self, agent_name: str):
        """Create an agent instance by name."""

        key = agent_name.lower()

        if key not in self.agent_types:
            raise ValueError(
                f"Unknown agent type: {agent_name}"
            )

        agent_class = self.agent_types[key]

        return agent_class(self.model_client)

    async def load_registered_agents(
        self,
        agent_manager: AgentManager,
    ):
        """Restore registered agents from the database."""

        saved_agents = await agent_manager.list_agents()

        loaded_agents = []

        for saved_agent in saved_agents:
            name = saved_agent["name"]

            agent = self.create(name)

            # Restore the agent into the runtime registry.
            agent_manager.agents[name.lower()] = agent

            loaded_agents.append(agent)

        return loaded_agents
