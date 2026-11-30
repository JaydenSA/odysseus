
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field


router = APIRouter(tags=["Tasks"])


class TaskCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10000)
    priority: str = "normal"
    assigned_to: str | None = None
    repository_path: str | None = Field(default=None, max_length=1000)


class TaskStatusRequest(BaseModel):
    status: str
    result: str | None = None


class TaskRetryRequest(BaseModel):
    max_retries: int = Field(default=3, ge=0, le=10)


def task_to_dict(task):
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "priority": task.priority,
        "assigned_to": task.assigned_to,
        "status": task.status,
        "result": task.result,
        "created_at": task.created_at,
        "git_repository_path": task.git_repository_path,
        "git_worktree_path": task.git_worktree_path,
        "git_branch": task.git_branch,
        "git_base_commit": task.git_base_commit,
        "git_status": task.git_status,
        "git_original_branch": task.git_original_branch,
    }


@router.post("/tasks")
async def create_task(
    body: TaskCreateRequest,
    request: Request,
):
    orchestrator = request.app.state.orchestrator

    try:
        if body.repository_path:
            if body.assigned_to and body.assigned_to.lower() != "developer":
                raise ValueError("Git worktree-backed tasks must be assigned to Developer.")
            from app.api.workflow import _allowed_repository, registered_paths
            repository = _allowed_repository(body.repository_path, registered_paths(request))
            from app.core.stack_guard import check_repository_fit
            check_repository_fit(
                repository, f"{body.title}\n{body.description}"
            )
            result = await orchestrator.create_task(
                title=body.title,
                description=body.description,
                priority=body.priority,
                assigned_to=None,
            )
            try:
                task = await request.app.state.task_manager.create_task_workspace(
                    result["task"].id,
                    str(repository),
                    os.getenv(
                        "ODYSSEUS_WORKTREE_ROOT",
                        str(Path.home() / ".odysseus" / "worktrees"),
                    ),
                )
                task = await orchestrator.assign_task(
                    task.id, body.assigned_to or "Developer"
                )
            except Exception as error:
                try:
                    await request.app.state.task_manager.update_status(
                        result["task"].id,
                        "failed",
                        f"Git workspace setup failed: {error}",
                    )
                except Exception:
                    pass
                raise
            result = {
                "status": "assigned",
                "task": task,
                "message": "Task workspace created and task assigned.",
            }
        else:
            result = await orchestrator.create_task(
                title=body.title,
                description=body.description,
                priority=body.priority,
                assigned_to=body.assigned_to,
            )

        return {
            "status": result["status"],
            "message": result["message"],
            "task": task_to_dict(result["task"]),
            "requested_agent": result.get("requested_agent"),
        }

    except (ValueError, PermissionError, FileNotFoundError, NotADirectoryError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )


@router.get("/tasks")
async def list_tasks(request: Request):
    orchestrator = request.app.state.orchestrator

    tasks = await orchestrator.list_tasks()

    return {
        "total": len(tasks),
        "tasks": [
            task_to_dict(task)
            for task in tasks
        ],
    }


@router.get("/tasks/{task_id}")
async def get_task(
    task_id: str,
    request: Request,
):
    orchestrator = request.app.state.orchestrator

    try:
        task = await orchestrator.get_task(task_id)

        return task_to_dict(task)

    except KeyError:
        raise HTTPException(
            status_code=404,
            detail="Task not found.",
        )


@router.get("/tasks/{task_id}/executions")
async def get_task_execution_history(
    task_id: str,
    request: Request,
):
    task_manager = request.app.state.task_manager

    try:
        executions = await task_manager.get_execution_history(
            task_id
        )

        return {
            "task_id": task_id,
            "total": len(executions),
            "executions": executions,
        }

    except KeyError:
        raise HTTPException(
            status_code=404,
            detail="Task not found.",
        )


@router.post("/tasks/{task_id}/retry")
async def retry_task(
    task_id: str,
    request: Request,
    body: TaskRetryRequest = TaskRetryRequest(),
):
    task_manager = request.app.state.task_manager

    try:
        task = await task_manager.retry_task(
            task_id=task_id,
            max_retries=body.max_retries,
        )

        return {
            "message": "Task successfully returned to pending status.",
            "task": task_to_dict(task),
        }

    except KeyError:
        raise HTTPException(
            status_code=404,
            detail="Task not found.",
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )


@router.post("/tasks/{task_id}/cancel")
async def cancel_task(
    task_id: str,
    request: Request,
):
    orchestrator = request.app.state.orchestrator

    try:
        task = await orchestrator.cancel_task(task_id)

        return {
            "message": "Task successfully cancelled.",
            "task": task_to_dict(task),
        }

    except KeyError:
        raise HTTPException(
            status_code=404,
            detail="Task not found.",
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )


@router.post("/tasks/{task_id}/execute")
async def execute_task(
    task_id: str,
    request: Request,
):
    orchestrator = request.app.state.orchestrator

    try:
        task = await orchestrator.execute_task(task_id)

        if task.status == "cancelled":
            message = "Task execution was cancelled."
        else:
            message = "Task execution completed."

        return {
            "message": message,
            "task": task_to_dict(task),
        }

    except KeyError:
        raise HTTPException(
            status_code=404,
            detail="Task or assigned agent not found.",
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Task execution failed. Check the backend logs.",
        )


@router.patch("/tasks/{task_id}/status")
async def update_task_status(
    task_id: str,
    body: TaskStatusRequest,
    request: Request,
):
    orchestrator = request.app.state.orchestrator

    try:
        task = await orchestrator.update_task_status(
            task_id=task_id,
            status=body.status,
            result=body.result,
        )

        return {
            "message": "Task status updated.",
            "task": task_to_dict(task),
        }

    except KeyError:
        raise HTTPException(
            status_code=404,
            detail="Task not found.",
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )
