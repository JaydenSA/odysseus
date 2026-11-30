"""Canonical, runtime-aware capability catalogue for ODYSSEUS.

This module is the single source of truth used by the API, dashboard and Jarvis.
Statuses describe implementation state, not a promise that an external service
is currently online.
"""

from __future__ import annotations

import os
from copy import deepcopy
from pathlib import Path
from typing import Any


CAPABILITIES: list[dict[str, str]] = [
    {
        "id": "chat",
        "name": "Atlas chat",
        "category": "conversation",
        "status": "available",
        "description": "Chat with Atlas, the single general assistant, through the local model endpoint (dashboard and Discord).",
        "limits": "Requires the configured local model server to be running.",
    },
    {
        "id": "document_analysis",
        "name": "Document analysis in chat",
        "category": "conversation",
        "status": "available_with_limits",
        "description": "Attach text, code, CSV, JSON, Markdown, PDF, Word, Excel or PowerPoint files to a dashboard chat message; extracted text is given to Atlas as data.",
        "limits": "Scanned PDFs and images have no extractable text (OCR is not implemented). Attachments are cut to fit the model context and the reply says when that happened. Attachment contents are not stored in the conversation history.",
    },
    {
        "id": "conversation_history",
        "name": "Conversation history",
        "category": "conversation",
        "status": "available",
        "description": "Create, list, retrieve, clear and delete saved Jarvis conversations.",
        "limits": "Conversation history is stored in the local SQLite database.",
    },
    {
        "id": "agents",
        "name": "Specialist agents",
        "category": "agents",
        "status": "available_with_limits",
        "description": "Register and use Jarvis, Developer, Researcher, QA Engineer, Project Manager and Security Reviewer.",
        "limits": "Specialist analysis is available through explicit review commands and endpoints. Normal chat does not yet dynamically delegate and re-plan on its own.",
    },
    {
        "id": "parallel_reviews",
        "name": "Parallel specialist reviews",
        "category": "agents",
        "status": "available_with_limits",
        "description": "Run selected specialist reviews concurrently and have Jarvis synthesise completed findings.",
        "limits": "Specialists share the configured local model endpoint and have no independent web browsing tools.",
    },
    {
        "id": "task_management",
        "name": "Task management",
        "category": "development",
        "status": "available",
        "description": "Create, list, inspect, retry and cancel development tasks.",
        "limits": "Tasks are processed by the configured local worker pool.",
    },
    {
        "id": "task_queue",
        "name": "Background task queue",
        "category": "development",
        "status": "available",
        "description": "Process queued work with supervised workers and interrupted-task recovery.",
        "limits": "Worker count is configured at backend startup.",
    },
    {
        "id": "coding",
        "name": "Software development",
        "category": "development",
        "status": "available_with_limits",
        "description": "Developer works in an assigned Git worktree, plans large tasks into steps for small models, passes a static completeness review (framework files, 'use client', imports, declared dependencies, placeholders) before finishing, and ends with an automatically generated verification report.",
        "limits": "Quality is bounded by the local model. Build/test verification only runs when the Docker sandbox is enabled; otherwise the report states that the app was not built or run.",
    },
    {
        "id": "git_review",
        "name": "Git review and approval",
        "category": "development",
        "status": "available_with_limits",
        "description": "Inspect task diffs and require human approval before integrating changes.",
        "limits": "Integration depends on the original repository remaining in the expected state. Legacy tasks without recorded base metadata may not be approvable.",
    },
    {
        "id": "projects",
        "name": "Project workspaces",
        "category": "development",
        "status": "available_with_limits",
        "description": "Create, list and inspect independent local project folders, and register a project as a Developer repository (Git is initialised with an initial commit if needed and the folder is added to a stored allowlist).",
        "limits": "Registration is explicit (dashboard checkbox or POST /api/projects/{name}/register). A folder inside another repository, or the ODYSSEUS source tree, is refused, and an initial commit containing secret-looking files is refused. Discord !dev still uses ODYSSEUS_DEFAULT_REPOSITORY.",
    },
    {
        "id": "project_templates",
        "name": "Project Factory templates",
        "category": "development",
        "status": "available",
        "description": "Generate starter projects for Empty, Python CLI, Python library, FastAPI, static web, React/Vite, Next.js, Expo, Node.js CLI, Go CLI, Godot 4, .NET console and .NET Web API.",
        "limits": "Templates create starter files only. They do not install dependencies or execute code; Git is initialised only when the project is registered for the Developer.",
    },
    {
        "id": "project_memory",
        "name": "Project memory",
        "category": "knowledge",
        "status": "available_with_limits",
        "description": "Save, search, list and delete project notes, and export managed Markdown notes.",
        "limits": "This is project-note memory, not a complete user profile or indexed document knowledge base.",
    },
    {
        "id": "audit_logs",
        "name": "Audit and task events",
        "category": "operations",
        "status": "available",
        "description": "Record and inspect supported task and audit events.",
        "limits": "Not every operating-system, model-server or external Discord event is captured.",
    },
    {
        "id": "dashboard",
        "name": "Web dashboard",
        "category": "interface",
        "status": "available_with_limits",
        "description": "Use the local browser dashboard for Atlas chat, chat history, document attachments, web search and project folders.",
        "limits": "Protected by a single shared admin token (ODYSSEUS_ADMIN_TOKEN) when one is set; there are no individual user accounts. Keep it bound to localhost unless HTTPS and the token are in place.",
    },
    {
        "id": "discord",
        "name": "Discord interface",
        "category": "interface",
        "status": "available_with_limits",
        "description": "Chat with Atlas from Discord. Specialist reviews and development task commands only work when ODYSSEUS_ENABLE_TASKS=true.",
        "limits": "The bot runs as a separate process. Its configuration does not prove that it is currently connected. Approval commands use an approver ID allowlist; other commands need server/channel access restrictions.",
    },
    {
        "id": "health_monitoring",
        "name": "Service health checks",
        "category": "operations",
        "status": "available_with_limits",
        "description": "Check backend and local model-server health endpoints and inspect worker status.",
        "limits": "This is basic health reporting, not full metrics, alerting or distributed tracing.",
    },
    {
        "id": "local_model",
        "name": "Local model connection",
        "category": "models",
        "status": "available_with_limits",
        "description": "Send inference requests to one configured OpenAI-compatible local model endpoint.",
        "limits": "All agents currently share the same model client. A configured endpoint may still be offline.",
    },
    {
        "id": "automations",
        "name": "Automations",
        "category": "automation",
        "status": "available_with_limits",
        "description": "Manual, interval, cron, webhook and task-event triggers with run history, retries, pause/resume, duplicate-run protection, approval gates and audit logging.",
        "limits": "Actions are an allowlist (create_task, summarize_text, record_note); there is no arbitrary shell action. create_task always requires human approval and cannot create worktree-backed tasks. Failure alerts are visible in the API/dashboard audit log, not pushed to Discord or email.",
    },
    {
        "id": "plugins",
        "name": "Plugins and integrations",
        "category": "integrations",
        "status": "planned",
        "description": "A plugin registry with validated manifests, user-granted permissions, enable/disable and audit exists, but no plugin runtime, OAuth or account connectors (GitHub, Gmail, calendar) are implemented.",
        "limits": "Do not claim that an external account is connected or that plugin actions are available. A plugin is only ever 'connected' after a real health check, and nothing performs one yet.",
    },
    {
        "id": "dynamic_delegation",
        "name": "Autonomous agent coordination",
        "category": "agents",
        "status": "planned",
        "description": "Automatic task decomposition, agent selection, delegation, feedback loops and replanning are not fully implemented.",
        "limits": "Current specialist reviews are explicitly initiated.",
    },
    {
        "id": "model_settings",
        "name": "Per-agent model settings",
        "category": "models",
        "status": "available_with_limits",
        "description": "Per-agent endpoint, temperature, max tokens and timeout can be set, validated, persisted, audited and reset through the API.",
        "limits": "Only the llama.cpp provider is supported; endpoints must be loopback/private unless allow-listed. There is no dashboard form yet (API only). The context window is set on the model server.",
    },
    {
        "id": "context_settings",
        "name": "Context usage and controls",
        "category": "models",
        "status": "available_with_limits",
        "description": "The model server's real context window is reported from llama-server, and the Developer keeps prompts inside a configurable budget (ODYSSEUS_CONTEXT_CHARS) with automatic history compaction.",
        "limits": "Per-conversation token usage is not tracked in the UI. Changing the context window requires restarting llama-server with a different -c value.",
    },
    {
        "id": "execution_sandbox",
        "name": "Isolated code execution",
        "category": "security",
        "status": "available_with_limits",
        "description": "Optional Docker sandbox with no network, read-only root, dropped capabilities, CPU/memory/PID limits and saved output artifacts. Build and test checks run automatically after a Developer task and failures are sent back for repair.",
        "limits": "Requires Docker and local images, and is off by default. Dependency installs need ODYSSEUS_SANDBOX_ALLOW_INSTALL=true and run with package scripts disabled. Docker is not a VM-grade boundary; review the daemon configuration.",
    },
    {
        "id": "authentication",
        "name": "Dashboard and API authentication",
        "category": "security",
        "status": "available_with_limits",
        "description": "A shared admin token (ODYSSEUS_ADMIN_TOKEN) protects every /api route; the server refuses to start on a non-loopback host without one. Webhooks use their own per-automation secrets.",
        "limits": "Single shared token: there are no individual user accounts, roles or sessions. Use HTTPS (a reverse proxy) before exposing it beyond a trusted network.",
    },
    {
        "id": "secrets_vault",
        "name": "Secrets vault",
        "category": "security",
        "status": "planned",
        "description": "Encrypted credential storage and scoped secret delivery to plugins are not implemented.",
        "limits": "Do not place credentials in project files, prompts or logs.",
    },
    {
        "id": "automated_backups",
        "name": "Automated backup and restore",
        "category": "reliability",
        "status": "planned",
        "description": "Scheduled database and workspace backups with tested restore procedures are not implemented.",
        "limits": "Create manual backups before upgrades or database migrations.",
    },
    {
        "id": "web_research",
        "name": "Live web research",
        "category": "research",
        "status": "partial",
        "description": "POST /api/research/search runs a DuckDuckGo HTML search and returns results marked untrusted. In dashboard chat the 'Search web' toggle runs this search for the message and gives the result titles, links and snippets to Atlas.",
        "limits": "Only result snippets are used; pages are not opened or read. Atlas cannot decide to search by itself. Unless search results were supplied for a message, do not claim to have searched the internet or verified current external facts.",
    },
]


def _env_flag(name: str) -> bool:
    return os.getenv(name, "false").strip().lower() in {"1", "true", "yes"}


def build_runtime_snapshot(app_state: Any | None = None) -> dict[str, Any]:
    """Return non-secret runtime facts suitable for the API and Jarvis prompt."""

    agent_manager = getattr(app_state, "agent_manager", None) if app_state else None
    registered_agents: list[str] = []
    if agent_manager is not None:
        agents = getattr(agent_manager, "agents", {})
        if isinstance(agents, dict):
            registered_agents = sorted(
                str(getattr(agent, "name", key))
                for key, agent in agents.items()
            )

    worker_manager = getattr(app_state, "worker_manager", None) if app_state else None
    configured_workers = getattr(worker_manager, "worker_count", None)
    workers_running = bool(getattr(worker_manager, "is_running", False))

    allowed_repositories = {
        item.strip()
        for item in os.getenv("ODYSSEUS_ALLOWED_REPOSITORIES", "").split(os.pathsep)
        if item.strip()
    }
    registry = getattr(app_state, "repository_registry", None) if app_state else None
    registered_repositories = set(registry.paths()) if registry is not None else set()

    execution_enabled = _env_flag("ODYSSEUS_ALLOW_CODE_EXECUTION")
    sandbox_enabled = _env_flag("ODYSSEUS_SANDBOX_ENABLED")

    return {
        "registered_agents": registered_agents,
        "worker_pool": {
            "configured_workers": configured_workers,
            "running": workers_running,
        },
        "developer_execution": {
            "enabled": execution_enabled,
            # Project code only ever runs inside the Docker sandbox; there is no
            # host fallback. "isolated" reflects configuration, not a live
            # Docker health check.
            "isolated": execution_enabled and sandbox_enabled,
            "host_fallback": False,
        },
        "sandbox": {
            "enabled": sandbox_enabled,
            "installs_allowed": _env_flag("ODYSSEUS_SANDBOX_ALLOW_INSTALL"),
            "health_checked": False,
        },
        "discord": {
            "configured": bool(os.getenv("DISCORD_BOT_TOKEN")),
            "connection_state": "unknown; bot runs as a separate process",
        },
        # Task workers, automations, Developer and specialist commands.
        "task_engine_enabled": _env_flag("ODYSSEUS_ENABLE_TASKS"),
        "repository_allowlist_count": len(allowed_repositories | registered_repositories),
        "registered_project_repositories": len(registered_repositories),
        "model_endpoint_configured": bool(os.getenv("ODYSSEUS_MODEL_URL")),
        "dashboard_authentication_enabled": bool(
            os.getenv("ODYSSEUS_ADMIN_TOKEN", "").strip()
        ),
    }


def get_capabilities(runtime: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a fresh copy of the capability catalogue and optional runtime facts."""

    return {
        "product": "ODYSSEUS",
        "catalogue_version": 1,
        "purpose": "Local-first multi-agent AI workspace and development assistant",
        "status_guide": {
            "available": "Implemented in this source snapshot.",
            "available_with_limits": "Implemented, but subject to the listed restrictions.",
            "partial": "Only part of the intended workflow is implemented.",
            "planned": "Not implemented. Do not describe it as operational.",
            "unavailable": "No current implementation or connected service.",
        },
        "capabilities": deepcopy(CAPABILITIES),
        "runtime": deepcopy(runtime or {}),
        "safety_rules": [
            "Treat this catalogue as the authoritative description of ODYSSEUS features.",
            "Never claim a capability is operational when its status is planned or unavailable.",
            "Never claim an external account is connected based only on configuration being present.",
            "Never claim a configured service is online without a successful health check.",
            "Never execute arbitrary code or external actions without an explicit permission boundary.",
            "Developer changes remain isolated in task worktrees until a human approves integration.",
            "A Git worktree is not an operating-system security sandbox.",
            "Creating a project template does not install dependencies or run generated code.",
            "Distinguish implemented features, limitations, planned features and unavailable features.",
            "Do not reveal secrets, tokens, environment variable values or private credentials.",
        ],
    }
