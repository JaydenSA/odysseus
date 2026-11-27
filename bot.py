import os
from uuid import uuid4

import aiohttp
import discord
from dotenv import load_dotenv

from app.database.database import Database
from app.discord.commands import parse_ask_command


load_dotenv()

TOKEN = os.getenv("DISCORD_BOT_TOKEN")

ODYSSEUS_API = "http://127.0.0.1:8000/api"
ODYSSEUS_HEALTH = "http://127.0.0.1:8000"

SPECIALIST_AGENTS = {
    "researcher": "Researcher",
    "qa engineer": "QA Engineer",
    "project manager": "Project Manager",
    "security reviewer": "Security Reviewer",
}

intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)

database = Database()

ALLOWED_MENTIONS = discord.AllowedMentions.none()


@client.event
async def on_ready():
    await database.initialize()

    print(f"Connected as {client.user}")
    print("ODYSSEUS Discord integration is online!")
    print(f"Using ODYSSEUS API: {ODYSSEUS_API}")
    print("Persistent Discord conversations enabled.")


async def send_long_message(channel, content):
    for i in range(0, len(content), 1900):
        await channel.send(
            content[i:i + 1900],
            allowed_mentions=ALLOWED_MENTIONS,
        )


async def get_api_json(session, url):
    async with session.get(url) as response:
        if response.status != 200:
            return None

        return await response.json()


async def handle_help(message):
    help_text = """
**ODYSSEUS — Jarvis Commands**

**General**
`!help` — Show available commands.
`!new` — Start a new conversation.
`!history` — Show your current conversation details.
`!reset` — Clear your current conversation.
`!status` — Check ODYSSEUS and model availability.

**Specialists**
`!ask QA Engineer <question>` — Ask the QA Engineer.
`!ask Researcher <question>` — Ask the Researcher.
`!ask Project Manager <question>` — Ask the Project Manager.
`!ask Security Reviewer <question>` — Ask the Security Reviewer.
`!review-all <question>` — Run all four specialist reviews and get Jarvis's synthesis.

**Development**
`!dev <task>` — Create a Developer task.
`!tasks` — List recent tasks.
`!task <id>` — Show task details.
`!review <id>` — Show a task diff awaiting review.
`!approve <id>` — Approve and integrate a task (approver allowlist required).
`!reject <id>` — Reject a task but keep its worktree (approver allowlist required).

You can also send a normal message to chat with Jarvis.
"""

    await message.channel.send(
        help_text,
        allowed_mentions=ALLOWED_MENTIONS,
    )


async def handle_new(message, discord_user_id):
    new_conversation_id = str(uuid4())

    await database.set_discord_conversation_id(
        discord_user_id,
        new_conversation_id,
    )

    await message.channel.send(
        "Started a new conversation with Jarvis! 🧠\n"
        "Your previous conversation is still saved.",
        allowed_mentions=ALLOWED_MENTIONS,
    )


async def handle_history(message, discord_user_id):
    conversation_id = (
        await database.get_discord_conversation_id(
            discord_user_id
        )
    )

    if not conversation_id:
        await message.channel.send(
            "You don't have an active conversation yet. "
            "Send me a message to start one.",
            allowed_mentions=ALLOWED_MENTIONS,
        )
        return

    timeout = aiohttp.ClientTimeout(total=15)

    async with aiohttp.ClientSession(timeout=timeout) as session:
        conversation = await get_api_json(
            session,
            f"{ODYSSEUS_API}/conversations/{conversation_id}",
        )

    if conversation is None:
        await database.delete_discord_conversation_mapping(
            discord_user_id
        )

        await message.channel.send(
            "Your previous conversation could not be found. "
            "Send me a message to start a new one.",
            allowed_mentions=ALLOWED_MENTIONS,
        )
        return

    await message.channel.send(
        f"**Your Jarvis Conversation**\n"
        f"Messages: {conversation['message_count']}\n"
        f"Created: {conversation['created_at']}\n"
        f"Last updated: {conversation['updated_at']}\n"
        f"Conversation ID: `{conversation_id}`",
        allowed_mentions=ALLOWED_MENTIONS,
    )


async def handle_reset(message, discord_user_id):
    conversation_id = (
        await database.get_discord_conversation_id(
            discord_user_id
        )
    )

    if not conversation_id:
        await message.channel.send(
            "You don't have an active conversation to reset.",
            allowed_mentions=ALLOWED_MENTIONS,
        )
        return

    timeout = aiohttp.ClientTimeout(total=30)

    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.delete(
            f"{ODYSSEUS_API}/conversations/"
            f"{conversation_id}/messages"
        ) as response:

            if response.status == 404:
                await database.delete_discord_conversation_mapping(
                    discord_user_id
                )

                await message.channel.send(
                    "Your previous conversation no longer exists. "
                    "Send me a message to start a new one.",
                    allowed_mentions=ALLOWED_MENTIONS,
                )
                return

            if response.status != 200:
                raise RuntimeError(
                    f"Conversation reset failed: {response.status}"
                )

    await message.channel.send(
        "Your conversation with Jarvis has been reset. 🧹",
        allowed_mentions=ALLOWED_MENTIONS,
    )


async def handle_status(message):
    timeout = aiohttp.ClientTimeout(total=10)

    async with aiohttp.ClientSession(timeout=timeout) as session:
        backend = None
        model = None

        try:
            backend = await get_api_json(
                session,
                f"{ODYSSEUS_HEALTH}/health",
            )
        except (aiohttp.ClientError, TimeoutError):
            pass

        try:
            model = await get_api_json(
                session,
                f"{ODYSSEUS_HEALTH}/health/model",
            )
        except (aiohttp.ClientError, TimeoutError):
            pass

    backend_status = (
        "Online" if backend and backend.get("status") == "healthy"
        else "Offline"
    )

    model_status = (
        "Online" if model and model.get("status") == "online"
        else "Offline"
    )

    await message.channel.send(
        "**ODYSSEUS System Status**\n"
        f"Backend: {backend_status}\n"
        f"Local AI model: {model_status}",
        allowed_mentions=ALLOWED_MENTIONS,
    )


def format_specialist_review(data):
    review_id = data.get("review_id", "unknown")
    specialists = data.get("specialists", {})
    synthesis = data.get("synthesis", "")

    sections = [
        f"**ODYSSEUS Specialist Review**",
        f"Review ID: `{review_id}`",
    ]

    for name, result in specialists.items():
        status = result.get("status", "unknown")

        sections.append(f"\n**{name} — {status.capitalize()}**")

        if status == "completed":
            findings = result.get("findings", "")
            sections.append(str(findings) or "No findings returned.")
        else:
            error = (
                result.get("error")
                or result.get("error_type")
                or "No error details returned. Check backend logs."
            )
            sections.append(f"Error: {error}")

    sections.append("\n**Jarvis — Synthesis**")
    sections.append(str(synthesis) or "No synthesis returned.")

    return "\n".join(sections)


async def handle_specialist_command(message, content):
    parts = content.split(maxsplit=1)
    command = parts[0].casefold()

    if command == "!ask":
        try:
            agent_name, question = parse_ask_command(
                content,
                SPECIALIST_AGENTS,
            )
        except ValueError as error:
            await message.channel.send(
                str(error),
                allowed_mentions=ALLOWED_MENTIONS,
            )
            return

        selected_agents = [agent_name]
        heading = f"Requesting analysis from **{agent_name}**..."

    else:
        question = parts[1].strip() if len(parts) > 1 else ""

        if not question:
            await message.channel.send(
                "Usage: `!review-all describe what you want reviewed`",
                allowed_mentions=ALLOWED_MENTIONS,
            )
            return

        selected_agents = None
        heading = "Running all four specialist reviews..."

    await message.channel.send(
        heading,
        allowed_mentions=ALLOWED_MENTIONS,
    )

    timeout = aiohttp.ClientTimeout(total=600)
    payload = {"message": question}

    if selected_agents is not None:
        payload["agents"] = selected_agents

    async with message.channel.typing():
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                f"{ODYSSEUS_API}/agents/review",
                json=payload,
            ) as response:
                data = await response.json(content_type=None)

                if response.status != 200:
                    detail = (
                        data.get("detail", "Unknown API error")
                        if isinstance(data, dict)
                        else str(data)
                    )
                    await message.channel.send(
                        f"Specialist review failed: {detail}",
                        allowed_mentions=ALLOWED_MENTIONS,
                    )
                    return

    result = format_specialist_review(data)
    await send_long_message(message.channel, result)


async def handle_workflow_command(message, content):
    parts = content.split(maxsplit=1)
    command = parts[0].lower()
    argument = parts[1].strip() if len(parts) > 1 else ""
    timeout = aiohttp.ClientTimeout(total=45)

    async with aiohttp.ClientSession(timeout=timeout) as session:

        if command == "!dev":
            if len(argument) < 5:
                await message.channel.send(
                    "Usage: `!dev describe the development task`"
                )
                return

            title = argument[:180]
            repository = os.getenv("ODYSSEUS_DEFAULT_REPOSITORY")

            async with session.post(
                f"{ODYSSEUS_API}/tasks",
                json={
                    "title": title,
                    "description": argument,
                    "priority": "normal",
                    "assigned_to": "Developer",
                    "repository_path": repository,
                },
            ) as response:

                data = await response.json()

                if response.status != 200:
                    await message.channel.send(
                        f"Task creation failed: "
                        f"{data.get('detail', response.status)}"
                    )
                    return

            task_id = data["task"]["id"]

            await message.channel.send(
                f"Created Developer task `{task_id}`. "
                + (
                    "A Git worktree is ready."
                    if repository
                    else
                    "No default repository is configured; "
                    "this task will be analysis-only."
                )
            )
            return

        if command == "!tasks":
            async with session.get(
                f"{ODYSSEUS_API}/tasks"
            ) as response:

                data = await response.json()

                if response.status != 200:
                    await message.channel.send(
                        "Could not retrieve tasks."
                    )
                    return

            tasks = data.get("tasks", [])[:10]

            if not tasks:
                await message.channel.send("No tasks found.")
                return

            lines = [
                f"`{t['id'][:8]}` **{t['title'][:70]}** — "
                f"{t['status']} / {t.get('git_status', 'not_created')}"
                for t in tasks
            ]

            await send_long_message(
                message.channel,
                "\n".join(lines),
            )
            return

        if not argument:
            await message.channel.send(
                f"Usage: `{command} TASK_ID`"
            )
            return

        if command == "!task":
            async with session.get(
                f"{ODYSSEUS_API}/tasks/{argument}"
            ) as response:

                data = await response.json()

                if response.status != 200:
                    await message.channel.send("Task not found.")
                    return

            await send_long_message(
                message.channel,
                f"**{data['title']}**\n"
                f"ID: `{data['id']}`\n"
                f"Status: {data['status']}\n"
                f"Git: {data.get('git_status')}\n"
                f"Branch: `{data.get('git_branch')}`\n\n"
                f"{data['description']}",
            )
            return

        if command in {"!approve", "!reject"}:
            allowed = {
                item.strip()
                for item in os.getenv(
                    "ODYSSEUS_DISCORD_APPROVER_IDS", ""
                ).split(",")
                if item.strip()
            }

            if str(message.author.id) not in allowed:
                await message.channel.send(
                    "You are not authorised to approve or reject "
                    "development tasks."
                )
                return

            endpoint = (
                "approve" if command == "!approve" else "reject"
            )

            async with session.post(
                f"{ODYSSEUS_API}/tasks/{argument}/{endpoint}"
            ) as response:

                data = await response.json()

                if response.status != 200:
                    await message.channel.send(
                        f"Action failed: "
                        f"{data.get('detail', response.status)}"
                    )
                    return

            await message.channel.send(
                "Task integrated into the original repository."
                if command == "!approve"
                else
                "Task rejected. Its worktree and branch have been retained."
            )
            return

        if command == "!review":
            async with session.get(
                f"{ODYSSEUS_API}/tasks/{argument}/review"
            ) as response:

                data = await response.json()

                if response.status != 200:
                    await message.channel.send(
                        f"Review unavailable: "
                        f"{data.get('detail', response.status)}"
                    )
                    return

            summary = (
                f"**Review `{argument}`**\n"
                f"Branch: `{data.get('branch')}`\n"
                f"Changed files: "
                f"{data.get('total_changed_file_count', data.get('changed_file_count'))}"
                f"\n\n```diff\n"
                f"{data.get('total_diff_from_base', '')[:1500]}\n```"
            )

            await send_long_message(message.channel, summary)

            await message.channel.send(
                "Use `!approve TASK_ID` or `!reject TASK_ID` if authorised."
            )
            return


@client.event
async def on_message(message):
    if message.author.bot:
        return

    content = message.content.strip()

    if not content:
        return

    discord_user_id = str(message.author.id)
    command = content.lower()

    try:
        if command == "!help":
            await handle_help(message)
            return

        if command == "!new":
            await handle_new(message, discord_user_id)
            return

        if command == "!history":
            await handle_history(message, discord_user_id)
            return

        if command == "!reset":
            await handle_reset(message, discord_user_id)
            return

        if command == "!status":
            await handle_status(message)
            return

        command_name = command.split(maxsplit=1)[0]

        if command_name in {"!ask", "!review-all"}:
            await handle_specialist_command(message, content)
            return

        if command_name in {
            "!dev", "!tasks", "!task", "!review",
            "!approve", "!reject"
        }:
            await handle_workflow_command(message, content)
            return

        # Normal conversation with Jarvis.

        conversation_id = (
            await database.get_discord_conversation_id(
                discord_user_id
            )
        )

        payload = {
            "message": content,
            "conversation_id": conversation_id,
        }

        timeout = aiohttp.ClientTimeout(total=180)

        async with message.channel.typing():
            async with aiohttp.ClientSession(
                timeout=timeout
            ) as session:

                async with session.post(
                    f"{ODYSSEUS_API}/chat",
                    json=payload,
                ) as response:

                    if response.status != 200:
                        error = await response.text()

                        print(
                            f"ODYSSEUS API error "
                            f"({response.status}): {error}"
                        )

                        await message.channel.send(
                            "Jarvis is currently unavailable. "
                            "Please try again shortly.",
                            allowed_mentions=ALLOWED_MENTIONS,
                        )
                        return

                    data = await response.json()

        await database.set_discord_conversation_id(
            discord_user_id,
            data["conversation_id"],
        )

        reply = data["response"].strip()

        if not reply:
            reply = "I couldn't generate a response."

        await send_long_message(
            message.channel,
            reply,
        )

    except (aiohttp.ClientError, TimeoutError) as error:
        print(f"ODYSSEUS connection error: {error}")

        await message.channel.send(
            "I couldn't connect to the ODYSSEUS backend. "
            "Please check that the API is running.",
            allowed_mentions=ALLOWED_MENTIONS,
        )

    except Exception as error:
        print(f"Unexpected Discord bot error: {error}")

        await message.channel.send(
            "Something went wrong while processing your command.",
            allowed_mentions=ALLOWED_MENTIONS,
        )


if not TOKEN:
    raise RuntimeError("DISCORD_BOT_TOKEN missing from .env")


client.run(TOKEN)
