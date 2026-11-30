# ODYSSEUS — consolidated workflow implementation

This source bundle extends the existing ODYSSEUS project while preserving the
existing SQLite database file and Git worktree lifecycle.

## What's included

### Step 7.5 — Developer task workflow
- Task registration can create a dedicated `odysseus/<task-id>` worktree.
- A task is assigned to the queue only after its worktree has been registered.
- Developer receives bounded JSON tool calls for listing, reading, and writing
  files inside that worktree.
- File writes reject traversal, symlinks, environment files, Git metadata,
  virtual environments, and files larger than 1 MB.
- On completion, changes are committed on the task branch, never the original branch.

### Step 7.6 — Human approval and Git integration
- Review endpoint returns the branch status and diff from the recorded base.
- Approval checks that the original repository is clean, remains on the
  recorded original branch, and has not moved since task creation.
- Approved changes are merged with a non-fast-forward merge.
- Failed merges are aborted; worktree is retained.
- Rejected worktrees and branches are retained.
- Accepted worktrees can be cleaned up separately; task branch remains.

### Step 8 — Autonomous Developer
- Uses the configured local OpenAI-compatible model endpoint.
- Tool-call loop is bounded to 12 steps.
- Developer can only use explicit file tools and the restricted check tool.
- Test execution is disabled by default. When enabled, only `pytest`,
  `unittest`, and `py_compile` are exposed.

**Important security limitation:** a Git worktree is version-control isolation,
not an operating-system security sandbox. Enabling test execution runs Python
code as the same WSL/Linux user that runs ODYSSEUS. The subprocess receives a
reduced environment and has a timeout, but it is not network- or filesystem-
sandboxed. Keep `ODYSSEUS_ALLOW_CODE_EXECUTION=false` unless you accept that
risk. Do not run ODYSSEUS as root.

### Step 9 — Discord development commands
- `!dev <description>` creates a Developer task.
- `!ask <specialist> <question>` asks one specialist; multi-word names such as `QA Engineer` are supported.
- `!review-all <question>` runs the four specialist reviews and asks Jarvis to synthesize completed findings.
- `!tasks`, `!task <id>`, and `!review <id>` inspect work.
- `!approve <id>` and `!reject <id>` require the Discord user ID to be listed
  in `ODYSSEUS_DISCORD_APPROVER_IDS`.
- If `ODYSSEUS_DEFAULT_REPOSITORY` is configured, `!dev` creates a worktree.
  Otherwise the task is analysis-only.

### Step 10 — Web dashboard
- Open `http://127.0.0.1:8000/dashboard`.
- Create tasks, inspect task state, review diffs, approve/reject, and add notes.
- Dashboard actions call the local API.

### Step 11 — Persistent memory
- Project notes are stored in SQLite in `project_memory`.
- Memory can be added, searched, listed, and deleted through the API.
- Developer task context retrieves matching project notes.
- Markdown export writes under `<ODYSSEUS_MEMORY_DIR>/ODYSSEUS/<project>.md`.
  It refuses to overwrite an existing note unless it contains the ODYSSEUS
  managed-file marker.

### Step 12 — Multi-agent orchestration
- Adds Researcher, QA Engineer, Project Manager, and Security Reviewer agents.
- Existing request routing, task queue, worker pool, and Jarvis coordination
  are retained.
- `POST /api/agents/review` runs selected specialists concurrently and asks
  Jarvis to synthesize their findings. Failed or cancelled specialists are
  reported separately and are excluded from the synthesis evidence.
- Specialists currently provide model-based analysis; they do not have
  autonomous external research or separate execution tools.

### Step 13 — Reliability and security foundations
- Existing interrupted-task recovery, retry limits, cancellation, worker
  supervision, and Git cleanup safeguards are retained.
- Adds audit events and a task-event schema.
- Developer tools enforce path restrictions and bounded file sizes.
- Repository roots must be explicitly allowlisted.

## Configuration

1. Copy `.env.example` to `.env`.
2. Set `ODYSSEUS_MODEL_URL` to your local model server.
3. Set `ODYSSEUS_ALLOWED_REPOSITORIES` to exact absolute WSL paths ODYSSEUS
   may work on. Separate multiple roots with `:`.
4. Set `ODYSSEUS_DEFAULT_REPOSITORY` for Discord `!dev` tasks.
5. Optionally set `ODYSSEUS_MEMORY_DIR` to your Obsidian vault directory.
6. Add your Discord bot token locally and list approver Discord IDs.
7. Leave `ODYSSEUS_ALLOW_CODE_EXECUTION=false` initially.

Do not commit `.env`. Never paste bot tokens or other secrets into chat.

## New configuration (reliability, sandbox, auth)

| Variable | Default | Purpose |
|---|---|---|
| `ODYSSEUS_ADMIN_TOKEN` | unset | Required for `/api` when binding beyond localhost |
| `ODYSSEUS_MODEL_TIMEOUT` | 600 | Seconds per model request |
| `ODYSSEUS_CONTEXT_CHARS` | 24000 | Developer prompt budget (keep below the model context) |
| `ODYSSEUS_PLANNER` | auto | Split long tasks into steps (`auto`, `always`, `off`) |
| `ODYSSEUS_STEP_TOOL_STEPS` | 15 | Tool steps per plan step |
| `ODYSSEUS_GATE_ROUNDS` | 3 | Repair rounds when the completeness review fails |
| `ODYSSEUS_VERIFY_ROUNDS` | 4 | Repair rounds while build/tests or completeness checks fail (max 10); tasks still failing end as `needs_fix` |
| `ODYSSEUS_SANDBOX_ALLOW_INSTALL` | false | Allow network for `npm install --ignore-scripts` / `pip --only-binary` |
| `ODYSSEUS_ALLOWED_MODEL_HOSTS` | unset | Extra hosts allowed as per-agent model endpoints |

New endpoints: `/api/automations*`, `/hooks/<id>`, `/api/settings/agents*`,
`/api/settings/model`, `/api/plugins*`.

## Start

Activate the existing virtual environment, install `requirements.txt` if
needed, then start the API from the project root:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run the Discord bot separately if required:

```bash
python bot.py
```

Keep the API bound to `127.0.0.1`. Do not expose the dashboard/API publicly;
this version does not implement user authentication.

## Developer task lifecycle

1. Create a task with `repository_path` set to an allowlisted repository.
2. ODYSSEUS creates a worktree outside the original repository and only then
   assigns the task to Developer.
3. Developer reads/writes files inside that worktree and commits on its branch.
4. The task moves to Git review when a commit is created.
5. Review the diff in the dashboard or `GET /api/tasks/<id>/review`.
6. Approve via `POST /api/tasks/<id>/approve` or reject via
   `POST /api/tasks/<id>/reject`.
7. After approval, optional cleanup is available at
   `POST /api/tasks/<id>/cleanup`.

## API additions

- `POST /api/tasks` accepts optional `repository_path`.
- `POST /api/tasks/{task_id}/workspace`
- `GET /api/tasks/{task_id}/review`
- `POST /api/tasks/{task_id}/approve`
- `POST /api/tasks/{task_id}/reject`
- `POST /api/tasks/{task_id}/cleanup`
- `GET /api/agents`
- `POST /api/agents/review` (parallel specialist analysis + Jarvis synthesis)
- `GET /api/system`
- `GET|POST /api/memory`
- `GET /api/memory/search?q=...`
- `DELETE /api/memory/{memory_id}`
- `POST /api/memory/export?project=...`
- `GET /api/audit`
- `GET /api/tasks/{task_id}/events`

## Database safety

The implementation adds tables with `CREATE TABLE IF NOT EXISTS`. It does not
delete or recreate `odysseus.db`, existing tasks, executions, messages, or
Discord conversation mappings. Back up the database before applying any
application update as a normal precaution.

## Product direction and control-centre foundation

See `ODYSSEUS_PRODUCT_ROADMAP.md` for the planned local-first workspace architecture, including general software projects, safe automations, a permissioned plugin platform, per-agent model settings, context reporting and the delivery sequence.

The dashboard has been redesigned around Chat, Projects, Automations, Plugins, Tasks & Reviews, Chat History and Settings. Project folders can be created and listed through the new `/api/projects` endpoints. `GET /api/capabilities` provides an honest feature catalogue, which is also included in Jarvis's system prompt so it can distinguish available, limited, partial, planned and unavailable features. Automation execution, external plugin connections and dynamic model/context settings are intentionally labelled as not yet implemented.

## Project Factory

The dashboard Projects view supports these starter templates: Empty workspace, Python CLI, Python library, FastAPI service, static website, React + Vite, Next.js, Expo mobile, Node.js CLI, Go CLI, Godot 4 game, .NET console app and .NET Web API.

The API exposes `GET /api/project-templates`. Create a project with `POST /api/projects` and a JSON body such as `{"name":"my-api","template":"fastapi"}`. Omitting `template` preserves compatibility and creates an empty workspace. Project metadata is stored in `odysseus-project.json`.

The factory only writes starter files. It does not install packages, run generated code, initialise Git or start a Developer task. Those require the later execution sandbox and project lifecycle milestones.

## Capability awareness update

The capability catalogue is the canonical feature inventory used by the
`GET /api/capabilities` endpoint, the dashboard and Jarvis. It now covers
conversation history, agent and review workflows, task management, the worker
queue, Git review, project workspaces and templates, project memory, audit
events, dashboard and Discord interfaces, local model use, health checks, and
planned or unavailable capabilities.

The catalogue records an implementation status and explicit limitations for
each capability. The API also reports non-secret runtime facts, including the
registered agent names, configured/running worker pool, whether Developer code
execution is enabled, whether a Discord token is configured, and the number of
allowlisted repositories. It does not expose token values or claim that a
separate Discord process is online merely because it is configured.

Jarvis refreshes this information before every dashboard chat request. It must
use the catalogue as its authority, must not describe planned or unavailable
features as operational, and must distinguish configuration from verified
service availability. This improves capability awareness; it does not add the
planned automation, plugin, sandbox, authentication or model-management
features themselves.
