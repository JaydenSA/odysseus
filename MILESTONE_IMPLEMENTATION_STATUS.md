# ODYSSEUS milestone implementation status

This archive is a development continuation of the uploaded capability-awareness
snapshot. It does not contain the user's `.env`, SQLite database, `.git`,
virtual environment, logs, or worktrees.

## Added in this package

### 1. Service lifecycle
- `scripts/start.sh`, `scripts/stop.sh`, `scripts/status.sh`
- PID tracking, duplicate-start protection, log output and HTTP readiness check.
- Backend binds to localhost by default.

### 2. Database backup and restore
- `scripts/backup.sh` and `scripts/restore.sh`
- SQLite online backup API and integrity check.
- Restore validates the source and creates a pre-restore backup.

### 3. Isolated execution foundation
- Docker-only execution backend in `app/core/sandbox.py`.
- Read-only container root, no capabilities, no-new-privileges, PID/memory/CPU
  limits, timeout, and network disabled by default.
- Developer test execution routes through Docker. It deliberately refuses to
  fall back to host execution when Docker is unavailable.
- This is a baseline sandbox, not a complete hardened VM. Review Docker daemon
  trust, mount permissions and resource limits before enabling it.

### 5. OpenAI-compatible API foundation
- `GET /v1/models`
- `POST /v1/chat/completions`
- Optional bearer-key validation via `ODYSSEUS_API_KEYS`.
- `stream=true` emits compatible SSE chunks after the local model completes.
  This is response chunking, not true token-by-token model streaming.
- Usage counts are zero placeholders because the current local client does not
  report token usage. Do not use them for billing or quota accounting.

### 6. Live research foundation
- `POST /api/research/search` uses DuckDuckGo HTML search via the existing
  aiohttp dependency.
- Search output is explicitly marked untrusted.
- This endpoint is not yet wired into every agent's autonomous tool loop.

## Still outstanding; not represented as completed
- Full authentication and permission scopes for the dashboard and all `/api`
  routes. API keys currently protect `/v1` only.
- True token streaming from the local inference server and real token metrics.
- Automatic dependency installation and Developer repository registration for
  every generated project.
- Dynamic autonomous research tool use by all agents.
- Full Obsidian vault sync for conversations, plans, tasks and project events.
  Existing managed project-memory Markdown export remains available.
- Full monitoring, alerting, metrics, configurable per-agent model routing,
  automation scheduler, plugin runtime and secret vault.
- Full integration, load, recovery and security validation on the target WSL
  installation.

## First-run instructions
1. Extract to a new directory, not over the existing repository.
2. Copy `.env.example` to `.env` and set local paths and model URL.
3. Install requirements in a Python virtual environment.
4. Start with `./scripts/start.sh`.
5. Check `./scripts/status.sh`.
6. Back up with `./scripts/backup.sh`.
7. Do not enable sandbox execution until Docker is installed and tested.
8. The API remains local by default. Do not bind to `0.0.0.0` without adding
   full authentication and network controls.
