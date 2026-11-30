
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING
from uuid import uuid4

from app.core.task_queue import TaskQueue


logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from app.core.agent_manager import AgentManager
    from app.core.task_manager import TaskManager, Task
    from app.core.router import RequestRouter


class Orchestrator:
    """Coordinates request routing, task creation and execution."""

    def __init__(
        self,
        agent_manager: AgentManager,
        task_manager: TaskManager,
        request_router: RequestRouter,
        developer_executor=None,
    ):
        self.agent_manager = agent_manager
        self.task_manager = task_manager
        self.request_router = request_router
        self.developer_executor = developer_executor
        self.automation_manager = None

        self.task_queue = TaskQueue(task_manager)

        self.active_executions: dict[
            str, asyncio.Task[str]
        ] = {}

        self.task_locks: dict[str, asyncio.Lock] = {}

    def _get_task_lock(self, task_id: str) -> asyncio.Lock:
        """Get the synchronization lock for a task."""

        if task_id not in self.task_locks:
            self.task_locks[task_id] = asyncio.Lock()

        return self.task_locks[task_id]

    async def process_request(
        self,
        user_message: str,
    ) -> dict:
        """Analyse a request and route it appropriately."""

        decision = await self.request_router.route(
            user_message
        )

        if not decision.task_required:
            return {
                "status": "conversation",
                "decision": decision,
                "task": None,
                "message": "This request can be handled by Jarvis.",
            }

        result = await self.create_task(
            title=decision.title,
            description=decision.description,
            priority=decision.priority,
            assigned_to=decision.agent,
        )

        return {
            "status": result["status"],
            "decision": decision,
            "task": result["task"],
            "message": result["message"],
            "requested_agent": result.get("requested_agent"),
        }

    async def _emit(self, event: str, task, error: str | None = None) -> None:
        """Notify event-triggered automations; failures never affect the task."""
        if self.automation_manager is None:
            return
        await self.automation_manager.emit(event, {
            "task_id": task.id, "title": task.title[:200], "error": error,
        })

    async def create_task(
        self,
        title: str,
        description: str,
        priority: str = "normal",
        assigned_to: str | None = None,
    ) -> dict:
        """Create a task and optionally assign it to a loaded agent."""

        task = await self.task_manager.create_task(
            title=title,
            description=description,
            priority=priority,
        )

        if assigned_to is None:
            return {
                "status": "created",
                "task": task,
                "message": "Task created and awaiting assignment.",
            }

        try:
            agent = self.agent_manager.get(assigned_to)

        except KeyError:
            return {
                "status": "agent_unavailable",
                "task": task,
                "requested_agent": assigned_to,
                "message": (
                    f"Agent '{assigned_to}' is not currently loaded. "
                    "The task remains unassigned."
                ),
            }

        task = await self.task_manager.assign_task(
            task_id=task.id,
            agent_name=agent.name,
        )

        return {
            "status": "assigned",
            "task": task,
            "message": f"Task assigned to {agent.name}.",
        }

    async def get_next_task(self) -> Task | None:
        """Get the highest-priority eligible task from the queue."""

        return await self.task_queue.get_next_task()

    async def execute_next_task(self) -> Task | None:
        """Select and execute the next highest-priority task."""

        task = await self.get_next_task()

        if task is None:
            return None

        try:
            return await self.execute_task(task.id)

        except ValueError as error:
            if "Task is no longer pending." in str(error):
                return None

            raise

    async def execute_task(self, task_id: str) -> Task:
        """Execute a task and record its execution history."""

        task = await self.task_manager.get_task(task_id)

        if not task.assigned_to:
            raise ValueError(
                "Cannot execute an unassigned task."
            )

        agent = self.agent_manager.get(task.assigned_to)

        claimed_task = await self.task_manager.claim_task(
            task_id
        )

        if claimed_task is None:
            raise ValueError(
                "Task is no longer pending. "
                "It may already be running or has already been processed."
            )

        lock = self._get_task_lock(task_id)

        execution_id = None
        agent_task = None

        try:
            async with lock:
                current_task = await self.task_manager.get_task(
                    task_id
                )

                if current_task.status != "in_progress":
                    return current_task

                execution = await self.task_manager.start_execution(
                    task_id=task.id,
                    agent_name=agent.name,
                )

                execution_id = execution["id"]

                if (
                    agent.name.lower() == "developer"
                    and self.developer_executor is not None
                    and current_task.git_worktree_path
                    # "review": a retried task resumes in its existing worktree.
                    and current_task.git_status in ("ready", "review")
                ):
                    execution_coroutine = self.developer_executor.execute(
                        current_task,
                        current_task.git_worktree_path,
                    )
                else:
                    execution_coroutine = agent.run(
                        user_message=(
                            f"TASK TITLE:\n{task.title}\n\n"
                            f"TASK DESCRIPTION:\n{task.description}\n\n"
                            "Analyse this task and provide your response. "
                            "Do not claim to have executed commands, "
                            "modified files or completed actions "
                            "that you have not actually performed."
                        ),
                        conversation_id=f"task-{task.id}",
                    )

                agent_task = asyncio.create_task(
                    execution_coroutine,
                    name=f"odysseus-task-{task.id}",
                )

                self.active_executions[task_id] = agent_task

            execution_result = await agent_task
            final_status = "completed"
            if isinstance(execution_result, dict):
                sandbox = execution_result.get("sandbox") or {}
                gate = execution_result.get("gate") or {}
                if sandbox.get("failed") or gate.get("passed") is False:
                    final_status = "needs_fix"
                response = execution_result["summary"]
                if execution_result.get("report"):
                    response += "\n\n" + execution_result["report"]
                if execution_result.get("commit"):
                    await self.task_manager.update_git_status(
                        task_id, "review"
                    )
            else:
                response = execution_result

            async with lock:
                current_task = await self.task_manager.get_task(
                    task_id
                )

                if current_task.status == "cancelled":
                    return current_task

                if current_task.status != "in_progress":
                    raise ValueError(
                        "Task status changed during execution."
                    )

                await self.task_manager.complete_execution(
                    execution_id=execution_id,
                    result=response,
                )

                completed = await self.task_manager.update_status(
                    task_id=task.id,
                    status=final_status,
                    result=response,
                )
                if final_status == "needs_fix":
                    await self._emit(
                        "task.failed", completed,
                        "Verification checks still fail (status needs_fix).",
                    )
                else:
                    await self._emit("task.completed", completed)
                return completed

        except asyncio.CancelledError:
            async with lock:
                current_task = await self.task_manager.get_task(
                    task_id
                )

                if current_task.status == "cancelled":
                    return current_task

            raise

        except Exception as raw_error:
            error = (
                f"{type(raw_error).__name__}: "
                f"{str(raw_error).strip() or repr(raw_error)}"
            )
            logger.error("Task %s failed: %s", task_id, error, exc_info=True)
            async with lock:
                current_task = await self.task_manager.get_task(
                    task_id
                )

                if current_task.status == "cancelled":
                    return current_task

                if execution_id is not None:
                    try:
                        execution = await self.task_manager.get_execution(
                            execution_id
                        )

                        if execution["status"] == "in_progress":
                            await self.task_manager.fail_execution(
                                execution_id=execution_id,
                                error=str(error),
                            )

                    except Exception as history_error:
                        print(
                            "Could not update execution history: "
                            f"{history_error}"
                        )

                if current_task.status == "in_progress":
                    await self.task_manager.update_status(
                        task_id=task.id,
                        status="failed",
                        result=f"Task execution failed: {error}",
                    )
                    await self._emit("task.failed", current_task, str(error))

            raise

        finally:
            async with lock:
                if self.active_executions.get(task_id) is agent_task:
                    self.active_executions.pop(task_id, None)

    async def cancel_task(self, task_id: str) -> Task:
        """Cancel a pending or running task."""

        lock = self._get_task_lock(task_id)

        async with lock:
            cancelled_task = await self.task_manager.cancel_task(
                task_id
            )

            active_task = self.active_executions.get(task_id)

            if active_task is not None and not active_task.done():
                active_task.cancel()

            return cancelled_task

    async def assign_task(
        self,
        task_id: str,
        agent_name: str,
    ) -> Task:
        """Assign an existing task to a loaded agent."""

        agent = self.agent_manager.get(agent_name)

        return await self.task_manager.assign_task(
            task_id=task_id,
            agent_name=agent.name,
        )

    async def get_task(self, task_id: str) -> Task:
        return await self.task_manager.get_task(task_id)

    async def list_tasks(self) -> list[Task]:
        return await self.task_manager.list_tasks()

    async def update_task_status(
        self,
        task_id: str,
        status: str,
        result: str | None = None,
    ) -> Task:
        return await self.task_manager.update_status(
            task_id=task_id,
            status=status,
            result=result,
        )


    async def run_parallel_review(
        self,
        user_message: str,
        agent_names: list[str] | None = None,
    ) -> dict:
        """Run specialist analyses concurrently and synthesize only verified results."""
        if not isinstance(user_message, str) or not user_message.strip():
            raise ValueError("Review message cannot be empty.")

        if agent_names is None:
            selected = [
                "Researcher",
                "QA Engineer",
                "Project Manager",
                "Security Reviewer",
            ]
        else:
            selected = agent_names

        if not selected:
            raise ValueError("Select at least one specialist agent.")
        if len(selected) > 6:
            raise ValueError("Select between one and six specialist agents.")
        if any(not isinstance(name, str) or not name.strip() for name in selected):
            raise ValueError("Every specialist name must be a non-empty string.")

        normalized = [name.strip().casefold() for name in selected]
        if len(set(normalized)) != len(normalized):
            raise ValueError("Select unique specialist agents; duplicates are not allowed.")

        specialists = []
        for name in selected:
            agent = self.agent_manager.get(name.strip())
            if agent.name.casefold() == "jarvis":
                raise ValueError("Jarvis is the synthesis agent, not a specialist reviewer.")
            specialists.append(agent)

        review_id = str(uuid4())
        outcomes = await asyncio.gather(
            *[
                agent.run(
                    user_message=user_message,
                    conversation_id=f"parallel-review-{review_id}",
                )
                for agent in specialists
            ],
            return_exceptions=True,
        )

        findings = {}
        completed_findings = {}
        unavailable = []

        for agent, outcome in zip(specialists, outcomes):
            if isinstance(outcome, asyncio.CancelledError):
                findings[agent.name] = {
                    "status": "cancelled",
                    "error": "Specialist execution was cancelled.",
                }
                unavailable.append({
                    "agent": agent.name,
                    "status": "cancelled",
                    "error": "Specialist execution was cancelled.",
                })
                continue

            if isinstance(outcome, Exception):
                error_type = type(outcome).__name__
                error_message = str(outcome).strip() or repr(outcome)
                logger.error(
                    "Parallel review specialist %s failed (%s): %s",
                    agent.name,
                    error_type,
                    error_message,
                    exc_info=(type(outcome), outcome, outcome.__traceback__),
                )
                error = f"{error_type}: {error_message}"
                findings[agent.name] = {
                    "status": "failed",
                    "error": error,
                    "error_type": error_type,
                }
                unavailable.append({
                    "agent": agent.name,
                    "status": "failed",
                    "error": error,
                })
                continue

            if not isinstance(outcome, str) or not outcome.strip():
                error = "Specialist returned an empty or invalid response."
                findings[agent.name] = {
                    "status": "failed",
                    "error": error,
                    "error_type": "InvalidResponse",
                }
                unavailable.append({
                    "agent": agent.name,
                    "status": "failed",
                    "error": error,
                })
                continue

            findings[agent.name] = {
                "status": "completed",
                "findings": outcome,
            }
            completed_findings[agent.name] = outcome

        if not completed_findings:
            synthesis = (
                "No specialist completed this review successfully. "
                "There are no verified specialist findings to synthesize. "
                "Check the backend logs for the recorded errors and retry."
            )
        else:
            synthesis_input = (
                "Synthesize this parallel specialist review.\n"
                "Use ONLY the entries under COMPLETED SPECIALIST FINDINGS as evidence.\n"
                "The specialists listed under SPECIALISTS THAT DID NOT COMPLETE "
                "provided no usable findings. Never attribute opinions, agreement, "
                "or conclusions to them.\n"
                "Do not imply that all specialists agree unless the completed "
                "findings independently support that statement.\n"
                "Separate supported agreement, differing views, risks, assumptions, "
                "and recommended next steps. Do not claim tests or external research "
                "occurred unless the completed findings provide evidence.\n"
                "If only one specialist completed, explicitly say the synthesis is "
                "based on that specialist alone.\n\n"
                f"USER REQUEST:\n{user_message}\n\n"
                f"COMPLETED SPECIALIST FINDINGS:\n{completed_findings}\n\n"
                f"SPECIALISTS THAT DID NOT COMPLETE:\n{unavailable or 'None'}"
            )
            jarvis = self.agent_manager.get("Jarvis")
            synthesis = await jarvis.run(
                synthesis_input,
                conversation_id=f"parallel-review-{review_id}",
            )

        return {
            "review_id": review_id,
            "specialists": findings,
            "synthesis": synthesis,
        }
