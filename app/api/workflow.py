import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field


router = APIRouter(tags=["Workflow"])


class WorkspaceRequest(BaseModel):
    repository_path: str = Field(min_length=1, max_length=1000)


class MemoryRequest(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    project: str = Field(default="default", min_length=1, max_length=100)
    category: str = Field(default="note", min_length=1, max_length=50)


def registered_paths(request: Request) -> list[str]:
    registry = getattr(request.app.state, "repository_registry", None)
    return registry.paths() if registry is not None else []


def _allowed_repository(path: str, registered=()) -> Path:
    """Accept a repository from ODYSSEUS_ALLOWED_REPOSITORIES or registered projects."""
    requested = Path(path).expanduser().resolve(strict=True)
    allowed_raw = os.getenv("ODYSSEUS_ALLOWED_REPOSITORIES", "")
    allowed = [
        Path(item.strip()).expanduser().resolve()
        for item in allowed_raw.split(os.pathsep)
        if item.strip()
    ] + [Path(item).resolve() for item in registered]
    if not allowed:
        raise PermissionError(
            "No repositories are allowlisted. Register a project for the Developer "
            "(dashboard Projects page) or configure ODYSSEUS_ALLOWED_REPOSITORIES."
        )
    if requested not in allowed:
        raise PermissionError(
            "Repository is not registered for the Developer and not in "
            "ODYSSEUS_ALLOWED_REPOSITORIES."
        )
    if not requested.is_dir():
        raise NotADirectoryError("Repository path must be a directory.")
    return requested


@router.post("/tasks/{task_id}/workspace")
async def create_task_workspace(task_id: str, body: WorkspaceRequest, request: Request):
    try:
        repository = _allowed_repository(body.repository_path, registered_paths(request))
        worktree_root = os.getenv(
            "ODYSSEUS_WORKTREE_ROOT",
            str(Path.home() / ".odysseus" / "worktrees"),
        )
        existing_task = await request.app.state.task_manager.get_task(task_id)
        if existing_task.assigned_to is not None:
            raise ValueError(
                "Create the task as unassigned before attaching a Git workspace."
            )
        task = await request.app.state.task_manager.create_task_workspace(
            task_id, str(repository), worktree_root
        )
        task = await request.app.state.orchestrator.assign_task(
            task_id, "Developer"
        )
        return {
            "task_id": task.id,
            "git_status": task.git_status,
            "repository_path": task.git_repository_path,
            "worktree_path": task.git_worktree_path,
            "branch": task.git_branch,
            "base_commit": task.git_base_commit,
        }
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found.")
    except (ValueError, PermissionError, FileNotFoundError, NotADirectoryError) as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception:
        raise HTTPException(status_code=500, detail="Could not create task workspace. Check backend logs.")


@router.get("/tasks/{task_id}/review")
async def inspect_task_review(task_id: str, request: Request):
    try:
        return await request.app.state.approval_manager.inspect(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found.")
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except Exception:
        raise HTTPException(status_code=500, detail="Could not inspect task review.")


@router.post("/tasks/{task_id}/approve")
async def approve_task(task_id: str, request: Request):
    try:
        return await request.app.state.approval_manager.approve_and_integrate(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found.")
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.post("/tasks/{task_id}/reject")
async def reject_task(task_id: str, request: Request):
    try:
        return await request.app.state.approval_manager.reject(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found.")
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.get("/memory")
async def list_memory(request: Request, project: str | None = None):
    return {"items": await request.app.state.memory_manager.list(project)}


@router.post("/memory")
async def add_memory(body: MemoryRequest, request: Request):
    try:
        item = await request.app.state.memory_manager.add(
            body.content, body.project, body.category
        )
        return item
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/memory/search")
async def search_memory(request: Request, q: str, project: str | None = None):
    try:
        return {"items": await request.app.state.memory_manager.search(q, project)}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.delete("/memory/{memory_id}")
async def delete_memory(memory_id: str, request: Request):
    deleted = await request.app.state.memory_manager.delete(memory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory item not found.")
    return {"deleted": True, "id": memory_id}


@router.get("/audit")
async def list_audit(request: Request, limit: int = 100):
    limit = max(1, min(limit, 500))
    items = await request.app.state.database.fetch_all(
        "SELECT * FROM audit_events ORDER BY created_at DESC LIMIT ?",
        (limit,),
    )
    return {"items": items}


@router.post("/memory/export")
async def export_memory(request: Request, project: str = "default"):
    try:
        return await request.app.state.memory_manager.export_markdown(project)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/tasks/{task_id}/cleanup")
async def cleanup_accepted_task(task_id: str, request: Request):
    try:
        return await request.app.state.task_manager.cleanup_task_worktree(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found.")
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.get("/agents")
async def list_agents(request: Request):
    agents = await request.app.state.agent_manager.list_agents()
    return {"total": len(agents), "agents": agents}


@router.get("/system")
async def system_status(request: Request):
    worker_manager = request.app.state.worker_manager
    return {
        "workers_running": worker_manager.is_running,
        "worker_count": worker_manager.worker_count,
        "worker_restart_counts": worker_manager.worker_restart_counts,
        "model_url": request.app.state.model_client.base_url,
        "code_execution_enabled": request.app.state.developer_executor.allow_code_execution,
    }


@router.get("/tasks/{task_id}/events")
async def list_task_events(task_id: str, request: Request):
    try:
        await request.app.state.task_manager.get_task(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found.")
    items = await request.app.state.database.fetch_all(
        """SELECT event_type, details, created_at FROM task_events
           WHERE task_id = ? ORDER BY created_at ASC""",
        (task_id,),
    )
    return {"task_id": task_id, "events": items}


class ParallelReviewRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    agents: list[str] | None = None


@router.post("/agents/review")
async def parallel_agent_review(body: ParallelReviewRequest, request: Request):
    try:
        return await request.app.state.orchestrator.run_parallel_review(
            body.message, body.agents
        )
    except KeyError as error:
        raise HTTPException(status_code=503, detail=f"Specialist unavailable: {error}")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
