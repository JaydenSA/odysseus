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
        "name": "Jarvis chat",
        "category": "conversation",
        "status": "available",
        "description": "Chat with Jarvis through the local model endpoint.",
        "limits": "Requires the configured local model server to be running.",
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
        "description": "Developer can read and modify files in an assigned Git worktree, inspect changes and prepare task commits.",
        "limits": "Python syntax compilation is available. Arbitrary test execution is controlled by ODYSSEUS_ALLOW_CODE_EXECUTION and is not isolated from the host OS.",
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
        "description": "Create, list and inspect independent local project folders.",
        "limits": "New projects are not automatically connected to Git or provisioned as Developer repositories.",
    },
    {
        "id": "project_templates",
        "name": "Project Factory templates",
        "category": "development",
        "status": "available",
        "description": "Generate starter projects for Empty, Python CLI, Python library, FastAPI, static web, React/Vite, Next.js, Expo, Node.js CLI, Go CLI, Godot 4, .NET console and .NET Web API.",
        "limits": "Templates create starter files only. They do not install dependencies, execute code or initialise Git.",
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
        "description": "Use the local browser dashboard for chat, projects, tasks, reviews, memory and system information.",
        "limits": "The dashboard and API do not currently implement user authentication. Keep them bound to localhost.",
    },
    {
        "id": "discord",
        "name": "Discord interface",
        "category": "interface",
        "status": "available_with_limits",
        "description": "Use Discord commands for Jarvis conversations, specialist reviews and development task workflows.",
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
        "status": "planned",
        "description": "Scheduled and event-driven workflows with run history, retries and approval gates are not implemented.",
        "limits": "Do not claim that ODYSSEUS can schedule or run automations.",
    },
    {
        "id": "plugins",
        "name": "Plugins and integrations",
        "category": "integrations",
        "status": "planned",
        "description": "A permissioned plugin runtime and secure GitHub, Gmail or other account connections are not implemented.",
        "limits": "Do not claim that an external account is connected or that plugin actions are available.",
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
        "name": "Per-agent model selection",
        "category": "models",
        "status": "planned",
        "description": "Agents cannot yet have independently configured model providers, models and inference settings.",
        "limits": "Agents share one local model client.",
    },
    {
        "id": "context_settings",
        "name": "Context usage and controls",
        "category": "models",
        "status": "planned",
        "description": "Reliable token-usage reporting and safe context-window changes are not implemented.",
        "limits": "The context size is currently configured on the model server.",
    },
    {
        "id": "execution_sandbox",
        "name": "Isolated code execution",
        "category": "security",
        "status": "planned",
        "description": "A hardened disposable container or VM execution backend with filesystem, network and resource limits is not implemented.",
        "limits": "A Git worktree is not a security sandbox. Do not treat host-process execution as isolated.",
    },
    {
        "id": "authentication",
        "name": "Dashboard and API authentication",
        "category": "security",
        "status": "planned",
        "description": "User authentication, session management and API authorisation are not implemented.",
        "limits": "Keep the backend and dashboard on localhost. Do not expose them to a network.",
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
        "status": "unavailable",
        "description": "Researcher can analyse information supplied to it but has no live web-search tool.",
        "limits": "Do not claim to have searched the internet or verified current external facts.",
    },
]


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

    allowed_repositories = [
        item.strip()
        for item in os.getenv("ODYSSEUS_ALLOWED_REPOSITORIES", "").split(os.pathsep)
        if item.strip()
    ]

    return {
        "registered_agents": registered_agents,
        "worker_pool": {
            "configured_workers": configured_workers,
            "running": workers_running,
        },
        "developer_execution": {
            "enabled": os.getenv("ODYSSEUS_ALLOW_CODE_EXECUTION", "false").lower()
            in {"1", "true", "yes"},
            "isolated": False,
        },
        "discord": {
            "configured": bool(os.getenv("DISCORD_BOT_TOKEN")),
            "connection_state": "unknown; bot runs as a separate process",
        },
        "repository_allowlist_count": len(allowed_repositories),
        "model_endpoint_configured": bool(os.getenv("ODYSSEUS_MODEL_URL")),
        "dashboard_authentication_enabled": False,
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
