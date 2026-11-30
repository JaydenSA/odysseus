"""Control-centre APIs for capabilities and project workspaces."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.capabilities import build_runtime_snapshot, get_capabilities
from app.core.project_factory import ProjectFactory
from app.core.project_reader import ProjectFileReader
from app.core.project_registry import RegistrationError, git_state

router = APIRouter(tags=["Control Centre"])


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    template: str = Field(default="empty", min_length=1, max_length=64)
    # Opt-in: initialise Git, make the initial commit and register the
    # project as a Developer repository in one step.
    register_for_developer: bool = False


def _registry(request: Request):
    return getattr(request.app.state, "repository_registry", None)


def _project_summary(request: Request, name: str) -> dict:
    manager = request.app.state.workspace_manager
    factory = request.app.state.project_factory
    path = manager.get_project_path(name)
    registry = _registry(request)
    state = git_state(path)
    registered = bool(registry and registry.is_registered(path))
    return {
        "name": name,
        "path": str(path),
        **factory.get_metadata(name),
        "git": state,
        "registered_for_developer": registered,
        "developer_ready": registered and state["own_repository"] and state["has_commits"],
    }


@router.get("/capabilities")
async def capabilities(request: Request):
    return get_capabilities(build_runtime_snapshot(request.app.state))


@router.get("/project-templates")
async def project_templates():
    return {"templates": ProjectFactory.list_templates()}


@router.get("/projects")
async def list_projects(request: Request):
    manager = request.app.state.workspace_manager
    names = manager.list_projects()
    return {
        "workspace_root": str(manager.workspace_root),
        "total": len(names),
        "projects": [_project_summary(request, name) for name in names],
    }


async def _register(request: Request, name: str) -> dict:
    registry = _registry(request)
    if registry is None:
        raise HTTPException(status_code=503, detail="Repository registry is not available.")
    path = request.app.state.workspace_manager.get_project_path(name)
    try:
        return await registry.register(path, name)
    except RegistrationError as error:
        raise HTTPException(status_code=400, detail=str(error))


MAX_LISTED_FILES = 2000


@router.get("/projects/{name}/files")
async def list_project_files(name: str, request: Request):
    """List readable files in a project folder (for attaching to chat)."""
    try:
        files = request.app.state.workspace_manager.list_files(name)
    except (FileNotFoundError, NotADirectoryError, ValueError, PermissionError) as error:
        raise HTTPException(status_code=404, detail=str(error))
    return {"project": name, "total": len(files), "truncated": len(files) > MAX_LISTED_FILES,
            "files": files[:MAX_LISTED_FILES]}


@router.get("/projects/{name}/file")
async def read_project_file(name: str, path: str, request: Request):
    """Read one UTF-8 text file (max 1 MB) from a project folder; read-only."""
    reader = ProjectFileReader(request.app.state.workspace_manager)
    try:
        content = reader.read_file(name, path)
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError) as error:
        raise HTTPException(status_code=404, detail=str(error))
    except (ValueError, PermissionError) as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"project": name, "path": path, "content": content}


@router.post("/projects")
async def create_project(body: ProjectCreateRequest, request: Request):
    try:
        result = request.app.state.project_factory.create_project(body.name, body.template)
    except FileExistsError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except (ValueError, PermissionError) as error:
        raise HTTPException(status_code=400, detail=str(error))
    note = "Starter files were created locally. Dependencies were not installed and generated code was not executed."
    response = {"status": "created", "project": result, "note": note}
    if body.register_for_developer:
        try:
            response["registration"] = await _register(request, body.name)
            response["note"] = note + " Git was initialised with an initial commit and the project is registered for the Developer."
        except HTTPException as error:
            # The project exists; report the registration failure without undoing it.
            response["registration_error"] = error.detail
    return response


@router.post("/projects/{name}/register")
async def register_project(name: str, request: Request):
    try:
        request.app.state.workspace_manager.get_project_path(name)
    except (FileNotFoundError, NotADirectoryError, ValueError, PermissionError) as error:
        raise HTTPException(status_code=404, detail=str(error))
    registration = await _register(request, name)
    return {"status": "registered", "registration": registration,
            "project": _project_summary(request, name)}


@router.delete("/projects/{name}/register")
async def unregister_project(name: str, request: Request):
    registry = _registry(request)
    try:
        path = request.app.state.workspace_manager.get_project_path(name)
    except (FileNotFoundError, NotADirectoryError, ValueError, PermissionError) as error:
        raise HTTPException(status_code=404, detail=str(error))
    removed = bool(registry) and await registry.unregister(path)
    if not removed:
        raise HTTPException(status_code=404, detail="Project is not registered for the Developer.")
    return {"status": "unregistered", "note": "Files and Git history were left unchanged."}
