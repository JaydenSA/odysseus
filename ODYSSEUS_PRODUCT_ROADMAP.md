# ODYSSEUS Product Roadmap

## Product direction

ODYSSEUS is intended to become a local-first AI workspace: one conversational entry point (Jarvis), specialist agents, project workspaces, software-development workflows, automations, plugins, memory, and an operator dashboard.

The product must report capabilities honestly. The canonical machine-readable catalogue is `app/core/capabilities.py`, exposed at `GET /api/capabilities` and included in Jarvis's system prompt. Status values mean:

- `available`: implemented in this source snapshot.
- `available_with_limits`: implemented with explicit restrictions.
- `partial`: some foundation exists, but the complete user workflow is not present.
- `planned`: not implemented; never describe it as operational.
- `unavailable`: no current implementation or connected service.

## Product areas

### 1. Chat and agent workspace
- Jarvis is the primary assistant and the user's conversational entry point.
- Persisted conversation history and multiple conversations.
- Specialist roster and agent activity/status.
- Explicit delegation records, specialist findings and final synthesis.
- Capability-aware answers: Jarvis should answer "what can you do?" from the capability catalogue and distinguish current abilities from planned ones.

### 2. Projects and software development
- Create independent projects in the local workspace, not only modify ODYSSEUS itself.
- Project templates for Python APIs, web frontends, full-stack applications, CLI tools, libraries, bots and game projects.
- Project metadata: name, description, type, language, framework, repository, active tasks and instructions.
- Git initialization, isolated task worktrees, task branches, diffs, test results and human-approved integration.
- Project-specific memory and instructions.
- Build/test profiles that use explicit allowlists and isolated execution environments.
- Developer must never write outside its assigned worktree. Project creation and file generation must not silently overwrite existing projects.

### 3. Automations
- Automation definitions with name, description, enabled state, trigger, schedule, timezone, action graph and project/agent scope.
- Trigger types: manual, interval/cron, webhook and internal events.
- Run history, logs, retries, pause/resume, next-run display and failure alerts.
- Start with a small allowlisted action set (for example: create a task, run an approved project check, summarize supplied data). Do not provide arbitrary shell execution as a generic automation action.
- Approval policies for external writes, sending messages, deleting data, publishing code and other consequential actions.
- Scheduler must be restart-safe, avoid duplicate concurrent runs, and record every execution.

### 4. Plugins and integrations
- Versioned plugin manifest, schemas, declared permissions, health status and install/uninstall lifecycle.
- Plugin SDK and Developer-generated plugin scaffolds with tests and documentation.
- Read-only integrations first; write scopes are separate permissions.
- OAuth or provider-native authorization; tokens encrypted at rest and never exposed to agents, logs or dashboard HTML.
- Initial candidates: GitHub, Gmail, calendar, local files and web search. A plugin is not "connected" until a live credential/health check confirms it.
- Every plugin call is audited and subject to user-configured approval rules.

### 5. Settings and model management
- Per-agent provider, model, endpoint, context allocation, temperature, output limit and timeout.
- Shared local model server and optional per-agent model endpoints.
- Model discovery and health checks; no secret values returned to the frontend.
- Context window is constrained by the actual model server and available VRAM/RAM. UI must display server-reported capacity and distinguish configured context from currently used context.
- Context remaining should be estimated from actual token counts when available; never invent a percentage.
- Settings changes validated, persisted, audited and applied safely. Model-server context changes may require a restart and must be clearly explained.

### 6. Dashboard
- ChatGPT-like application shell: persistent sidebar, new chat, recent conversations, responsive layout and clear chat composer.
- Primary areas: Chat, Projects, Automations, Plugins, Tasks & Reviews, Chat History, Settings.
- Settings sections: General, Agents & Models, Context, Memory, Permissions, Connections, Appearance and Diagnostics.
- Capability states and system health are visible; unavailable controls must not masquerade as working features.

## Safety and reliability requirements
- Local-first by default; external network access is opt-in and per-plugin.
- Do not store provider credentials in project files or environment variables readable by agents.
- Human approval before Git integration, sending external messages, publishing, destructive actions or granting new permissions.
- Isolate execution in a disposable container/VM with resource, filesystem and network limits before enabling arbitrary test/build commands.
- Keep audit events for task, automation, plugin, settings and approval activity.
- Back up the SQLite database before schema migrations; use additive migrations and test rollback/recovery.
- Use a clean Git checkpoint before each major milestone. Do not commit or push automatically.

## Delivery sequence
1. **Workspace foundation:** capability catalogue, project registry, dashboard shell, chat history, task/review navigation and accurate system/settings visibility. Completed in this snapshot.
2. **Project factory:** initial template catalogue and safe local scaffolding for Empty, Python CLI, Python library, FastAPI, static web, React/Vite, Next.js, Expo mobile, Node.js CLI, Go CLI, Godot 4, .NET console and .NET Web API projects are implemented. Git initialization, project-specific Developer provisioning, project instructions and broader framework templates remain outstanding.
3. **Execution sandbox:** isolated build/test execution, resource limits, explicit network policy, test artifacts and automated repair loops.
4. **Automation engine:** definitions, scheduler, run history, idempotency, approval gates and safe action catalogue.
5. **Plugin platform:** plugin manifest/SDK, permission model, secret vault integration, connection lifecycle and first read-only GitHub/Gmail integrations.
6. **Agent/model settings:** per-agent model routing, context reporting, validated settings persistence and restart-safe application.
7. **Advanced orchestration:** Jarvis delegation planner, QA feedback loops, multi-project work queues and automation-assisted project maintenance.

## Current snapshot caveats
Implemented since the original snapshot: the automation scheduler, per-agent model settings (API and dashboard form), server-reported context window, the Docker execution sandbox with an automatic build/test/repair loop, a shared admin token, and Developer repository registration for project workspaces (Git initialisation with an initial commit plus a stored allowlist).

Still not implemented: plugin runtime/OAuth connectors, a secret vault, individual user accounts, true token streaming, push alerts, Obsidian sync, dynamic delegation, scheduled backups and context-window mutation (the window is set on llama-server). The project factory does not install dependencies or execute generated code. `app/core/capabilities.py` is the authoritative status list; the dashboard marks unfinished areas as planned rather than presenting mock controls.

## Capability-awareness milestone update

The capability catalogue is now runtime-aware and covers the existing product
surface as well as planned and unavailable features. It is exposed through
`GET /api/capabilities`, consumed by the dashboard, and refreshed in Jarvis's
system context before each dashboard chat request. Runtime facts are limited
to non-secret information. At the time of that milestone the catalogue warned that code execution
was not isolated and dashboard authentication was absent (both since
implemented, see the caveats above); Discord connection state
cannot be inferred from a configured token, and live web research was
unavailable (now `partial`: an API endpoint exists, agents cannot call it).

This is a capability-reporting improvement, not implementation of the
features marked `planned` or `unavailable`.
