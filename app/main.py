
import os
from contextlib import asynccontextmanager

import aiohttp
from fastapi import FastAPI
from fastapi.responses import FileResponse
from dotenv import load_dotenv

load_dotenv()

from app.agents.jarvis import Jarvis
from app.agents.developer import Developer
from app.agents.factory import AgentFactory
from app.core.agent_manager import AgentManager
from app.core.task_manager import TaskManager
from app.core.git_manager import GitManager
from app.core.orchestrator import Orchestrator
from app.core.router import RequestRouter
from app.core.conversation_manager import ConversationManager
from app.core.worker_manager import WorkerManager
from app.core.workspace_manager import WorkspaceManager
from app.core.project_factory import ProjectFactory
from app.core.developer_executor import DeveloperExecutor
from app.core.approval_manager import ApprovalManager
from app.core.auth import TokenAuthMiddleware, assert_safe_configuration
from app.core.memory_manager import MemoryManager
from app.database.database import Database
from app.models.llama_client import LlamaClient
from app.api.chat import router as chat_router
from app.api.tasks import router as tasks_router
from app.api.requests import router as requests_router
from app.api.workflow import router as workflow_router
from app.api.control_center import router as control_center_router
from app.api.openai_compat import router as openai_router
from app.api.research import router as research_router
from app.api.settings import router as settings_router
from app.api.automations import router as automations_router, hooks_router
from app.core.audit import AuditLog
from app.core.settings_manager import SettingsManager
from app.core.plugin_manager import PluginManager
from app.core.project_registry import RepositoryRegistry
from app.api.plugins import router as plugins_router
from app.core.automation_manager import AutomationManager


MODEL_BASE_URL = os.getenv("ODYSSEUS_MODEL_URL", "http://127.0.0.1:8080").rstrip("/")
LLAMA_HEALTH_URL = f"{MODEL_BASE_URL}/health"

DEFAULT_WORKER_COUNT = 2
WORKER_POLL_INTERVAL = 2.0


def get_worker_count() -> int:
    """Read and validate the configured worker count."""

    raw_value = os.getenv(
        "ODYSSEUS_WORKERS",
        str(DEFAULT_WORKER_COUNT),
    )

    try:
        worker_count = int(raw_value)

    except ValueError as error:
        raise ValueError(
            "ODYSSEUS_WORKERS must be a valid integer."
        ) from error

    if worker_count < 1:
        raise ValueError(
            "ODYSSEUS_WORKERS must be at least 1."
        )

    return worker_count


@asynccontextmanager
async def lifespan(app: FastAPI):

    assert_safe_configuration()

    database = Database()
    await database.initialize()

    model_client = LlamaClient(base_url=MODEL_BASE_URL)

    agent_manager = AgentManager(database)

    saved_agents = await agent_manager.list_agents()
    registered_names = {
        agent["name"].lower() for agent in saved_agents
    }

    if "jarvis" not in registered_names:
        await agent_manager.register(Jarvis(model_client))

    saved_agents = await agent_manager.list_agents()

    registered_names = {
        agent["name"].lower()
        for agent in saved_agents
    }

    if "developer" not in registered_names:
        await agent_manager.register(
            Developer(model_client)
        )

    agent_factory = AgentFactory(model_client)
    for specialist_name in (
        "Researcher", "QA Engineer", "Project Manager", "Security Reviewer"
    ):
        if specialist_name.lower() not in registered_names:
            await agent_manager.register(
                agent_factory.create(specialist_name)
            )


    await agent_factory.load_registered_agents(
        agent_manager
    )

    git_manager = GitManager()

    task_manager = TaskManager(
        database,
        git_manager,
    )

    recovered_tasks = (
        await task_manager.recover_interrupted_tasks()
    )

    print(
        f"Task recovery complete: {recovered_tasks} "
        "interrupted task(s) recovered."
    )

    conversation_manager = ConversationManager(database)

    request_router = RequestRouter(model_client)

    memory_manager = MemoryManager(database)
    developer_executor = DeveloperExecutor(
        model_client=model_client,
        allow_code_execution=os.getenv(
            "ODYSSEUS_ALLOW_CODE_EXECUTION", "false"
        ).lower() in {"1", "true", "yes"},
        memory_manager=memory_manager,
        database=database,
        model_client_resolver=lambda: getattr(
            agent_manager.agents.get("developer"), "model_client", None
        ),
    )

    orchestrator = Orchestrator(
        agent_manager=agent_manager,
        task_manager=task_manager,
        request_router=request_router,
        developer_executor=developer_executor,
    )

    approval_manager = ApprovalManager(
        task_manager=task_manager,
        database=database,
        git_manager=git_manager,
    )
    worker_count = get_worker_count()

    worker_manager = WorkerManager(
        orchestrator=orchestrator,
        worker_count=worker_count,
        poll_interval=WORKER_POLL_INTERVAL,
    )

    workspace_manager = WorkspaceManager(
        os.path.expanduser(os.getenv("ODYSSEUS_WORKSPACE_ROOT", "").strip()) or None
    )
    project_factory = ProjectFactory(workspace_manager)

    app.state.http_session = aiohttp.ClientSession()

    audit_log = AuditLog(database)
    await audit_log.initialize()
    automation_manager = AutomationManager(
        database=database,
        audit=audit_log,
        orchestrator=orchestrator,
        memory_manager=memory_manager,
        model_client=model_client,
    )
    interrupted_runs = await automation_manager.initialize()
    settings_manager = SettingsManager(
        database, agent_manager, model_client, audit=audit_log
    )
    applied_settings = await settings_manager.initialize()
    app.state.settings_manager = settings_manager
    repository_registry = RepositoryRegistry(database, audit=audit_log)
    registered_repositories = await repository_registry.initialize()
    app.state.repository_registry = repository_registry
    plugin_manager = PluginManager(database, audit=audit_log)
    await plugin_manager.initialize()
    app.state.plugin_manager = plugin_manager
    orchestrator.automation_manager = automation_manager
    app.state.audit_log = audit_log
    app.state.automation_manager = automation_manager

    app.state.database = database
    app.state.model_client = model_client
    app.state.agent_manager = agent_manager
    app.state.agent_factory = agent_factory
    app.state.git_manager = git_manager
    app.state.task_manager = task_manager
    app.state.conversation_manager = conversation_manager
    app.state.request_router = request_router
    app.state.orchestrator = orchestrator
    app.state.worker_manager = worker_manager
    app.state.workspace_manager = workspace_manager
    app.state.project_factory = project_factory
    app.state.developer_executor = developer_executor
    app.state.approval_manager = approval_manager
    app.state.memory_manager = memory_manager

    print("ODYSSEUS startup complete.")
    print(f"Loaded agents: {len(agent_manager.agents)}")

    for agent in agent_manager.agents.values():
        print(f"Agent online: {agent.name} - {agent.role}")

    print("Request Router: online")
    print("Orchestrator: online")
    print("Task Queue: online")
    print("Git Manager: online")

    # Off by default: Atlas chat only. The Developer, task workers and
    # automations stay in the code and start only when explicitly enabled.
    if os.getenv("ODYSSEUS_ENABLE_TASKS", "false").strip().lower() in {"1", "true", "yes"}:
        await worker_manager.start()
        await automation_manager.start()
        print(
            f"Automation Engine: online ({interrupted_runs} interrupted run(s) marked failed)"
        )
        print(f"Worker Manager: online ({worker_count} workers)")
    else:
        print("Task engine: switched off (set ODYSSEUS_ENABLE_TASKS=true to enable)")

    print(
        "Workspace Manager: online "
        f"({workspace_manager.workspace_root})"
    )

    print(f"Project Factory: online ({len(ProjectFactory.list_templates())} templates)")
    print(f"Repository Registry: online ({registered_repositories} registered project repositories)")

    print("Task API: online")
    print("Request Routing API: online")

    try:
        yield
    finally:
        await automation_manager.stop()
        await worker_manager.stop()

        await app.state.http_session.close()

        print("ODYSSEUS shutting down.")


app = FastAPI(
    title="ODYSSEUS",
    description="Local multi-agent AI platform",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(TokenAuthMiddleware)

app.include_router(chat_router, prefix="/api")
app.include_router(tasks_router, prefix="/api")
app.include_router(requests_router, prefix="/api")
app.include_router(workflow_router, prefix="/api")
app.include_router(control_center_router, prefix="/api")
app.include_router(openai_router, prefix="/v1")
app.include_router(research_router, prefix="/api")
app.include_router(automations_router, prefix="/api")
app.include_router(settings_router, prefix="/api")
app.include_router(plugins_router, prefix="/api")
app.include_router(hooks_router, prefix="/hooks")


@app.get("/")
async def root():
    return {
        "name": "ODYSSEUS",
        "status": "online",
        "version": "0.2.0",
        "message": "Local multi-agent platform is running.",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "odysseus-backend",
    }


@app.get("/health/model")
async def model_health():
    try:
        session = app.state.http_session

        async with session.get(
            LLAMA_HEALTH_URL,
            timeout=aiohttp.ClientTimeout(total=5),
        ) as response:
            if response.status == 200:
                return {
                    "status": "online",
                    "model_server": LLAMA_HEALTH_URL,
                }

        return {
            "status": "offline",
            "message": "Model server returned an unexpected response.",
        }

    except (aiohttp.ClientError, TimeoutError):
        return {
            "status": "offline",
            "message": "Could not connect to the local model server.",
        }


@app.get("/dashboard", include_in_schema=False)
async def dashboard():
    dashboard_file = (
        os.path.dirname(os.path.dirname(__file__))
        + "/dashboard/index.html"
    )
    return FileResponse(dashboard_file)
