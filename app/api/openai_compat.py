"""OpenAI-compatible local API surface."""
from __future__ import annotations
import os, time, uuid
from fastapi import APIRouter, HTTPException, Request, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import json

router = APIRouter(tags=["OpenAI-compatible API"])

def _authenticate(authorization: str | None) -> None:
    configured = [x.strip() for x in os.getenv("ODYSSEUS_API_KEYS", "").split(",") if x.strip()]
    if not configured:
        return
    token = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not any(__import__("hmac").compare_digest(token, key) for key in configured):
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatCompletionRequest(BaseModel):
    model: str = "odysseus-local"
    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=800, ge=1, le=8192)
    stream: bool = False

@router.get("/models")
async def models(request: Request, authorization: str | None = Header(default=None)):
    _authenticate(authorization)
    return {"object":"list","data":[{"id":"odysseus-local","object":"model","created":int(time.time()),"owned_by":"odysseus"}]}

@router.post("/chat/completions")
async def chat_completions(body: ChatCompletionRequest, request: Request, authorization: str | None = Header(default=None)):
    _authenticate(authorization)
    messages = [{"role": m.role, "content": m.content} for m in body.messages]
    if any(m["role"] not in {"system","user","assistant"} for m in messages):
        raise HTTPException(status_code=400, detail="Unsupported message role.")
    agent = request.app.state.agent_manager.get("Jarvis")
    try:
        answer = await request.app.state.model_client.chat(
            messages=[{"role":"system","content":agent.system_prompt}, *messages],
            temperature=body.temperature, max_tokens=body.max_tokens
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Configured local model is unavailable.") from exc
    completion_id = "chatcmpl-" + uuid.uuid4().hex
    created = int(time.time())
    if body.stream:
        async def chunks():
            # The configured local client currently returns a complete response.
            # Emit OpenAI-compatible SSE chunks without claiming token-level model streaming.
            for piece in [answer[i:i+32] for i in range(0,len(answer),32)]:
                payload = {"id":completion_id,"object":"chat.completion.chunk","created":created,"model":body.model,
                           "choices":[{"index":0,"delta":{"content":piece},"finish_reason":None}]}
                yield "data: " + json.dumps(payload) + "\\n\\n"
            yield "data: " + json.dumps({"id":completion_id,"object":"chat.completion.chunk","created":created,"model":body.model,
                "choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}) + "\\n\\n"
            yield "data: [DONE]\\n\\n"
        return StreamingResponse(chunks(), media_type="text/event-stream")
    return {"id":completion_id,"object":"chat.completion","created":created,"model":body.model,
            "choices":[{"index":0,"message":{"role":"assistant","content":answer},"finish_reason":"stop"}],
            "usage":{"prompt_tokens":0,"completion_tokens":0,"total_tokens":0}}
