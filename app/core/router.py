
import json
from dataclasses import dataclass

from app.agents.routing import ROUTING_SYSTEM_PROMPT
from app.models.llama_client import LlamaClient


VALID_AGENTS = {
    "jarvis",
    "developer",
    "researcher",
    "qa engineer",
    "project manager",
    "security reviewer",
}

VALID_PRIORITIES = {
    "low",
    "normal",
    "high",
    "critical",
}


@dataclass
class RoutingDecision:
    agent: str
    task_required: bool
    title: str
    description: str
    priority: str
    reason: str


class RequestRouter:
    """Uses the local model to classify incoming requests."""

    def __init__(self, model_client: LlamaClient):
        self.model_client = model_client

    async def route(self, user_message: str) -> RoutingDecision:

        if not user_message.strip():
            raise ValueError("Message cannot be empty.")

        response = await self.model_client.chat(
            messages=[
                {
                    "role": "system",
                    "content": ROUTING_SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": user_message,
                },
            ],
            temperature=0.1,
            max_tokens=400,
        )

        try:
            data = json.loads(response)

        except json.JSONDecodeError:
            raise ValueError(
                "The model returned invalid routing JSON."
            )

        if not isinstance(data, dict):
            raise ValueError(
                "The routing response must be a JSON object."
            )

        required_fields = {
            "agent",
            "task_required",
            "title",
            "description",
            "priority",
            "reason",
        }

        if not required_fields.issubset(data):
            raise ValueError(
                "The routing response is missing required fields."
            )

        agent = data["agent"]

        if not isinstance(agent, str):
            raise ValueError("Invalid agent name.")

        if agent.strip().lower() not in VALID_AGENTS:
            raise ValueError("The model selected an unknown agent.")

        task_required = data["task_required"]

        if not isinstance(task_required, bool):
            raise ValueError("Invalid task_required value.")

        title = data["title"]
        description = data["description"]
        priority = data["priority"]
        reason = data["reason"]

        if not all(
            isinstance(value, str)
            for value in (title, description, priority, reason)
        ):
            raise ValueError("Invalid routing field types.")

        if priority not in VALID_PRIORITIES:
            raise ValueError("Invalid task priority.")

        if task_required and (
            agent.strip().lower() == "jarvis"
            or not title.strip()
            or not description.strip()
        ):
            raise ValueError("Invalid specialist task decision.")

        return RoutingDecision(
            agent=agent.strip(),
            task_required=task_required,
            title=title.strip(),
            description=description.strip(),
            priority=priority,
            reason=reason.strip(),
        )
