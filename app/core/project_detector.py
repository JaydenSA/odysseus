"""Safely identify project technologies from files and configuration.

Detection is read-only. It never executes project code or installs dependencies.
"""

import json
import os
from pathlib import Path


class ProjectDetector:
    """Detect project types using a bounded set of root-level markers."""

    MAX_CONFIG_BYTES = 1_000_000
    MAX_FILES = 2_000

    IGNORED_DIRECTORIES = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".next",
        "dist",
        "build",
        "bin",
        "obj",
    }

    def detect(self, project_root: str | Path) -> dict:
        """Return detected project types, languages, frameworks and markers."""

        root = Path(project_root).resolve(strict=True)

        if not root.is_dir():
            raise NotADirectoryError("Project path must be a directory.")

        files = self._root_files(root)
        names = {Path(item).name for item in files}

        package = self._read_package_json(root)
        dependencies = self._package_dependencies(package)

        languages = set()
        frameworks = set()
        project_types = set()
        markers = set()

        # Python
        if names.intersection({
            "pyproject.toml",
            "requirements.txt",
            "setup.py",
            "setup.cfg",
            "Pipfile",
        }) or any(item.endswith(".py") for item in files):
            languages.add("Python")
            project_types.add("python")
            markers.update(
                names.intersection({
                    "pyproject.toml",
                    "requirements.txt",
                    "setup.py",
                    "setup.cfg",
                    "Pipfile",
                })
            )

        # JavaScript and TypeScript
        has_js = any(
            item.endswith((".js", ".mjs", ".cjs", ".jsx"))
            for item in files
        )
        has_ts = any(
            item.endswith((".ts", ".tsx"))
            for item in files
        )

        if package or (has_js and "index.html" not in names):
            languages.add("JavaScript")
            project_types.add("node")
            if package:
                markers.add("package.json")
        elif has_js:
            languages.add("JavaScript")

        if has_ts or "tsconfig.json" in names:
            languages.add("TypeScript")
            if "tsconfig.json" in names:
                markers.add("tsconfig.json")

        # JavaScript frameworks
        if "next" in dependencies or any(
            name.startswith("next.config.")
            for name in names
        ):
            frameworks.add("Next.js")
            project_types.add("nextjs")

        if (
            "vite" in dependencies
            and dependencies.intersection({"react", "react-dom"})
        ) or any(name.startswith("vite.config.") for name in names):
            frameworks.add("Vite")
            project_types.add("vite")

        if (
            dependencies.intersection({"react", "react-dom"})
            and "next" not in dependencies
        ):
            frameworks.add("React")

        if (
            "expo" in dependencies
            or "expo" in self._read_json_object(root / "app.json").get(
                "expo", {}
            )
        ):
            frameworks.add("Expo")
            project_types.add("expo")

        # .NET / C#
        if any(item.endswith((".csproj", ".sln", ".slnx")) for item in files):
            languages.add("C#")
            frameworks.add(".NET")
            project_types.add("dotnet")
            markers.update(
                item for item in files
                if item.endswith((".csproj", ".sln", ".slnx"))
            )

        # Go
        if "go.mod" in names or any(item.endswith(".go") for item in files):
            languages.add("Go")
            project_types.add("go")
            if "go.mod" in names:
                markers.add("go.mod")

        # Godot
        if "project.godot" in names:
            languages.add("GDScript")
            frameworks.add("Godot")
            project_types.add("godot")
            markers.add("project.godot")

        # Static web projects
        if (
            "index.html" in names
            and not project_types.intersection({"nextjs", "vite", "expo"})
        ):
            languages.add("HTML")
            if any(item.endswith(".css") for item in files):
                languages.add("CSS")
            if has_js:
                languages.add("JavaScript")
            project_types.add("static-web")

        # Select the most specific primary type.
        priority = (
            "nextjs",
            "expo",
            "vite",
            "python",
            "dotnet",
            "go",
            "godot",
            "node",
            "static-web",
        )
        primary_type = next(
            (item for item in priority if item in project_types),
            "unknown",
        )

        return {
            "primary_type": primary_type,
            "project_types": sorted(project_types),
            "languages": sorted(languages),
            "frameworks": sorted(frameworks),
            "markers": sorted(markers),
            "file_count": len(files),
        }

    def _root_files(self, root: Path) -> list[str]:
        """List bounded project files without following symbolic links."""

        results = []

        for current, directories, filenames in os.walk(
            root,
            followlinks=False,
        ):
            current_path = Path(current)

            directories[:] = [
                name
                for name in directories
                if name not in self.IGNORED_DIRECTORIES
                and not (current_path / name).is_symlink()
            ]

            for filename in filenames:
                path = current_path / filename

                if path.is_symlink() or not path.is_file():
                    continue

                try:
                    relative = path.relative_to(root).as_posix()
                except ValueError:
                    continue

                results.append(relative)

                if len(results) >= self.MAX_FILES:
                    return results

        return results

    def _read_package_json(self, root: Path) -> dict:
        return self._read_json_object(root / "package.json")

    def _read_json_object(self, path: Path) -> dict:
        if path.is_symlink() or not path.is_file():
            return {}

        try:
            if path.stat().st_size > self.MAX_CONFIG_BYTES:
                return {}

            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {}

        return value if isinstance(value, dict) else {}

    @staticmethod
    def _package_dependencies(package: dict) -> set[str]:
        dependencies = set()

        for section in (
            "dependencies",
            "devDependencies",
            "peerDependencies",
            "optionalDependencies",
        ):
            values = package.get(section, {})

            if isinstance(values, dict):
                dependencies.update(
                    name for name in values
                    if isinstance(name, str)
                )

        return dependencies
