
import os
import re
from pathlib import Path


class WorkspaceManager:
    """Manages isolated project workspaces for ODYSSEUS."""

    DEFAULT_WORKSPACE = (
        Path(__file__).resolve().parents[2] / "projects"
    )

    RESTRICTED_NAMES = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".ssh",
        ".aws",
        ".config",
        ".cache",
    }

    def __init__(
        self,
        workspace_root: str | Path | None = None,
    ):
        root = (
            Path(workspace_root)
            if workspace_root is not None
            else self.DEFAULT_WORKSPACE
        )

        root.mkdir(parents=True, exist_ok=True)

        self.workspace_root = root.resolve()

    @staticmethod
    def _validate_project_name(name: str) -> str:
        """Validate a project name before using it as a directory."""

        if not isinstance(name, str):
            raise ValueError("Project name must be a string.")

        if not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",
            name,
        ):
            raise ValueError(
                "Project name must start with a letter or number "
                "and contain only letters, numbers, hyphens "
                "or underscores. Maximum length is 64 characters."
            )

        return name

    @classmethod
    def _validate_path_components(
        cls,
        relative_path: Path,
    ) -> None:
        """Reject paths containing restricted directory names."""

        for component in relative_path.parts:
            if component in cls.RESTRICTED_NAMES:
                raise PermissionError(
                    f"Access to '{component}' is restricted."
                )

            if (
                component == ".env"
                or component.startswith(".env.")
            ):
                raise PermissionError(
                    "Access to environment files is restricted."
                )

    def create_project(self, name: str) -> Path:
        """Create a new project inside the workspace."""

        name = self._validate_project_name(name)

        project_path = (
            self.workspace_root / name
        )

        if project_path.exists() or project_path.is_symlink():
            raise FileExistsError(
                f"Project '{name}' already exists."
            )

        project_path.mkdir()

        return project_path

    def list_projects(self) -> list[str]:
        """Return the names of available project directories."""

        projects = []

        for entry in self.workspace_root.iterdir():
            if entry.is_symlink():
                continue

            if not entry.is_dir():
                continue

            try:
                resolved = entry.resolve(strict=True)
                resolved.relative_to(self.workspace_root)
            except (OSError, ValueError):
                continue

            if resolved == self.workspace_root:
                continue

            try:
                self._validate_path_components(
                    Path(entry.name)
                )
                self._validate_project_name(entry.name)
            except (ValueError, PermissionError):
                continue

            projects.append(entry.name)

        return sorted(projects)

    def get_project_path(self, name: str) -> Path:
        """Return the path of an existing project."""

        name = self._validate_project_name(name)

        project_path = (
            self.workspace_root / name
        )

        if project_path.is_symlink():
            raise PermissionError(
                "Symbolic-link projects are not allowed."
            )

        if not project_path.exists():
            raise FileNotFoundError(
                f"Project '{name}' does not exist."
            )

        if not project_path.is_dir():
            raise NotADirectoryError(
                f"'{name}' is not a project directory."
            )

        resolved = project_path.resolve(strict=True)

        try:
            resolved.relative_to(self.workspace_root)
        except ValueError as error:
            raise PermissionError(
                "Project is outside the approved workspace."
            ) from error

        return resolved

    def validate_path(
        self,
        project_name: str,
        relative_path: str | Path,
    ) -> Path:
        """Validate a path inside an existing project."""

        project_path = self.get_project_path(project_name)

        if not isinstance(relative_path, (str, Path)):
            raise ValueError(
                "Relative path must be a string or Path."
            )

        raw_path = str(relative_path)

        if "\x00" in raw_path or "\\" in raw_path:
            raise ValueError("Invalid relative path.")

        relative = Path(raw_path)

        if relative.is_absolute():
            raise PermissionError(
                "Absolute paths are not allowed."
            )

        if ".." in relative.parts:
            raise PermissionError(
                "Directory traversal is not allowed."
            )

        self._validate_path_components(relative)

        target = project_path / relative
        resolved = target.resolve(strict=False)

        try:
            resolved.relative_to(project_path)
        except ValueError as error:
            raise PermissionError(
                "Path is outside the approved project."
            ) from error

        return resolved

    def list_files(
        self,
        project_name: str,
        recursive: bool = True,
    ) -> list[str]:
        """List safe files inside a project."""

        project_path = self.get_project_path(
            project_name
        )

        files = []

        entries = []
        # Walk with pruning so restricted folders such as node_modules are never entered.
        for directory, subdirectories, names in os.walk(project_path):
            subdirectories[:] = [d for d in subdirectories if d not in self.RESTRICTED_NAMES]
            entries.extend(Path(directory) / name for name in names)

        for entry in entries:
            relative = entry.relative_to(project_path)

            try:
                safe_path = self.validate_path(
                    project_name,
                    relative,
                )
            except (ValueError, PermissionError):
                continue

            if entry.is_symlink():
                continue

            if not safe_path.is_file():
                continue

            files.append(relative.as_posix())

        if not recursive:
            files = [
                name
                for name in files
                if "/" not in name
            ]

        return sorted(files)
