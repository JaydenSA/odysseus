
from pathlib import Path

from app.core.workspace_manager import WorkspaceManager


class ProjectFileReader:
    """Provides safe, read-only access to project files."""

    MAX_FILE_SIZE = 1024 * 1024  # 1 MB

    def __init__(self, workspace_manager: WorkspaceManager):
        self.workspace_manager = workspace_manager

    def list_files(
        self,
        project_name: str,
        recursive: bool = True,
    ) -> list[str]:
        """List available files in an approved project."""

        return self.workspace_manager.list_files(
            project_name,
            recursive=recursive,
        )

    def read_file(
        self,
        project_name: str,
        relative_path: str | Path,
    ) -> str:
        """Read a text file from an approved project."""

        project_path = (
            self.workspace_manager.get_project_path(
                project_name
            )
        )

        if not isinstance(relative_path, (str, Path)):
            raise ValueError(
                "Relative path must be a string or Path."
            )

        raw_path = str(relative_path)

        if not raw_path:
            raise ValueError("File path cannot be empty.")

        if "\x00" in raw_path or "\\" in raw_path:
            raise ValueError("Invalid relative path.")

        relative = Path(raw_path)

        # Validate the path using the workspace security rules.
        safe_path = self.workspace_manager.validate_path(
            project_name,
            relative,
        )

        # Reject symbolic links in every path component.
        current_path = project_path

        for component in relative.parts:
            current_path = current_path / component

            if current_path.is_symlink():
                raise PermissionError(
                    "Symbolic links cannot be read."
                )

        if not safe_path.exists():
            raise FileNotFoundError(
                f"File '{relative.as_posix()}' does not exist."
            )

        if not safe_path.is_file():
            raise IsADirectoryError(
                f"'{relative.as_posix()}' is not a file."
            )

        # Check the file size before reading.
        file_size = safe_path.stat().st_size

        if file_size > self.MAX_FILE_SIZE:
            raise ValueError(
                "File exceeds the maximum allowed size of 1 MB."
            )

        content = safe_path.read_bytes()

        # Check again in case the file changed after the size check.
        if len(content) > self.MAX_FILE_SIZE:
            raise ValueError(
                "File exceeds the maximum allowed size of 1 MB."
            )

        # Reject binary content.
        if b"\x00" in content:
            raise ValueError(
                "Binary files cannot be read."
            )

        try:
            return content.decode("utf-8")

        except UnicodeDecodeError as error:
            raise ValueError(
                "File is not valid UTF-8 text."
            ) from error
