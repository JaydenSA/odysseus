from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from app.core.settings_manager import LIMITS, PROVIDERS, SettingsError

router = APIRouter(tags=["Settings"])


class AgentSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str | None = None
    endpoint: str | None = None
    model_label: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    timeout_seconds: int | None = None


def _manager(request: Request):
    return request.app.state.settings_manager


@router.get("/settings/agents")
async def list_agent_settings(request: Request):
    return {
        "agents": await _manager(request).list_agents(),
        "limits": {k: {"min": v[0], "max": v[1]} for k, v in LIMITS.items()},
        "providers": sorted(PROVIDERS),
    }


@router.get("/settings/agents/{name}")
async def get_agent_settings(name: str, request: Request):
    try:
        return await _manager(request).get(name)
    except KeyError:
        raise HTTPException(status_code=404, detail="Agent not found.")


@router.put("/settings/agents/{name}")
async def update_agent_settings(name: str, body: AgentSettingsUpdate, request: Request):
    changes = body.model_dump(exclude_unset=True)
    try:
        return await _manager(request).update(name, changes)
    except KeyError:
        raise HTTPException(status_code=404, detail="Agent not found.")
    except SettingsError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/settings/agents/{name}/reset")
async def reset_agent_settings(name: str, request: Request):
    try:
        return await _manager(request).reset(name)
    except KeyError:
        raise HTTPException(status_code=404, detail="Agent not found.")


@router.get("/settings/model")
async def model_info(request: Request):
    """Server-reported model facts; the context window is never estimated."""
    return await _manager(request).model_info(request.app.state.http_session)
