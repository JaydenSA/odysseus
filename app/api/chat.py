from uuid import uuid4

import aiohttp
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.capabilities import build_runtime_snapshot, get_capabilities


router = APIRouter(tags=["Chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    conversation_id: str | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    agent: str
    response: str


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: Request,
    body: ChatRequest,
):
    if not body.message.strip():
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty.",
        )

    conversation_id = body.conversation_id or str(uuid4())

    try:
        agent_manager = request.app.state.agent_manager
        conversation_manager = request.app.state.conversation_manager
        jarvis = agent_manager.get("Jarvis")

        # Refresh the catalogue on every request so Jarvis does not rely on
        # stale startup-time information about agents and runtime settings.
        jarvis.set_capability_catalogue(
            get_capabilities(build_runtime_snapshot(request.app.state))
        )

        history = await conversation_manager.get_history(
            conversation_id,
            jarvis.name,
        )

        response = await jarvis.run_with_history(
            user_message=body.message,
            history=history,
        )

        await conversation_manager.save_message(
            conversation_id=conversation_id,
            agent_name=jarvis.name,
            role="user",
            content=body.message,
        )

        await conversation_manager.save_message(
            conversation_id=conversation_id,
            agent_name=jarvis.name,
            role="assistant",
            content=response,
        )

        return ChatResponse(
            conversation_id=conversation_id,
            agent=jarvis.name,
            response=response,
        )

    except (aiohttp.ClientError, TimeoutError):
        raise HTTPException(
            status_code=503,
            detail="The local AI model is currently unavailable.",
        )


@router.get("/conversations")
async def list_conversations(request: Request):
    """Retrieve all saved Jarvis conversations."""

    agent_manager = request.app.state.agent_manager
    conversation_manager = request.app.state.conversation_manager
    jarvis = agent_manager.get("Jarvis")

    conversations = await conversation_manager.list_conversations(
        jarvis.name,
    )

    return {
        "agent": jarvis.name,
        "total": len(conversations),
        "conversations": conversations,
    }


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    request: Request,
):
    """Retrieve a conversation and all its messages."""

    agent_manager = request.app.state.agent_manager
    conversation_manager = request.app.state.conversation_manager
    jarvis = agent_manager.get("Jarvis")

    conversation = await conversation_manager.get_conversation(
        conversation_id,
        jarvis.name,
    )

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found.",
        )

    return conversation


@router.delete("/conversations/{conversation_id}/messages")
async def clear_conversation(
    conversation_id: str,
    request: Request,
):
    """Clear messages while retaining the conversation ID."""

    agent_manager = request.app.state.agent_manager
    conversation_manager = request.app.state.conversation_manager
    jarvis = agent_manager.get("Jarvis")

    conversation = await conversation_manager.get_conversation(
        conversation_id,
        jarvis.name,
    )

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found.",
        )

    await conversation_manager.clear_history(
        conversation_id,
        jarvis.name,
    )

    return {
        "status": "cleared",
        "conversation_id": conversation_id,
    }


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    request: Request,
):
    """Delete an entire conversation."""

    agent_manager = request.app.state.agent_manager
    conversation_manager = request.app.state.conversation_manager
    jarvis = agent_manager.get("Jarvis")

    deleted = await conversation_manager.delete_conversation(
        conversation_id,
        jarvis.name,
    )

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found.",
        )

    return {
        "status": "deleted",
        "conversation_id": conversation_id,
    }
