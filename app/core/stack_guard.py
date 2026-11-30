"""Refuse tasks whose requested stack cannot belong in the target repository.

A Next.js request aimed at a Python repository would otherwise put package.json
and app/page.tsx next to Python code. Add ``[allow-stack-mismatch]`` to the task
description to override deliberately.
"""

import re
from pathlib import Path

from app.core.project_detector import ProjectDetector

OVERRIDE_MARKER = "[allow-stack-mismatch]"

CREATION_PATTERN = re.compile(
    r"\b(create|build|make|generate|scaffold|develop|write|implement)\b.{0,60}"
    r"\b(app|application|website|site|project|api|service|bot|game|cli|tool)\b",
    re.IGNORECASE | re.DOTALL,
)

# requested stack -> (regex, repository types that satisfy it)
STACKS = {
    "nextjs": (r"next\.?js", {"nextjs"}),
    "vite": (r"\bvite\b", {"vite"}),
    "react": (r"\breact(?!\s*native)\b", {"nextjs", "vite", "node", "expo"}),
    "expo": (r"\bexpo\b|react native", {"expo"}),
    "node": (r"\b(node\.?js|express)\b", {"node", "nextjs", "vite", "expo"}),
    "python": (r"\b(python|fastapi|flask|django)\b", {"python"}),
    "dotnet": (r"\.net\b|\bc#|\basp\.net\b", {"dotnet"}),
    "go": (r"\bgolang\b|\bgo (?:cli|service|api|module)\b", {"go"}),
    "godot": (r"\bgodot\b", {"godot"}),
}

IGNORED_NAMES = {
    ".gitignore", ".gitattributes", "license", "license.md", "readme",
    "readme.md", ".editorconfig",
}


def requested_stacks(text: str) -> set[str]:
    return {
        name for name, (pattern, _) in STACKS.items()
        if re.search(pattern, text, re.IGNORECASE)
    }


def check_repository_fit(repository: str | Path, text: str) -> None:
    """Raise ValueError when a creation task targets an incompatible repository."""
    if OVERRIDE_MARKER in text:
        return
    if not CREATION_PATTERN.search(text):
        return
    stacks = requested_stacks(text)
    if not stacks:
        return

    detector = ProjectDetector()
    root = Path(repository)
    files = detector._root_files(root.resolve(strict=True))
    meaningful = [f for f in files if Path(f).name.lower() not in IGNORED_NAMES]
    if not meaningful:
        return  # empty repository: any stack is fine

    profile = detector.detect(root)
    repo_types = set(profile["project_types"])
    if any(STACKS[name][1] & repo_types for name in stacks):
        return

    raise ValueError(
        "Stack mismatch: this task asks for "
        + ", ".join(sorted(stacks))
        + f" but the repository '{root.name}' looks like "
        + (", ".join(sorted(repo_types)) or "a different project")
        + ". Point ODYSSEUS_DEFAULT_REPOSITORY at a separate (empty) repository "
        f"for the new project, or add {OVERRIDE_MARKER} to the task to override."
    )
