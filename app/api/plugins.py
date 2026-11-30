from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.plugin_manager import PluginError

router = APIRouter(tags=["Plugins"])


class PermissionChange(BaseModel):
    permissions: list[str] = Field(min_length=1, max_length=20)


def _manager(request: Request):
    return request.app.state.plugin_manager


def _fail(error: Exception):
    if isinstance(error, KeyError):
        return HTTPException(status_code=404, detail="Plugin not found.")
    return HTTPException(status_code=400, detail=str(error))


@router.get("/plugins")
async def list_plugins(request: Request):
    return {"plugins": await _manager(request).list_plugins(),
            "runtime": "not_implemented",
            "note": "Plugins are registered and permissioned; no plugin code is executed yet."}


@router.post("/plugins")
async def install_plugin(manifest: dict, request: Request):
    try:
        return await _manager(request).install(manifest)
    except PluginError as error:
        raise _fail(error)


@router.get("/plugins/{plugin_id}")
async def get_plugin(plugin_id: str, request: Request):
    try:
        return await _manager(request).get(plugin_id)
    except KeyError as error:
        raise _fail(error)


@router.post("/plugins/{plugin_id}/grant")
async def grant(plugin_id: str, body: PermissionChange, request: Request):
    try:
        return await _manager(request).grant(plugin_id, body.permissions)
    except (KeyError, PluginError) as error:
        raise _fail(error)


@router.post("/plugins/{plugin_id}/revoke")
async def revoke(plugin_id: str, body: PermissionChange, request: Request):
    try:
        return await _manager(request).revoke(plugin_id, body.permissions)
    except (KeyError, PluginError) as error:
        raise _fail(error)


@router.post("/plugins/{plugin_id}/enable")
async def enable(plugin_id: str, request: Request):
    try:
        return await _manager(request).set_enabled(plugin_id, True)
    except (KeyError, PluginError) as error:
        raise _fail(error)


@router.post("/plugins/{plugin_id}/disable")
async def disable(plugin_id: str, request: Request):
    try:
        return await _manager(request).set_enabled(plugin_id, False)
    except (KeyError, PluginError) as error:
        raise _fail(error)


@router.delete("/plugins/{plugin_id}")
async def uninstall(plugin_id: str, request: Request):
    try:
        await _manager(request).uninstall(plugin_id)
        return {"uninstalled": plugin_id}
    except KeyError as error:
        raise _fail(error)
