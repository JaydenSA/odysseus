
import tempfile
from pathlib import Path

from app.core.workspace_manager import WorkspaceManager


def expect_exception(
    exception_type,
    function,
    *args,
):
    try:
        function(*args)

    except exception_type:
        return

    raise AssertionError(
        f"Expected {exception_type.__name__}."
    )


def main():
    with tempfile.TemporaryDirectory() as temp_dir:

        workspace = Path(temp_dir) / "projects"

        manager = WorkspaceManager(workspace)

        print("===== TEST PROJECT CREATION =====")

        project = manager.create_project("test-project")

        assert project.exists()
        assert project.is_dir()

        print("Project created: PASSED")

        print("\n===== TEST PROJECT REGISTRATION =====")

        projects = manager.list_projects()

        assert projects == ["test-project"]

        print("Project listed: PASSED")

        print("\n===== TEST DUPLICATE PROJECT =====")

        expect_exception(
            FileExistsError,
            manager.create_project,
            "test-project",
        )

        print("Duplicate project rejected: PASSED")

        print("\n===== TEST INVALID PROJECT NAMES =====")

        invalid_names = [
            "../outside",
            "../../etc",
            ".env",
            "project/name",
            "project name",
            "",
        ]

        for name in invalid_names:
            expect_exception(
                ValueError,
                manager.create_project,
                name,
            )

        print("Invalid project names rejected: PASSED")

        print("\n===== TEST FILE INSPECTION =====")

        source_file = project / "main.py"
        source_file.write_text(
            "print('Hello ODYSSEUS')",
            encoding="utf-8",
        )

        nested_directory = project / "src"
        nested_directory.mkdir()

        nested_file = nested_directory / "app.py"
        nested_file.write_text(
            "print('Nested file')",
            encoding="utf-8",
        )

        files = manager.list_files("test-project")

        assert files == [
            "main.py",
            "src/app.py",
        ]

        print("Project files listed: PASSED")

        print("\n===== TEST PATH VALIDATION =====")

        validated_path = manager.validate_path(
            "test-project",
            "main.py",
        )

        assert validated_path == source_file.resolve()

        print("Valid project path accepted: PASSED")

        print("\n===== TEST DIRECTORY TRAVERSAL =====")

        expect_exception(
            PermissionError,
            manager.validate_path,
            "test-project",
            "../outside.txt",
        )

        expect_exception(
            PermissionError,
            manager.validate_path,
            "test-project",
            "../../etc/passwd",
        )

        print("Directory traversal rejected: PASSED")

        print("\n===== TEST ABSOLUTE PATH =====")

        expect_exception(
            PermissionError,
            manager.validate_path,
            "test-project",
            "/etc/passwd",
        )

        print("Absolute path rejected: PASSED")

        print("\n===== TEST SENSITIVE PATHS =====")

        restricted_paths = [
            ".env",
            ".env.local",
            ".git/config",
            ".venv/bin/python",
            "node_modules/package",
            "__pycache__/module.pyc",
        ]

        for path in restricted_paths:
            expect_exception(
                PermissionError,
                manager.validate_path,
                "test-project",
                path,
            )

        print("Sensitive paths rejected: PASSED")

        print("\n===== TEST MISSING PROJECT =====")

        expect_exception(
            FileNotFoundError,
            manager.get_project_path,
            "missing-project",
        )

        print("Missing project rejected: PASSED")

        print("\n===== TEST SYMBOLIC LINK =====")

        outside_directory = Path(temp_dir) / "outside"
        outside_directory.mkdir()

        outside_file = outside_directory / "secret.txt"
        outside_file.write_text(
            "This file must remain inaccessible.",
            encoding="utf-8",
        )

        link = project / "external-link"

        try:
            link.symlink_to(
                outside_directory,
                target_is_directory=True,
            )

        except (OSError, NotImplementedError) as error:
            print(
                "Symbolic link test skipped: "
                f"{error}"
            )

        else:
            expect_exception(
                PermissionError,
                manager.validate_path,
                "test-project",
                "external-link/secret.txt",
            )

            assert (
                "external-link/secret.txt"
                not in manager.list_files("test-project")
            )

            print("External symbolic link rejected: PASSED")

        print("\n===== ALL WORKSPACE TESTS PASSED =====")


if __name__ == "__main__":
    main()
