
import tempfile
from pathlib import Path

from app.core.workspace_manager import WorkspaceManager
from app.core.project_reader import ProjectFileReader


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
        manager.create_project("reader-test")

        reader = ProjectFileReader(manager)

        project = manager.get_project_path("reader-test")

        print("===== TEST FILE LISTING =====")

        (project / "main.py").write_text(
            "print('Hello ODYSSEUS')",
            encoding="utf-8",
        )

        source_directory = project / "src"
        source_directory.mkdir()

        (source_directory / "app.py").write_text(
            "print('Nested file')",
            encoding="utf-8",
        )

        files = reader.list_files("reader-test")

        assert files == [
            "main.py",
            "src/app.py",
        ]

        print("Project files listed: PASSED")

        print("\n===== TEST FILE READING =====")

        content = reader.read_file(
            "reader-test",
            "main.py",
        )

        assert content == "print('Hello ODYSSEUS')"

        print("File contents read: PASSED")

        print("\n===== TEST NESTED FILE READING =====")

        nested_content = reader.read_file(
            "reader-test",
            "src/app.py",
        )

        assert nested_content == "print('Nested file')"

        print("Nested file read: PASSED")

        print("\n===== TEST MISSING FILE =====")

        expect_exception(
            FileNotFoundError,
            reader.read_file,
            "reader-test",
            "missing.py",
        )

        print("Missing file rejected: PASSED")

        print("\n===== TEST DIRECTORY READING =====")

        expect_exception(
            IsADirectoryError,
            reader.read_file,
            "reader-test",
            "src",
        )

        print("Directory rejected: PASSED")

        print("\n===== TEST PATH TRAVERSAL =====")

        expect_exception(
            PermissionError,
            reader.read_file,
            "reader-test",
            "../outside.txt",
        )

        print("Path traversal rejected: PASSED")

        print("\n===== TEST RESTRICTED FILES =====")

        restricted_paths = [
            ".env",
            ".env.local",
            ".git/config",
            ".venv/bin/python",
            "node_modules/package",
        ]

        for path in restricted_paths:
            expect_exception(
                PermissionError,
                reader.read_file,
                "reader-test",
                path,
            )

        print("Restricted paths rejected: PASSED")

        print("\n===== TEST BINARY FILE =====")

        binary_file = project / "image.bin"
        binary_file.write_bytes(
            b"\x00\x01\x02\x03"
        )

        expect_exception(
            ValueError,
            reader.read_file,
            "reader-test",
            "image.bin",
        )

        print("Binary file rejected: PASSED")

        print("\n===== TEST INVALID UTF-8 =====")

        invalid_file = project / "invalid.txt"
        invalid_file.write_bytes(
            b"\xff\xfe\xfa"
        )

        expect_exception(
            ValueError,
            reader.read_file,
            "reader-test",
            "invalid.txt",
        )

        print("Invalid UTF-8 rejected: PASSED")

        print("\n===== TEST FILE SIZE LIMIT =====")

        large_file = project / "large.txt"
        large_file.write_bytes(
            b"A" * (reader.MAX_FILE_SIZE + 1)
        )

        expect_exception(
            ValueError,
            reader.read_file,
            "reader-test",
            "large.txt",
        )

        print("Files over 1 MB rejected: PASSED")

        print("\n===== TEST SYMBOLIC LINK =====")

        outside_file = Path(temp_dir) / "outside.txt"
        outside_file.write_text(
            "This file must remain inaccessible.",
            encoding="utf-8",
        )

        link = project / "external-link.txt"

        try:
            link.symlink_to(outside_file)

        except (OSError, NotImplementedError) as error:
            print(
                "Symbolic link test skipped: "
                f"{error}"
            )

        else:
            expect_exception(
                PermissionError,
                reader.read_file,
                "reader-test",
                "external-link.txt",
            )

            print("Symbolic link rejected: PASSED")

        print("\n===== TEST INVALID PROJECT =====")

        expect_exception(
            FileNotFoundError,
            reader.read_file,
            "missing-project",
            "main.py",
        )

        print("Missing project rejected: PASSED")

        print("\n===== ALL PROJECT READER TESTS PASSED =====")


if __name__ == "__main__":
    main()
