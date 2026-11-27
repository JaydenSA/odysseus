# ODYSSEUS Production Readiness

**Current status: NOT PRODUCTION READY**

This document records the current source snapshot. A feature is not considered
production-ready merely because its code or unit tests exist. End-to-end checks,
security controls and recovery procedures must also be verified.

## Existing functionality in this snapshot

- Local-model chat through one OpenAI-compatible endpoint.
- SQLite-backed conversation history.
- Jarvis and five specialist roles: Developer, Researcher, QA Engineer,
  Project Manager and Security Reviewer.
- Explicit parallel specialist reviews and synthesis.
- Background task queue, worker supervision, task recovery, retry and
  cancellation workflows.
- Developer file changes in registered Git worktrees.
- Git diff review and human-approved integration.
- Project memory notes, search, deletion and managed Markdown export.
- Task events and supported audit records.
- Local dashboard and Discord command interface.
- Project workspaces and 13 starter templates.
- Backend and local model-server health endpoints.
- Central capability catalogue exposed by `GET /api/capabilities`.

## Changes in this milestone

- Expanded capability inventory to 26 entries.
- Added an explicit status and limitations explanation for every capability.
- Added non-secret runtime reporting for registered agents, worker state,
  Developer execution configuration, Discord token configuration,
  repository allowlist count and dashboard authentication state.
- Updated the capability API to return runtime information.
- Updated Jarvis to refresh its capability catalogue before each dashboard chat
  request, including requests initiated by the Discord bot through that API.
- Strengthened Jarvis instructions to distinguish implemented, limited,
  planned and unavailable capabilities, and configuration from live service
  availability.
- Added regression tests for catalogue completeness, runtime reporting,
  defensive copies, Jarvis prompt content and the API endpoint.
- Restored `.env.example` to the delivery archive. It contains placeholders
  only.

## Known production blockers

1. Dashboard and API authentication and authorisation are not implemented.
   Keep the service bound to `127.0.0.1`.
2. Arbitrary project tests and builds do not have a hardened execution sandbox.
   A Git worktree is not an OS security boundary. Keep code execution disabled.
3. Automated backup and tested restore workflows are not implemented.
4. Automation scheduling, triggers, run history and approval policies are not
   implemented.
5. The plugin runtime, OAuth lifecycle, encrypted secrets storage and external
   integrations are not implemented.
6. Per-agent model selection and reliable context token accounting are not
   implemented.
7. Jarvis does not yet autonomously select agents, delegate, evaluate results
   and re-plan during normal chat.
8. Discord command access restrictions need broader server/channel/user
   controls. Approval allowlisting alone does not restrict every command.
9. The full test suite has not been verified against the latest snapshot in
   this environment because `aiosqlite` and `discord.py` are missing here.
10. Full end-to-end tests against the user's WSL services, local model,
    disposable Git repositories and live Discord bot remain outstanding.
11. Load, concurrency, failure-recovery and security testing remain
    outstanding.

## Verification for this milestone

- Capability unit tests: 8 passed.
- Project Factory unit tests: 8 passed.
- Control-centre API tests: 7 passed.
- Chat capability-refresh API test: 1 passed.
- Python `compileall`: passed.
- Dashboard JavaScript `node --check`: passed.
- Full test suite: not verified in this environment. A discovery attempt
  reported 20 import errors because required packages `aiosqlite` and
  `discord.py` are unavailable here.

## Acceptance rule

ODYSSEUS must not be labelled production-ready until all production blockers
are addressed or explicitly accepted for a documented deployment profile,
and the complete test, security, recovery, end-to-end and load-test gates pass
on the target WSL environment.
