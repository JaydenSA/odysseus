# ODYSSEUS - working notes for Claude Code

Local multi-agent dev assistant: FastAPI backend (app/), Discord bot (bot.py),
dashboard (dashboard/index.html), SQLite, llama.cpp model (Qwen3-4B, 16k context).
Roadmap: ODYSSEUS_PRODUCT_ROADMAP.md. Status: MILESTONE_IMPLEMENTATION_STATUS.md, CHANGES.md.

## Rules
- Never commit, push or merge automatically. I review and commit myself.
- Keep the API on 127.0.0.1. Never print or log secrets (.env, ODYSSEUS_ADMIN_TOKEN).
- Add tests for every change. Run `python -m pytest -q` before saying anything is done
  (currently 293 passing; Docker tests auto-skip without Docker). Never claim something works unless you ran it.
- Additive DB migrations only; never drop or rewrite existing tables.
- No arbitrary shell execution in automations or agents. Docker sandbox only.
- Keep capability statuses honest in app/core/capabilities.py (planned vs available).
- Small, reviewable changes; explain what changed and what could not be verified.

## Known state
- The Developer agent runs tasks in git worktrees (app/core/developer_executor.py) with a
  completeness gate (app/core/completeness.py), a stack guard (app/core/stack_guard.py),
  a task planner and a verification report.
- Done: auth token, automations, per-agent settings, plugin registry (foundation only).
- Not done: plugin runtime/OAuth connectors, secret vault, user accounts, token streaming,
  push alerts, Obsidian sync, dynamic delegation, dashboard form for agent settings.
- The 4B model is weak: keep prompts small and verify its output with static checks.
- Test !dev with a new empty repo (~/projects/task-manager), never ODYSSEUS-workspace.
