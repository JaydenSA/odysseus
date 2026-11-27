# ODYSSEUS project review

## Scope

Reviewed the uploaded source snapshot, including the FastAPI application, agents,
orchestration, task lifecycle, Git worktree management, Developer tools, SQLite
database layer, Discord bot, dashboard, documentation, and tests.

The uploaded ZIP also contained an old implementation TAR, its Windows
`Zone.Identifier`, an empty root Python cache directory, and a database backup.
Those artifacts were excluded from this review and from the reviewed delivery.
The database backup was not opened or modified.

## Corrections included in this delivery

1. **Discord `!ask` multi-word names** — fixed parsing so `QA Engineer`,
   `Project Manager`, and `Security Reviewer` are recognized as complete
   specialist names.
2. **Parallel-review failure diagnostics** — failures now include the exception
   type and message, and the backend logs the traceback.
3. **Honest synthesis** — Jarvis receives completed findings separately from
   failed/cancelled specialists and is explicitly told not to attribute
   agreement or findings to unavailable agents. If all specialists fail,
   synthesis is skipped.
4. **Empty specialist selection** — an explicit empty list is rejected rather
   than silently selecting all default specialists.
5. **Dashboard output escaping** — task status and assignment metadata are
   escaped before insertion into dashboard HTML.
6. **Duplicate import cleanup** — removed the duplicate Pydantic import in the
   workflow API module.
7. **Regression tests** — added tests for specialist command parsing, empty
   selection, failed agents, cancellation, and partial specialist results.
8. **Safe Developer syntax checks** — Python files written by Developer are
   automatically compiled before a task commit. This uses Python's compiler
   without executing the file; syntax errors are returned to Developer for
   correction. The same check is available while test execution is disabled.
9. **Qwen-style tool-call parsing** — Developer tool calls tolerate Qwen
   `<think>` sections and fenced JSON responses.

## Verification

- 11 focused Developer toolbox/executor tests passed after the self-development
  improvements.
- Additional focused regression tests are included for the reviewed changes.
- Python compilation passed for `app`, `tests`, and `bot.py`.
- Dashboard JavaScript passed `node --check`.
- The user previously ran the original full suite: 78 tests passed before these
  corrections.
- The updated snapshot contains 93 discovered test methods. A full-suite run
  in this inspection environment could not import 20 test modules because
  `aiosqlite` is not installed here. The full suite must be rerun in the user's
  existing virtual environment; no full-suite pass is claimed for this snapshot.

## Remaining limitations and recommendations

### High priority: keep the API and dashboard local

There is no user authentication or authorization layer on the FastAPI routes
or dashboard. The implementation is intended for a single-user local setup.
Keep Uvicorn bound to `127.0.0.1`; do not expose port 8000 to a LAN, reverse
proxy, or public internet without adding authentication and authorization.

### High priority: keep Developer command execution disabled

`ODYSSEUS_ALLOW_CODE_EXECUTION=false` is the correct default. If enabled,
the Developer can run project tests as the same operating-system user that
runs ODYSSEUS. A Git worktree and a reduced environment are not an OS sandbox.
The subprocess is not isolated from the host filesystem or network.

### Discord access

Only `!approve` and `!reject` use `ODYSSEUS_DISCORD_APPROVER_IDS`. Other
commands, including task creation and diff inspection, are available to
anyone who can message the bot. Keep the bot in a private server or otherwise
restrict who can interact with it. Diff inspection may reveal source code.

### Specialist delegation is still explicit, not autonomous

The specialist agents and parallel-review endpoint are implemented. The
normal Jarvis chat prompt says it can delegate, but the current normal chat
route does not itself invoke specialists. Use `!ask`, `!review-all`, or the
dashboard's parallel-review control for specialist analysis. A dynamic
coordinator that chooses agents, delegates, checks results, and replans is
not yet implemented.

### Researcher limitations

Researcher currently analyzes the prompt and context supplied to it. It does
not have a web-browsing tool or independent external-source retrieval.

### Parallel model capacity

Parallel review can send several completions to the local model server at
once. The current code does not have a global model-request concurrency limit.
If specialist failures continue after the improved diagnostics, use the
exception details in the backend log to determine whether the model server is
rejecting, timing out, or otherwise failing requests before changing model
concurrency settings.

### Further engineering work

- Add a configurable Discord user/server allowlist for non-approval commands.
- Add authentication/authorization before any remote dashboard/API access.
- Add a global model-request semaphore and load tests if local inference
  saturation is confirmed by logs.
- Add cross-process atomic approval/rejection claims if ODYSSEUS is ever run
  with multiple Uvicorn workers or multiple backend processes.
- Add end-to-end tests using the actual local model and a disposable Git
  repository; the unit suite cannot prove model quality or real Discord
  delivery.
- Developer can now run a non-executing Python syntax compilation check while
  code execution remains disabled. The executor also automatically syntax-
  checks changed Python files before committing and asks the model to repair
  syntax errors. Pytest and unittest remain disabled because they execute
  repository code as the backend operating-system user.
- `SELF_DEVELOPMENT_GUIDE.md` documents the Discord workflow and the current
  safety/verification boundaries.


## Project factory milestone

Added a fixed local template catalogue and project scaffolding for Empty, Python CLI, Python library, FastAPI, static web, React/Vite, Next.js, Expo mobile, Node.js CLI, Go CLI, Godot 4, .NET console and .NET Web API projects. The API exposes `GET /api/project-templates` and accepts an optional `template` field on `POST /api/projects`. Existing clients that send only `name` continue to create an empty workspace.

Project generation creates a new directory, writes a metadata manifest and starter files, and removes the new directory if generation fails. It does not install packages, initialise Git, execute generated code or grant Developer access. The dashboard project form now offers the template catalogue and shows template metadata.

Added seven focused ProjectFactory tests. Full integration testing still requires running the complete suite in the user's WSL environment with the project's pinned dependencies.

## Expanded project template catalogue

Expanded the Project Factory to include Python library, React/Vite, Next.js, Expo mobile, Go CLI, Godot 4 and .NET Web API starters. The catalogue now has 13 options including the empty workspace. Added parser checks for generated JSON, TOML, XML and Python files, plus API compatibility tests.

Verification for this milestone: 17 focused tests passed, Python compilation passed, and dashboard JavaScript syntax passed. The full test discovery run could not complete in this environment because `aiosqlite` is unavailable. No generated template dependencies were installed and no generated project code was executed.
