from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.automation_manager import ACTIONS, EVENTS, TRIGGERS, AutomationError

router = APIRouter(tags=["Automations"])
hooks_router = APIRouter(tags=["Webhooks"])


class AutomationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    trigger_type: str
    schedule: str | None = Field(default=None, max_length=100)
    timezone: str = Field(default="UTC", max_length=64)
    action_type: str
    action_params: dict
    requires_approval: bool | None = None
    project_scope: str | None = Field(default=None, max_length=200)
    max_retries: int = Field(default=0, ge=0, le=5)
    retry_delay_seconds: int = Field(default=60, ge=10, le=86400)
    enabled: bool = True


def _manager(request: Request):
    return request.app.state.automation_manager


def _handle(error: Exception):
    if isinstance(error, KeyError):
        return HTTPException(status_code=404, detail="Not found.")
    return HTTPException(status_code=400, detail=str(error))


@router.get("/automations/catalogue")
async def catalogue():
    return {
        "triggers": sorted(TRIGGERS),
        "events": sorted(EVENTS),
        "actions": {
            name: {
                "required": sorted(spec["required"]),
                "optional": sorted(spec["optional"]),
                "requires_approval_by_default": spec["approval"],
                "description": spec["description"],
            }
            for name, spec in ACTIONS.items()
        },
    }


@router.get("/automations")
async def list_automations(request: Request):
    return {"automations": await _manager(request).list_automations()}


@router.post("/automations")
async def create_automation(body: AutomationCreate, request: Request):
    try:
        return await _manager(request).create(
            name=body.name, description=body.description,
            trigger_type=body.trigger_type, schedule=body.schedule,
            timezone_name=body.timezone, action_type=body.action_type,
            action_params=body.action_params, requires_approval=body.requires_approval,
            project_scope=body.project_scope, max_retries=body.max_retries,
            retry_delay_seconds=body.retry_delay_seconds, enabled=body.enabled,
        )
    except AutomationError as error:
        raise _handle(error)


@router.get("/automations/runs")
async def all_runs(request: Request, status: str | None = None, limit: int = 50):
    return {"runs": await _manager(request).runs(status=status, limit=limit)}


@router.get("/automations/{automation_id}")
async def get_automation(automation_id: str, request: Request):
    try:
        return await _manager(request).get(automation_id)
    except KeyError as error:
        raise _handle(error)


@router.delete("/automations/{automation_id}")
async def delete_automation(automation_id: str, request: Request):
    try:
        await _manager(request).delete(automation_id)
        return {"deleted": automation_id}
    except KeyError as error:
        raise _handle(error)


@router.post("/automations/{automation_id}/pause")
async def pause(automation_id: str, request: Request):
    try:
        return await _manager(request).set_enabled(automation_id, False)
    except KeyError as error:
        raise _handle(error)


@router.post("/automations/{automation_id}/resume")
async def resume(automation_id: str, request: Request):
    try:
        return await _manager(request).set_enabled(automation_id, True)
    except KeyError as error:
        raise _handle(error)


@router.post("/automations/{automation_id}/run")
async def run_now(automation_id: str, request: Request):
    try:
        return await _manager(request).trigger(automation_id, "manual")
    except KeyError as error:
        raise _handle(error)


@router.get("/automations/{automation_id}/runs")
async def automation_runs(automation_id: str, request: Request, limit: int = 50):
    return {"runs": await _manager(request).runs(automation_id, limit=limit)}


@router.post("/automations/runs/{run_id}/approve")
async def approve(run_id: str, request: Request):
    try:
        return await _manager(request).approve_run(run_id)
    except AutomationError as error:
        raise _handle(error)


@router.post("/automations/runs/{run_id}/reject")
async def reject(run_id: str, request: Request):
    try:
        return await _manager(request).reject_run(run_id)
    except AutomationError as error:
        raise _handle(error)


@hooks_router.post("/{automation_id}")
async def webhook(automation_id: str, request: Request,
                  x_webhook_token: str | None = Header(default=None)):
    """Public per-automation endpoint authenticated by its own secret token."""
    body = None
    raw = await request.body()
    if raw and len(raw) <= 20_000:
        try:
            body = await request.json()
        except Exception:
            body = None
    try:
        run = await _manager(request).trigger_webhook(automation_id, x_webhook_token or "", body)
    except PermissionError:
        raise HTTPException(status_code=403, detail="Invalid webhook.")
    return {"run_id": run["id"], "status": run["status"]}
