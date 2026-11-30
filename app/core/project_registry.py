"""Developer repository registry for project workspaces.

Registering a project makes its folder a Developer repository without editing
``.env``: the folder is turned into its own Git repository (if it is not one
yet), given an initial commit (if it has none, because worktrees need a base
commit), and added to a DB-backed allowlist that is merged with
``ODYSSEUS_ALLOWED_REPOSITORIES``.

Safety rules:
- Only fixed Git argument lists are executed; hooks are skipped (--no-verify).
- A folder that sits inside another repository (for example ODYSSEUS itself)
  is never registered, and the ODYSSEUS source tree is always refused.
- Existing history is never rewritten: a repository with commits is left as it
  is. The initial commit is refused if it would include secret-looking files.
- Unregistering only removes the allowlist row; files and history stay.
"""

from __future__ import annotations

import fnmatch
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ODYSSEUS_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_GITIGNORE = """# Added by ODYSSEUS when this project was registered
node_modules/
.next/
dist/
build/
.venv/
venv/
__pycache__/
*.py[cod]
.pytest_cache/
.sandbox-deps/
.env
.env.*
"""

SECRET_PATTERNS = (
    ".env", ".env.*", "*.pem", "*.key", "id_rsa*", "id_ed25519*",
    "credentials.json", "*.p12", "*.pfx",
)

GIT_TIMEOUT = 30
COMMIT_MESSAGE = "Initial commit (registered by ODYSSEUS)"


class RegistrationError(ValueError):
    """The folder cannot safely be prepared as a Developer repository."""


def _git(path: Path, *arguments: str, identity: bool = False) -> subprocess.CompletedProcess:
    prefix = ["git"]
    if identity:
        prefix += ["-c", "user.name=ODYSSEUS", "-c", "user.email=odysseus@localhost"]
    try:
        return subprocess.run(
            [*prefix, "-C", str(path), *arguments],
            capture_output=True, text=True, timeout=GIT_TIMEOUT, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RegistrationError("Git did not respond in time.") from error
    except OSError as error:
        raise RegistrationError("Git is not installed or could not be started.") from error


def _check(result: subprocess.CompletedProcess, what: str) -> str:
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        raise RegistrationError(f"{what} failed: {detail[-1] if detail else 'unknown error'}")
    return result.stdout.strip()


def _is_secret(name: str) -> bool:
    base = Path(name).name
    return any(fnmatch.fnmatch(base, pattern) for pattern in SECRET_PATTERNS) \
        and base not in {".env.example", ".env.sample"}


def _refuse_odysseus(path: Path) -> None:
    if path == ODYSSEUS_ROOT or ODYSSEUS_ROOT.is_relative_to(path):
        raise RegistrationError("The ODYSSEUS source tree cannot be registered as a project.")


def git_state(path: str | Path) -> dict:
    """Describe a folder's Git state without changing anything."""
    root = Path(path).resolve()
    state = {"own_repository": False, "has_commits": False, "branch": None,
             "inside_other_repository": False}
    if not root.is_dir():
        return state
    top = _git(root, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return state
    if Path(top.stdout.strip()).resolve() != root:
        state["inside_other_repository"] = True
        return state
    state["own_repository"] = True
    state["has_commits"] = _git(root, "rev-parse", "--verify", "-q", "HEAD").returncode == 0
    branch = _git(root, "branch", "--show-current")
    state["branch"] = (branch.stdout.strip() or None) if branch.returncode == 0 else None
    return state


def prepare_repository(path: str | Path) -> dict:
    """Make ``path`` its own Git repository with at least one commit.

    Returns what was done: {"initialized": bool, "committed": bool, ...}.
    """
    root = Path(path).resolve(strict=True)
    if not root.is_dir():
        raise RegistrationError("Project path must be a directory.")
    _refuse_odysseus(root)

    dot_git = root / ".git"
    if dot_git.is_symlink() or (dot_git.exists() and not dot_git.is_dir()):
        raise RegistrationError(
            ".git is a file or link (a submodule or worktree). Register the main repository instead."
        )

    actions = {"initialized": False, "committed": False, "gitignore_created": False}
    if not dot_git.exists():
        _check(_git(root, "init", "-b", "main"), "git init")
        actions["initialized"] = True

    state = git_state(root)
    if not state["own_repository"]:
        raise RegistrationError("This folder is part of another Git repository and cannot be registered.")

    if not state["has_commits"]:
        gitignore = root / ".gitignore"
        if not gitignore.exists():
            gitignore.write_text(DEFAULT_GITIGNORE, encoding="utf-8")
            actions["gitignore_created"] = True
        _check(_git(root, "add", "-A"), "git add")
        staged = _check(_git(root, "diff", "--cached", "--name-only"), "git diff").splitlines()
        secrets = [name for name in staged if _is_secret(name)]
        if secrets:
            _git(root, "reset", "-q")
            raise RegistrationError(
                "Refusing to create the initial commit because it would include secret-looking "
                f"file(s): {', '.join(secrets[:5])}. Add them to .gitignore and try again."
            )
        has_identity = bool(_git(root, "config", "user.email").stdout.strip())
        _check(
            _git(root, "commit", "--no-verify", "--allow-empty", "-q", "-m", COMMIT_MESSAGE,
                 identity=not has_identity),
            "git commit",
        )
        actions["committed"] = True
        actions["files_committed"] = len(staged)

    final = git_state(root)
    return {**actions, "branch": final["branch"], "has_commits": final["has_commits"]}


class RepositoryRegistry:
    """DB-backed list of folders the Developer may use as repositories."""

    def __init__(self, database, audit=None):
        self.database = database
        self.audit = audit
        self._paths: dict[str, str] = {}

    async def initialize(self) -> int:
        await self.database.execute(
            """CREATE TABLE IF NOT EXISTS registered_repositories (
                   path TEXT PRIMARY KEY,
                   project TEXT NOT NULL,
                   registered_at TEXT NOT NULL)"""
        )
        rows = await self.database.fetch_all("SELECT path, project FROM registered_repositories")
        self._paths = {row["path"]: row["project"] for row in rows}
        return len(self._paths)

    def paths(self) -> list[str]:
        return sorted(self._paths)

    def is_registered(self, path: str | Path) -> bool:
        return str(Path(path).resolve()) in self._paths

    async def register(self, path: str | Path, project: str, actor: str = "api") -> dict:
        root = Path(path).resolve(strict=True)
        result = prepare_repository(root)
        await self.database.execute(
            "INSERT INTO registered_repositories (path, project, registered_at) VALUES (?, ?, ?) "
            "ON CONFLICT(path) DO UPDATE SET project = excluded.project",
            (str(root), project, datetime.now(timezone.utc).isoformat()),
        )
        self._paths[str(root)] = project
        if self.audit:
            await self.audit.record("projects", "repository_registered",
                                    {"project": project, **result}, actor)
        return {"path": str(root), "project": project, **result}

    async def unregister(self, path: str | Path, actor: str = "api") -> bool:
        key = str(Path(path).resolve())
        if key not in self._paths:
            return False
        await self.database.execute("DELETE FROM registered_repositories WHERE path = ?", (key,))
        project = self._paths.pop(key)
        if self.audit:
            await self.audit.record("projects", "repository_unregistered", {"project": project}, actor)
        return True
