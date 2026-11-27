# ODYSSEUS Steps 7.5–13 — implementation manifest

## Delivery contents

This archive is a complete source snapshot based on the archive you uploaded.
It is intended to be extracted over `~/LocalAI-Bridge`.

- 12 existing files updated.
- 14 new files added.
- No files removed.
- `odysseus.db`, `.env`, `.venv`, `.git`, logs, and worktrees are not included.
- Database changes are additive migrations and use `CREATE TABLE IF NOT EXISTS`.

## Implemented areas

- **7.5:** worktree-backed task registration, queue eligibility only after workspace setup, bounded Developer file tools, per-task branch commits, tool-event records.
- **7.6:** diff inspection, approval/rejection, original branch + base commit checks, non-fast-forward merge, merge-abort recovery, retained rejected worktrees, explicit accepted-worktree cleanup.
- **8:** local-model JSON tool loop, path/symlink/secret-file restrictions, bounded file sizes, restricted test/compile commands, code execution disabled by default.
- **9:** Discord `!dev`, `!tasks`, `!task`, `!review`, `!approve`, and `!reject`; approver ID allowlist.
- **10:** local browser dashboard for tasks, review, approval, cleanup, system status, parallel review, and memory notes.
- **11:** SQLite project memory, search, deletion, Developer context retrieval, guarded Markdown export to an Obsidian vault.
- **12:** Researcher, QA Engineer, Project Manager, and Security Reviewer agents; concurrent specialist review with Jarvis synthesis.
- **13:** additive audit/task-event tables, startup recovery retained, worker supervision retained, explicit repository allowlist, bounded tools and command execution.

## Verification performed in this inspection environment

- Python `compileall`: passed.
- Dashboard JavaScript `node --check`: passed.
- 59 focused unit tests passed across:
  - existing GitManager tests (40)
  - existing Git cleanup tests (6)
  - Developer toolbox tests (6)
  - Developer executor tests (1)
  - approval/integration test (1)
  - memory manager tests (2)
  - worktree rollback test (1)
  - parallel orchestration tests (2)

**The full existing test suite was not run here.** This inspection runtime does
not have `aiosqlite` or `discord.py` installed, and package downloads are
unavailable. The original project requirements include those dependencies;
run the full suite in your existing project virtual environment before
accepting this milestone.

## Explicit limitations / safety boundaries

- A Git worktree is not an OS/container sandbox. The agent's file tools are
  confined to the worktree, but Python test execution is not fully isolated
  from the host filesystem or network.
- `ODYSSEUS_ALLOW_CODE_EXECUTION` defaults to `false`. With it disabled, the
  Developer can still edit and commit files but cannot run checks.
- The dashboard/API has no user authentication in this version. Keep Uvicorn
  bound to `127.0.0.1`; do not expose it publicly.
- Specialist agents currently use the local model and supplied context. They
  do not have web browsing or independent external research tools.
- Parallel specialist review is implemented; a fully autonomous long-running
  coordinator with dynamic delegation/replanning is not.
- Discord uses commands rather than interactive approval buttons.
- Existing tasks created before this update do not have the new
  `git_original_branch` value. Approval intentionally refuses those legacy
  worktrees until they are recreated with the new registration workflow.

## Recommended application order

1. Back up `odysseus.db`.
2. Create a new Git feature branch.
3. Extract this archive over the project root.
4. Add the new non-secret settings from `.env.example` to your existing `.env`;
   preserve your existing Discord token.
5. Start the API and let the additive database migrations run.
6. Run the complete project test suite in the existing virtual environment.
7. Test with a disposable Git repository before connecting the Developer to
   your main working repository.


## Review corrections applied

A project-wide review of the uploaded source snapshot identified and corrected
these concrete issues:

- Discord `!ask` parsing previously split the command into at most three
  tokens but attempted to parse multi-word specialist names as four tokens.
  Parsing now matches the longest configured specialist name, so commands
  such as `!ask QA Engineer ...` and `!ask Project Manager ...` work.
- Parallel review previously returned blank exception messages for some
  model/client failures and could misclassify cancellation results. Failures
  now include the exception type and a useful message, with full traceback
  details written to the backend log.
- Jarvis synthesis now receives completed findings separately from failed or
  cancelled specialists. It is explicitly instructed not to attribute
  agreement or findings to unavailable specialists. If every specialist
  fails, synthesis is skipped and a truthful failure summary is returned.
- An explicitly empty specialist list is now rejected instead of silently
  launching the default four agents.
- Dashboard task status fields are HTML-escaped before being inserted into
  the page, preventing stored task metadata from being interpreted as markup.
- Added focused tests for specialist command parsing and partial/failed/
  cancelled parallel reviews.

## Verification status after review corrections

- 12 focused tests passed in the review environment (parallel-review and
  Discord parser tests).
- Python compilation passed for the application, tests and Discord bot.
- Dashboard JavaScript passed `node --check`.
- The full test suite was not rerun in this review environment because
  `aiosqlite` and `discord.py` are not installed here. The user previously
  ran 78 tests successfully before these review corrections. Run the full
  suite again in the project's existing virtual environment before accepting
  the updated snapshot.

## Project Factory milestone

Added a fixed project-template catalogue and local scaffolding for:

- Empty workspace
- Python CLI
- Python library
- FastAPI service
- Static website
- React + Vite
- Next.js
- Expo mobile app
- Node.js CLI
- Go CLI
- Godot 4 game
- .NET console app
- .NET Web API

The API now exposes `GET /api/project-templates`. `POST /api/projects` accepts an optional `template` field. Existing requests containing only `name` remain compatible and create an empty workspace. Project listing includes template metadata.

The dashboard project form now loads the template catalogue and displays the selected template on project cards. Generated projects include a metadata manifest and `.gitignore` where appropriate. The factory does not install dependencies, initialise Git, execute generated code or automatically grant Developer access.

## Project Factory verification

- 17 focused tests passed, including API tests for template listing, project creation, legacy request compatibility, duplicate handling and invalid templates.
- Generated JSON, TOML, XML and Python starter files passed parser checks.
- Python `compileall` passed.
- Dashboard JavaScript passed `node --check`.
- The complete suite could not finish in this inspection environment because `aiosqlite` is not installed. Run it in the project's existing virtual environment before accepting the update.

## Capability-awareness update

- Expanded the central catalogue to 26 named capabilities spanning existing,
  limited, planned and unavailable functionality.
- Added explicit descriptions and limitations for every capability.
- Added non-secret runtime reporting for registered agents, worker state,
  Developer execution configuration, Discord configuration, repository
  allowlist count and authentication status.
- Updated `GET /api/capabilities` to return runtime facts.
- Updated Jarvis to refresh the capability catalogue before each dashboard
  chat request and to treat it as authoritative.
- Added regression tests for catalogue completeness, unique IDs, honest status
  values, runtime reporting, defensive copies, the API endpoint and per-chat
  capability refresh.
- Restored `.env.example` to the delivery archive. It contains placeholders,
  not real credentials.

Verification in this environment:

- Capability tests: 8 passed.
- Project Factory tests: 8 passed.
- Control-centre API tests: 7 passed.
- Chat capability-refresh API test: 1 passed.
- Python compilation: passed.
- Dashboard JavaScript syntax: passed.
- Full suite: not verified here because `aiosqlite` and `discord.py` are not
  installed in this runtime. Run the complete suite in the existing WSL virtual
  environment before accepting this snapshot.
