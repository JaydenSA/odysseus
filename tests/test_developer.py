
import asyncio

from app.agents.developer import Developer
from app.models.llama_client import LlamaClient


async def main():
    model_client = LlamaClient()

    developer = Developer(model_client)

    print("===== DEVELOPER AGENT TEST =====")

    print(f"Name: {developer.name}")
    print(f"Role: {developer.role}")

    print("\n===== TEST DEVELOPER RESPONSE =====")

    response = await developer.run(
        user_message=(
            "Explain how you would debug a Python "
            "function that raises an IndexError. "
            "Do not execute or modify anything."
        ),
        conversation_id="developer-test",
    )

    print("\nDeveloper response:")
    print(response)

    print("\n===== VERIFY CONVERSATION HISTORY =====")

    history = developer.conversations.get(
        "developer-test",
        [],
    )

    print(f"Stored messages: {len(history)}")

    print("\n===== TEST COMPLETE =====")


if __name__ == "__main__":
    asyncio.run(main())
