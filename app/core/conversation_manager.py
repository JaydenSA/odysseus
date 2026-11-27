
from datetime import datetime, timezone
from uuid import uuid4

from app.database.database import Database


class ConversationManager:
    """Manages persistent conversation history."""

    def __init__(
        self,
        database: Database,
        max_history: int = 20,
    ):
        self.database = database
        self.max_history = max_history

    async def save_message(
        self,
        conversation_id: str,
        agent_name: str,
        role: str,
        content: str,
    ) -> dict:

        if role not in {"user", "assistant"}:
            raise ValueError("Invalid message role.")

        if not content.strip():
            raise ValueError("Message content cannot be empty.")

        message = {
            "id": str(uuid4()),
            "conversation_id": conversation_id,
            "agent_name": agent_name,
            "role": role,
            "content": content,
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        await self.database.execute(
            """
            INSERT INTO conversation_messages (
                id,
                conversation_id,
                agent_name,
                role,
                content,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                message["id"],
                message["conversation_id"],
                message["agent_name"],
                message["role"],
                message["content"],
                message["created_at"],
            ),
        )

        return message

    async def get_history(
        self,
        conversation_id: str,
        agent_name: str,
    ) -> list[dict]:

        rows = await self.database.fetch_all(
            """
            SELECT role, content
            FROM conversation_messages
            WHERE conversation_id = ?
            AND agent_name = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
            """,
            (
                conversation_id,
                agent_name,
                self.max_history,
            ),
        )

        rows.reverse()
        return rows

    async def get_conversation(
        self,
        conversation_id: str,
        agent_name: str,
    ) -> dict | None:

        rows = await self.database.fetch_all(
            """
            SELECT
                id,
                conversation_id,
                agent_name,
                role,
                content,
                created_at
            FROM conversation_messages
            WHERE conversation_id = ?
            AND agent_name = ?
            ORDER BY created_at ASC, rowid ASC
            """,
            (conversation_id, agent_name),
        )

        if not rows:
            return None

        return {
            "conversation_id": conversation_id,
            "agent_name": agent_name,
            "message_count": len(rows),
            "created_at": rows[0]["created_at"],
            "updated_at": rows[-1]["created_at"],
            "messages": rows,
        }

    async def list_conversations(
        self,
        agent_name: str,
    ) -> list[dict]:

        rows = await self.database.fetch_all(
            """
            SELECT
                conversation_id,
                agent_name,
                COUNT(*) AS message_count,
                MIN(created_at) AS created_at,
                MAX(created_at) AS updated_at,
                (
                    SELECT content
                    FROM conversation_messages AS first_message
                    WHERE first_message.conversation_id =
                        conversation_messages.conversation_id
                    AND first_message.agent_name =
                        conversation_messages.agent_name
                    AND first_message.role = 'user'
                    ORDER BY first_message.created_at ASC,
                             first_message.rowid ASC
                    LIMIT 1
                ) AS title
            FROM conversation_messages
            WHERE agent_name = ?
            GROUP BY conversation_id, agent_name
            ORDER BY updated_at DESC
            """,
            (agent_name,),
        )

        conversations = []

        for row in rows:
            title = row["title"] or "New conversation"

            if len(title) > 80:
                title = title[:77] + "..."

            row["title"] = title
            conversations.append(row)

        return conversations

    async def clear_history(
        self,
        conversation_id: str,
        agent_name: str,
    ) -> None:

        await self.database.execute(
            """
            DELETE FROM conversation_messages
            WHERE conversation_id = ?
            AND agent_name = ?
            """,
            (conversation_id, agent_name),
        )

    async def delete_conversation(
        self,
        conversation_id: str,
        agent_name: str,
    ) -> bool:

        existing = await self.get_conversation(
            conversation_id,
            agent_name,
        )

        if existing is None:
            return False

        await self.clear_history(
            conversation_id,
            agent_name,
        )

        return True
