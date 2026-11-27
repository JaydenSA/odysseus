
import asyncio

from app.models.llama_client import LlamaClient


async def main():
    client = LlamaClient()

    response = await client.chat([
        {
            "role": "system",
            "content": "You are a helpful assistant.",
        },
        {
            "role": "user",
            "content": "Introduce yourself as the AI engine powering ODYSSEUS.",
        },
    ])

    print("\nMODEL RESPONSE:")
    print(response)


if __name__ == "__main__":
    asyncio.run(main())
