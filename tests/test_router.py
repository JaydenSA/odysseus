
import asyncio

from app.core.router import RequestRouter
from app.models.llama_client import LlamaClient


async def main():
    router = RequestRouter(LlamaClient())

    test_messages = [
        "Fix a Python function that crashes with an IndexError.",
        "Research the differences between PostgreSQL and MongoDB.",
        "Create a test plan for my learning platform.",
        "Help me plan the development milestones for ODYSSEUS.",
        "Review the security risks of my API.",
        "What is the difference between a list and a tuple in Python?",
    ]

    for index, message in enumerate(test_messages, start=1):

        print(f"\n===== TEST {index} =====")
        print(f"Request: {message}")

        try:
            decision = await router.route(message)

            print(f"Agent: {decision.agent}")
            print(f"Task required: {decision.task_required}")
            print(f"Title: {decision.title}")
            print(f"Priority: {decision.priority}")
            print(f"Reason: {decision.reason}")

        except Exception as error:
            print(f"Routing failed: {error}")

    print("\n===== ROUTER TEST COMPLETE =====")


if __name__ == "__main__":
    asyncio.run(main())
