
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field


router = APIRouter(tags=["Request Routing"])


class RequestBody(BaseModel):
    message: str = Field(min_length=1, max_length=10000)


@router.post("/requests")
async def process_request(
    body: RequestBody,
    request: Request,
):
    if not body.message.strip():
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty.",
        )

    orchestrator = request.app.state.orchestrator

    try:
        result = await orchestrator.process_request(
            body.message
        )

        decision = result["decision"]
        task = result["task"]

        return {
            "status": result["status"],
            "message": result["message"],
            "routing": {
                "agent": decision.agent,
                "task_required": decision.task_required,
                "reason": decision.reason,
            },
            "task": (
                {
                    "id": task.id,
                    "title": task.title,
                    "description": task.description,
                    "priority": task.priority,
                    "assigned_to": task.assigned_to,
                    "status": task.status,
                }
                if task else None
            ),
            "requested_agent": result.get("requested_agent"),
        }

    except ValueError as error:
        raise HTTPException(
            status_code=502,
            detail=str(error),
        )
