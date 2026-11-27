import asyncio

from app.core.conversation_manager import ConversationManager
from app.database.database import Database


async def main():
    database = Database()
    await database.initialize()

    manager = ConversationManager(database)

    conversation_id = "test-conversation-001"

    print("===== SAVE MESSAGES =====")

    await manager.save_message(
        conversation_id,
        "Jarvis",
        "user",
        "Hello Jarvis!",
    )

    await manager.save_message(
        conversation_id,
        "Jarvis",
        "assistant",
        "Hello! How can I help?",
    )

    await manager.save_message(
        conversation_id,
        "Jarvis",
        "user",
        "What is your name?",
    )

    print("Saved 3 messages.")

    print("\n===== RETRIEVE HISTORY =====")

    history = await manager.get_history(
        conversation_id,
        "Jarvis",
    )

    for message in history:
        print(f"{message['role']}: {message['content']}")

    print("\n===== VERIFY ORDER =====")

    assert history[0]["role"] == "user"
    assert history[1]["role"] == "assistant"
    assert history[2]["content"] == "What is your name?"

    print("Message order is correct.")

    print("\n===== VERIFY CONVERSATION ISOLATION =====")

    other_history = await manager.get_history(
        "different-conversation",
        "Jarvis",
    )

    assert len(other_history) == 0

    print("Conversations are isolated.")

    print("\n===== CLEAR HISTORY =====")

    await manager.clear_history(
        conversation_id,
        "Jarvis",
    )

    remaining = await manager.get_history(
        conversation_id,
        "Jarvis",
    )

    assert len(remaining) == 0

    print("Conversation history cleared.")

    print("\n===== TEST COMPLETE =====")


if __name__ == "__main__":
    asyncio.run(main())
