
import asyncio

from app.agents.jarvis import Jarvis
from app.models.llama_client import LlamaClient


async def main():
    model_client = LlamaClient()
    jarvis = Jarvis(model_client)

    print(f"\nAgent: {jarvis.name}")
    print(f"Role: {jarvis.role}")

    print("\n===== FIRST MESSAGE =====")

    response = await jarvis.run(
        "Introduce yourself and explain your responsibilities "
        "within the ODYSSEUS platform.",
        conversation_id="test-session",
    )

    print(response)

    print("\n===== SECOND MESSAGE =====")

    response = await jarvis.run(
        "What was your name and what platform are you part of?",
        conversation_id="test-session",
    )

    print(response)

    print("\n===== CONVERSATION HISTORY =====")
    print(f"Stored messages: {len(jarvis.conversations['test-session'])}")

    print("\n===== RESET TEST =====")

    jarvis.reset("test-session")

    print(
        "History after reset:",
        len(jarvis.conversations.get("test-session", [])),
    )


if __name__ == "__main__":
    asyncio.run(main())
