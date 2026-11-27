# ODYSSEUS self-development workflow

## What works in this version

ODYSSEUS can create a dedicated Git worktree for a Developer task, let the
Developer agent inspect and write project files inside that worktree, run a
non-executing Python syntax check on every Python file it changed, and commit
its changes on the task branch. The original repository is not changed by the
Developer task.

The task branch is not integrated into the original repository until an
approved user explicitly approves it.

## Discord workflow

Use the bot in a private Discord server:

1. `!dev Add a short, specific coding task here.`
2. `!tasks` to see the task and its status.
3. `!task TASK_ID` to inspect its details.
4. `!review TASK_ID` to inspect the proposed diff.
5. `!approve TASK_ID` to integrate the reviewed branch, if your Discord user ID
   is in `ODYSSEUS_DISCORD_APPROVER_IDS`.
6. Use `!reject TASK_ID` to reject the proposal while retaining its worktree
   and branch for inspection.

The worker pool automatically picks up eligible pending Developer tasks. A
successful task creates a commit on its isolated `odysseus/TASK_ID` branch.

## Required local configuration

- `ODYSSEUS_DEFAULT_REPOSITORY` must point to the intended repository.
- That exact repository path must also appear in
  `ODYSSEUS_ALLOWED_REPOSITORIES`.
- `ODYSSEUS_WORKTREE_ROOT` must be outside the source repository.
- Keep the backend bound to `127.0.0.1`.
- Keep the Discord bot in a private server and restrict membership.
- Keep `ODYSSEUS_ALLOW_CODE_EXECUTION=false` for this version.

## Verification boundary

The automatic Python compile check checks syntax only. It does not prove that
code behaves correctly, that imports resolve in the user's virtual environment,
or that integration tests pass.

`pytest` and `unittest` execute code from the repository. In this version they
remain disabled unless the operator explicitly enables code execution. That
setting runs code as the same operating-system user as the backend; a Git
worktree is not a security sandbox. Do not enable it merely to make the agent
appear more autonomous.

A later milestone should add an OS-level sandbox for test execution, such as a
separate unprivileged user or a properly restricted container with bounded
filesystem access, no credentials, and controlled network access. Only after
that should autonomous test-and-repair loops be enabled.

## Recommended first self-development task

Start with a small, isolated change such as adding a pure utility function and
unit tests in a disposable Git repository. Inspect the branch diff before
approving it. Do not begin by asking ODYSSEUS to rewrite its own core task,
Git, approval, database, or security components.
