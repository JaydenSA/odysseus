import tempfile
import unittest
from pathlib import Path

from app.core.developer_executor import DeveloperToolbox


class TestDeveloperToolbox(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.toolbox = DeveloperToolbox(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_write_and_read_file_inside_worktree(self):
        self.toolbox.write_file("src/example.py", "print('ok')\n")
        self.assertEqual(self.toolbox.read_file("src/example.py"), "print('ok')\n")

    def test_rejects_path_traversal(self):
        with self.assertRaises(PermissionError):
            self.toolbox.write_file("../outside.txt", "no")

    def test_rejects_environment_files(self):
        with self.assertRaises(PermissionError):
            self.toolbox.read_file(".env")

    def test_rejects_symlinks(self):
        outside = self.root.parent / "outside.txt"
        outside.write_text("secret", encoding="utf-8")
        try:
            (self.root / "link.txt").symlink_to(outside)
            with self.assertRaises(PermissionError):
                self.toolbox.read_file("link.txt")
        finally:
            outside.unlink(missing_ok=True)

    async def test_code_execution_disabled_by_default(self):
        with self.assertRaises(PermissionError):
            await self.toolbox.run_check("unittest")

    async def test_compile_check_runs_without_enabling_code_execution(self):
        self.toolbox.write_file("sample.py", "value = 42\n")
        result = await self.toolbox.run_check("compile", "sample.py")
        self.assertTrue(result["passed"])
        self.assertEqual(result["returncode"], 0)
        self.assertIn("Syntax compilation passed", result["output"])

    async def test_compile_check_reports_syntax_errors_without_execution(self):
        self.toolbox.write_file("broken.py", "def unfinished(:\n    pass\n")
        result = await self.toolbox.run_check("compile", "broken.py")
        self.assertFalse(result["passed"])
        self.assertEqual(result["returncode"], 1)
        self.assertIn("SyntaxError", result["output"])

    async def test_test_execution_remains_disabled_by_default(self):
        with self.assertRaises(PermissionError):
            await self.toolbox.run_check("unittest")


if __name__ == "__main__":
    unittest.main()
