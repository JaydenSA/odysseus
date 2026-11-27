
import asyncio

from app.models.llama_client import LlamaClient


class BaseAgent:
    """Shared foundation for all ODYSSEUS agents."""

    def __init__(
        self,
        name: str,
        role: str,
        system_prompt: str,
        model_client: LlamaClient,
        max_history: int = 20,
        max_tokens: int = 800,
        temperature: float = 0.7,
    ):
        self.name = name
        self.role = role
        self.system_prompt = system_prompt
        self.model_client = model_client

        self.max_history = max_history
        self.max_tokens = max_tokens
        self.temperature = temperature

        self.conversations: dict[str, list[dict]] = {}

    async def run(
        self,
        user_message: str,
        conversation_id: str = "default",
    ) -> str:
        if not user_message.strip():
            raise ValueError("The user message cannot be empty.")

        history = self.conversations.setdefault(
            conversation_id, []
        )

        history.append({
            "role": "user",
            "content": user_message,
        })

        history[:] = history[-self.max_history:]

        messages = [
            {
                "role": "system",
                "content": self.system_prompt,
            },
            *history,
        ]

        try:
            response = await self.model_client.chat(
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )

        except asyncio.CancelledError:
            if history and history[-1]["role"] == "user":
                history.pop()
            raise

        except Exception:
            if history and history[-1]["role"] == "user":
                history.pop()
            raise

        history.append({
            "role": "assistant",
            "content": response,
        })

        return response

    async def run_with_history(
        self,
        user_message: str,
        history: list[dict],
    ) -> str:
        """Generate a response using externally stored conversation history."""

        if not user_message.strip():
            raise ValueError("The user message cannot be empty.")

        messages = [
            {
                "role": "system",
                "content": self.system_prompt,
            },
            *history,
            {
                "role": "user",
                "content": user_message,
            },
        ]

        return await self.model_client.chat(
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )

    def reset(self, conversation_id: str = "default") -> None:
        self.conversations.pop(conversation_id, None)
