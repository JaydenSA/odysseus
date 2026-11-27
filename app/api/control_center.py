"""Control-centre APIs for capabilities and project workspaces."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.capabilities import build_runtime_snapshot, get_capabilities
from app.core.project_factory import ProjectFactory

router = APIRouter(tags=["Control Centre"])


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    template: str = Field(default="empty", min_length=1, max_length=64)


@router.get("/capabilities")
async def capabilities(request: Request):
    return get_capabilities(build_runtime_snapshot(request.app.state))


@router.get("/project-templates")
async def project_templates():
    return {"templates": ProjectFactory.list_templates()}


@router.get("/projects")
async def list_projects(request: Request):
    manager = request.app.state.workspace_manager
    factory = request.app.state.project_factory
    names = manager.list_projects()
    return {
        "workspace_root": str(manager.workspace_root),
        "total": len(names),
        "projects": [
            {"name": name, "path": str(manager.get_project_path(name)), **factory.get_metadata(name)}
            for name in names
        ],
    }


@router.post("/projects")
async def create_project(body: ProjectCreateRequest, request: Request):
    try:
        result = request.app.state.project_factory.create_project(body.name, body.template)
        return {
            "status": "created",
            "project": result,
            "note": "Starter files were created locally. Dependencies were not installed and generated code was not executed.",
        }
    except FileExistsError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except (ValueError, PermissionError) as error:
        raise HTTPException(status_code=400, detail=str(error))
