"""Static completeness checks for Developer output.

Nothing here executes project code. The checks catch the failures small local
models commonly produce: missing framework files, missing ``'use client'``
directives, imports that point at files or exports that do not exist,
dependencies that are imported but not declared, placeholder code, and
violations of explicit stack constraints.
"""

import json
import re
import subprocess
from pathlib import Path

from app.core.project_detector import ProjectDetector

SOURCE_SUFFIXES = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
RESOLVE_SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".css")

NODE_BUILTINS = {
    "assert", "buffer", "child_process", "crypto", "events", "fs", "http",
    "https", "net", "os", "path", "querystring", "readline", "stream",
    "string_decoder", "timers", "tls", "url", "util", "zlib", "module",
    "process", "worker_threads", "perf_hooks", "dns", "cluster", "vm",
}

UI_FRAMEWORKS = {
    "tailwindcss", "bootstrap", "react-bootstrap", "@mui/material",
    "@chakra-ui/react", "antd", "@mantine/core", "bulma", "semantic-ui-react",
    "@radix-ui/themes", "daisyui",
}

HOOK_PATTERN = re.compile(
    r"\buse(?:State|Effect|Reducer|Ref|Callback|Memo|Context|LayoutEffect|"
    r"Transition|DeferredValue|Id|SyncExternalStore|Router|Pathname|"
    r"SearchParams)\b"
)
HANDLER_PATTERN = re.compile(r"\bon[A-Z][A-Za-z]*\s*=\s*\{")
IMPORT_PATTERN = re.compile(
    r"""(?:^|\n)\s*(?:import|export)\s+(?P<clause>[^;'"]*?)\s*from\s*['"](?P<spec>[^'"]+)['"]"""
    r"""|(?:^|\n)\s*import\s*['"](?P<side>[^'"]+)['"]"""
    r"""|require\(\s*['"](?P<req>[^'"]+)['"]\s*\)"""
)
# Files that are legitimately empty (package markers, keep files).
INTENTIONALLY_EMPTY = {"__init__.py", "py.typed", ".gitkeep", ".keep", ".nojekyll"}

PLACEHOLDER_PATTERN = re.compile(
    r"""^\s*(?://|#|/\*)\s*(?:\.\.\.|…)|rest of (?:the )?(?:code|file|component|implementation)"""
    r"""|implement(?:ation)? (?:goes )?here|implement me|your code here""",
    re.IGNORECASE | re.MULTILINE,
)
NO_UI_FRAMEWORK_PATTERN = re.compile(
    r"(do not (?:add|use) (?:a |any )?ui framework|no ui framework|"
    r"plain css|without (?:a |any )?ui (?:framework|library))",
    re.IGNORECASE,
)
CLAIM_PATTERN = re.compile(
    r"(tested manually|manually tested|fully (?:functional|tested|working)|"
    r"all tests pass|production[- ]ready|works correctly|verified that|"
    r"successfully (?:built|tested|ran))",
    re.IGNORECASE,
)


def _strip_leading_comments(source: str) -> str:
    text = source.lstrip("﻿")
    while True:
        text = text.lstrip()
        if text.startswith("//"):
            newline = text.find("\n")
            text = "" if newline == -1 else text[newline + 1:]
        elif text.startswith("/*"):
            end = text.find("*/")
            text = "" if end == -1 else text[end + 2:]
        else:
            return text


def has_use_client(source: str) -> bool:
    head = _strip_leading_comments(source)
    return bool(re.match(r"""(['"])use client\1\s*;?""", head))


def package_name(specifier: str) -> str:
    if specifier.startswith("@"):
        return "/".join(specifier.split("/")[:2])
    return specifier.split("/")[0]


class ProjectValidator:
    MAX_ITEMS = 15
    MAX_FILE_BYTES = 400_000

    def __init__(self):
        self.detector = ProjectDetector()

    # ------------------------------------------------------------------ git
    @staticmethod
    def changed_files(root: Path) -> list[str]:
        result = subprocess.run(
            ["git", "status", "--porcelain", "-uall", "-z"],
            cwd=root, capture_output=True, text=True, timeout=15, check=False,
        )
        if result.returncode != 0:
            return []
        files = []
        for entry in result.stdout.split("\0"):
            if len(entry) > 3 and entry[:2].strip() != "D":
                files.append(entry[3:])
        return sorted(set(files))

    # ------------------------------------------------------------- helpers
    def _read(self, path: Path) -> str | None:
        try:
            if path.is_symlink() or not path.is_file():
                return None
            if path.stat().st_size > self.MAX_FILE_BYTES:
                return None
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return None

    @staticmethod
    def _resolve(base: Path, root: Path, specifier: str, alias_roots) -> Path | None:
        if specifier.startswith("@/"):
            bases = [r / specifier[2:] for r in alias_roots]
        else:
            bases = [base.parent / specifier]
        for candidate in bases:
            if candidate.is_file():
                return candidate
            for suffix in RESOLVE_SUFFIXES:
                with_suffix = candidate.with_name(candidate.name + suffix)
                if with_suffix.is_file():
                    return with_suffix
            for suffix in RESOLVE_SUFFIXES:
                index = candidate / f"index{suffix}"
                if index.is_file():
                    return index
        return None

    @staticmethod
    def _imported_names(clause: str) -> tuple[str | None, list[str]]:
        """Return (default import name, named imports) from an import clause."""
        clause = clause.strip()
        if not clause or clause.startswith("*") or clause.startswith("type "):
            return None, []
        default = None
        named: list[str] = []
        brace = re.search(r"\{([^}]*)\}", clause)
        if brace:
            for part in brace.group(1).split(","):
                part = part.strip()
                if not part or part.startswith("type "):
                    continue
                named.append(part.split(" as ")[0].strip())
            clause = clause[: brace.start()]
        clause = clause.strip().rstrip(",").strip()
        if clause and re.fullmatch(r"[A-Za-z_$][\w$]*", clause):
            default = clause
        return default, named

    @staticmethod
    def _exports(source: str, name: str) -> bool:
        escaped = re.escape(name)
        return bool(
            re.search(
                rf"export\s+(?:async\s+)?(?:const|let|var|function\*?|class|type|interface|enum)\s+{escaped}\b",
                source,
            )
            or re.search(rf"export\s*\{{[^}}]*\b{escaped}\b[^}}]*\}}", source)
            or re.search(rf"export\s*\*\s*from", source)
        )

    # ---------------------------------------------------------------- main
    def validate(self, root: str | Path, task_text: str = "") -> dict:
        root = Path(root).resolve(strict=True)
        problems: list[str] = []
        warnings: list[str] = []
        changed = self.changed_files(root)

        profile = self.detector.detect(root)
        package = self.detector._read_json_object(root / "package.json")
        has_package = (root / "package.json").is_file()
        changed_js = [f for f in changed if f.endswith(SOURCE_SUFFIXES)]
        js_scope = has_package and (
            changed_js or any(f == "package.json" for f in changed)
        )

        # --- generic checks on changed files
        for relative in changed:
            path = root / relative
            text = self._read(path)
            if text is None:
                continue
            if not text.strip():
                if Path(relative).name not in INTENTIONALLY_EMPTY:
                    problems.append(f"{relative} is empty.")
                continue
            if relative.endswith(SOURCE_SUFFIXES + (".py", ".css", ".html")):
                if PLACEHOLDER_PATTERN.search(text):
                    problems.append(
                        f"{relative} contains placeholder text instead of an implementation."
                    )
            if relative.endswith(".json") and not relative.endswith("tsconfig.json"):
                try:
                    json.loads(text)
                except json.JSONDecodeError as error:
                    problems.append(f"{relative} is not valid JSON: {error.msg} (line {error.lineno}).")

        if re.search(r"\btests?\b", task_text, re.IGNORECASE):
            if not any(
                re.search(r"(^|/)(tests?|__tests__)/|\.(test|spec)\.[jt]sx?$|(^|/)test_[^/]*\.py$", f)
                for f in self.detector._root_files(root)
            ):
                warnings.append("The task mentions tests but no test files exist.")
        if re.search(r"\breadme\b", task_text, re.IGNORECASE):
            if not any(
                f.lower().startswith("readme") for f in self.detector._root_files(root)
            ):
                problems.append("The task asks for a README but none exists.")

        if js_scope:
            self._validate_node(
                root, task_text, profile, package, changed, problems, warnings
            )

        return {
            "passed": not problems,
            "problems": problems[: self.MAX_ITEMS],
            "warnings": warnings[: self.MAX_ITEMS],
            "problem_count": len(problems),
            "changed_files": changed,
            "primary_type": profile.get("primary_type"),
        }

    # ------------------------------------------------------------ node/next
    def _validate_node(self, root, task_text, profile, package, changed,
                       problems, warnings):
        deps: set[str] = set()
        for section in ("dependencies", "devDependencies", "peerDependencies",
                        "optionalDependencies"):
            values = package.get(section, {})
            if isinstance(values, dict):
                deps.update(values)

        if not (root / "package.json").is_file():
            return
        if not package:
            problems.append("package.json is missing, invalid, or not a JSON object.")
            return

        scripts = package.get("scripts", {})
        if not isinstance(scripts, dict):
            scripts = {}

        all_files = self.detector._root_files(root)
        has_ts = any(f.endswith((".ts", ".tsx")) for f in all_files)
        is_next = "next" in deps or profile.get("primary_type") == "nextjs"

        if is_next:
            for name in ("next", "react", "react-dom"):
                if name not in deps:
                    problems.append(f"package.json must list '{name}' in dependencies.")
            for script in ("dev", "build", "start"):
                if script not in scripts:
                    problems.append(f"package.json is missing the '{script}' script.")
            app_dirs = [d for d in ("app", "src/app") if (root / d).is_dir()]
            if not app_dirs:
                problems.append("Next.js App Router requires an app/ directory.")
            else:
                app_dir = app_dirs[0]
                layouts = [
                    f for f in all_files
                    if re.fullmatch(rf"{re.escape(app_dir)}/layout\.(tsx|jsx|js|ts)", f)
                ]
                pages = [
                    f for f in all_files
                    if re.fullmatch(rf"{re.escape(app_dir)}/page\.(tsx|jsx|js|ts)", f)
                ]
                if not layouts:
                    problems.append(f"{app_dir}/layout.tsx is required (root layout with <html> and <body>).")
                else:
                    layout_text = self._read(root / layouts[0]) or ""
                    if "export default" not in layout_text:
                        problems.append(f"{layouts[0]} must have a default export.")
                    if "<html" not in layout_text or "<body" not in layout_text:
                        problems.append(f"{layouts[0]} must render <html> and <body>.")
                    css_files = [f for f in all_files if f.endswith(".css")]
                    if css_files and not re.search(r"import\s+['\"][^'\"]+\.css['\"]", layout_text):
                        warnings.append(f"{layouts[0]} does not import a global stylesheet.")
                if not pages:
                    problems.append(f"{app_dir}/page.tsx is required for the home route.")
            if not any(f.endswith(".css") for f in all_files):
                warnings.append("No CSS files exist; the interface will be unstyled.")
            if not (root / "next.config.js").is_file() and not any(
                (root / f"next.config.{ext}").is_file() for ext in ("mjs", "ts")
            ):
                warnings.append("No next.config file exists (optional but expected).")

        if has_ts:
            if "typescript" not in deps:
                problems.append("TypeScript files exist but 'typescript' is not in package.json devDependencies.")
            if (is_next or "react" in deps) and "@types/react" not in deps:
                warnings.append("'@types/react' is not listed in devDependencies.")
            if not (root / "tsconfig.json").is_file():
                problems.append("TypeScript files exist but tsconfig.json is missing.")

        if NO_UI_FRAMEWORK_PATTERN.search(task_text):
            used = sorted(deps & UI_FRAMEWORKS)
            if used:
                problems.append(
                    "The task forbids a UI framework but package.json lists: "
                    + ", ".join(used) + "."
                )

        gitignore = self._read(root / ".gitignore") or ""
        if "node_modules" not in gitignore:
            warnings.append(".gitignore does not exclude node_modules.")

        alias_roots = [r for r in (root, root / "src") if r.is_dir()]
        for relative in [f for f in changed if f.endswith(SOURCE_SUFFIXES)]:
            self._validate_source(
                root, relative, deps, alias_roots, problems, warnings,
                check_client=is_next,
            )

    def _validate_source(self, root, relative, deps, alias_roots, problems,
                         warnings, check_client):
        path = root / relative
        text = self._read(path)
        if text is None:
            return

        in_app = relative.startswith(("app/", "src/app/"))
        if check_client and in_app and not Path(relative).name.startswith("layout."):
            needs_client = HOOK_PATTERN.search(text) or HANDLER_PATTERN.search(text)
            if needs_client and not has_use_client(text):
                problems.append(
                    f"{relative} uses React hooks or event handlers, so its first "
                    "line must be 'use client'; as written Next.js will fail to build."
                )

        for match in IMPORT_PATTERN.finditer(text):
            spec = match.group("spec") or match.group("side") or match.group("req")
            if not spec:
                continue
            if spec.startswith((".", "@/")):
                target = self._resolve(path, root, spec, alias_roots)
                if target is None:
                    problems.append(f"{relative} imports '{spec}' but that file does not exist.")
                    continue
                clause = match.group("clause")
                if clause and target.suffix in SOURCE_SUFFIXES:
                    target_text = self._read(target) or ""
                    default, named = self._imported_names(clause)
                    if default and "export default" not in target_text and not re.search(
                        r"export\s*\{[^}]*\bdefault\b", target_text
                    ):
                        problems.append(
                            f"{relative} default-imports '{spec}' but it has no default export."
                        )
                    for name in named:
                        if not self._exports(target_text, name):
                            problems.append(
                                f"{relative} imports '{name}' from '{spec}' but it is not exported there."
                            )
            elif spec.startswith(("node:", "~", "#")):
                continue
            else:
                name = package_name(spec)
                if name in NODE_BUILTINS or name in deps:
                    continue
                if name == "react" or name in {"react-dom", "next"}:
                    problems.append(f"{relative} imports '{name}' but package.json does not list it.")
                else:
                    problems.append(
                        f"{relative} imports package '{name}' which is not listed in package.json."
                    )

    # -------------------------------------------------------------- report
    @staticmethod
    def claims_in(summary: str) -> list[str]:
        return sorted({m.group(0).lower() for m in CLAIM_PATTERN.finditer(summary or "")})
