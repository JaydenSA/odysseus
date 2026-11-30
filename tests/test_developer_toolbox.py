import tempfile
import unittest
from unittest.mock import AsyncMock, patch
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

    async def test_json_validation_passes_without_code_execution(self):
        self.toolbox.write_file("package.json", '{"name": "example", "version": "1.0.0"}')

        result = await self.toolbox.run_check("validate", "package.json")

        self.assertTrue(result["passed"])
        self.assertEqual(result["returncode"], 0)

    async def test_invalid_json_validation_reports_error(self):
        self.toolbox.write_file("tsconfig.json", '{"compilerOptions": }')

        result = await self.toolbox.run_check("validate", "tsconfig.json")

        self.assertFalse(result["passed"])
        self.assertEqual(result["returncode"], 1)
        self.assertIn("JSONDecodeError", result["output"])

    async def test_toml_validation_passes_without_code_execution(self):
        self.toolbox.write_file(
            "pyproject.toml",
            '[project]\nname = "example"\nversion = "1.0.0"\n',
        )

        result = await self.toolbox.run_check("validate", "pyproject.toml")

        self.assertTrue(result["passed"])

    async def test_invalid_toml_validation_reports_error(self):
        self.toolbox.write_file("invalid.toml", "name = [unfinished")

        result = await self.toolbox.run_check("validate", "invalid.toml")

        self.assertFalse(result["passed"])
        self.assertEqual(result["returncode"], 1)
        self.assertIn("TOMLDecodeError", result["output"])

    async def test_validation_rejects_unsupported_file_types(self):
        self.toolbox.write_file("app.ts", "export default 1;")

        with self.assertRaises(ValueError):
            await self.toolbox.run_check("validate", "app.ts")

    async def test_node_check_is_disabled_by_default(self):
        self.toolbox.write_file("app.js", "const value = 42;")

        with self.assertRaises(PermissionError):
            await self.toolbox.run_check("node_check", "app.js")

    async def test_node_check_rejects_unsupported_extensions(self):
        with self.assertRaises(ValueError):
            await self.toolbox.run_check("node_check", "app.tsx")

    async def test_node_check_rejects_paths_outside_worktree(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)

        with self.assertRaises(PermissionError):
            await toolbox.run_check("node_check", "../outside.js")

    async def test_node_check_uses_isolated_node_runtime(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file("app.js", "const value = 42;")

        sandbox_result = {
            "returncode": 0,
            "passed": True,
            "stdout": "",
            "stderr": "",
            "isolated": True,
            "runtime": "node",
        }

        with patch(
            "app.core.developer_executor.DockerSandbox"
        ) as sandbox_class:
            sandbox_class.return_value.run = AsyncMock(
                return_value=sandbox_result
            )

            result = await toolbox.run_check("node_check", "app.js")

        sandbox_class.return_value.run.assert_awaited_once_with(
            self.root,
            ["node", "--check", "app.js"],
            runtime="node",
        )
        self.assertTrue(result["passed"])
        self.assertTrue(result["isolated"])
        self.assertEqual(result["runtime"], "node")

    async def test_node_check_reports_syntax_errors(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file("broken.js", "const value = ;")

        with patch(
            "app.core.developer_executor.DockerSandbox"
        ) as sandbox_class:
            sandbox_class.return_value.run = AsyncMock(
                return_value={
                    "returncode": 1,
                    "passed": False,
                    "stdout": "",
                    "stderr": "SyntaxError",
                    "isolated": True,
                    "runtime": "node",
                }
            )

            result = await toolbox.run_check("node_check", "broken.js")

        self.assertFalse(result["passed"])
        self.assertEqual(result["returncode"], 1)
        self.assertIn("SyntaxError", result["output"])

    async def test_typescript_check_is_disabled_by_default(self):
        self.toolbox.write_file("tsconfig.json", "{}")

        with self.assertRaises(PermissionError):
            await self.toolbox.run_check("typescript_check", "tsconfig.json")

    async def test_typescript_check_requires_tsconfig_json(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)

        with self.assertRaises(ValueError):
            await toolbox.run_check("typescript_check", "app.ts")

    async def test_typescript_check_requires_existing_configuration(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)

        with self.assertRaises(FileNotFoundError):
            await toolbox.run_check("typescript_check", "tsconfig.json")

    async def test_typescript_check_requires_local_compiler(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file("tsconfig.json", "{}")

        with self.assertRaises(FileNotFoundError):
            await toolbox.run_check("typescript_check", "tsconfig.json")

    async def test_typescript_check_uses_isolated_node_runtime(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file("tsconfig.json", '{"compilerOptions": {"noEmit": true}}')

        compiler = self.root / "node_modules" / ".bin" / "tsc"
        compiler.parent.mkdir(parents=True)
        compiler.write_text("# local TypeScript compiler placeholder", encoding="utf-8")

        sandbox_result = {
            "returncode": 0,
            "passed": True,
            "stdout": "",
            "stderr": "",
            "isolated": True,
            "runtime": "node",
        }

        with patch(
            "app.core.developer_executor.DockerSandbox"
        ) as sandbox_class:
            sandbox_class.return_value.run = AsyncMock(
                return_value=sandbox_result
            )

            result = await toolbox.run_check(
                "typescript_check", "tsconfig.json"
            )

        sandbox_class.return_value.run.assert_awaited_once_with(
            self.root,
            [
                "node",
                "node_modules/.bin/tsc",
                "--noEmit",
                "--pretty",
                "false",
                "--project",
                "tsconfig.json",
            ],
            runtime="node",
        )
        self.assertTrue(result["passed"])
        self.assertTrue(result["isolated"])
        self.assertEqual(result["runtime"], "node")

    async def test_typescript_check_reports_compiler_errors(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file("tsconfig.json", "{}")

        compiler = self.root / "node_modules" / ".bin" / "tsc"
        compiler.parent.mkdir(parents=True)
        compiler.write_text("# local TypeScript compiler placeholder", encoding="utf-8")

        with patch(
            "app.core.developer_executor.DockerSandbox"
        ) as sandbox_class:
            sandbox_class.return_value.run = AsyncMock(
                return_value={
                    "returncode": 2,
                    "passed": False,
                    "stdout": "",
                    "stderr": "Type error: string is not assignable to number",
                    "isolated": True,
                    "runtime": "node",
                }
            )

            result = await toolbox.run_check(
                "typescript_check", "tsconfig.json"
            )

        self.assertFalse(result["passed"])
        self.assertEqual(result["returncode"], 2)
        self.assertIn("Type error", result["output"])

    async def test_npm_checks_are_disabled_by_default(self):
        with self.assertRaises(PermissionError):
            await self.toolbox.run_check("npm_build")

        with self.assertRaises(PermissionError):
            await self.toolbox.run_check("npm_test")

    async def test_npm_check_requires_package_json(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)

        with self.assertRaises(FileNotFoundError):
            await toolbox.run_check("npm_build")

    async def test_npm_check_rejects_invalid_package_json(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file("package.json", "{invalid")

        with self.assertRaises(ValueError):
            await toolbox.run_check("npm_build")

    async def test_npm_check_rejects_non_object_package_json(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file("package.json", "[]")

        with self.assertRaises(ValueError):
            await toolbox.run_check("npm_build")

    async def test_npm_check_requires_requested_script(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file(
            "package.json",
            '{"scripts": {"build": "next build"}}',
        )

        with self.assertRaises(ValueError):
            await toolbox.run_check("npm_test")

    async def test_npm_check_requires_existing_node_modules(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file(
            "package.json",
            '{"scripts": {"build": "next build"}}',
        )

        with self.assertRaises(FileNotFoundError):
            await toolbox.run_check("npm_build")

    async def test_npm_build_and_test_use_isolated_node_runtime(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file(
            "package.json",
            '{"scripts": {"build": "next build", "test": "vitest run"}}',
        )
        (self.root / "node_modules").mkdir()

        sandbox_result = {
            "returncode": 0,
            "passed": True,
            "stdout": "Command completed",
            "stderr": "",
            "isolated": True,
            "runtime": "node",
        }

        with patch(
            "app.core.developer_executor.DockerSandbox"
        ) as sandbox_class:
            sandbox_class.return_value.run = AsyncMock(
                return_value=sandbox_result
            )

            build_result = await toolbox.run_check("npm_build")
            test_result = await toolbox.run_check("npm_test")

        calls = sandbox_class.return_value.run.await_args_list

        self.assertEqual(len(calls), 2)
        self.assertEqual(
            calls[0].args,
            (self.root, ["npm", "--ignore-scripts", "run", "build"]),
        )
        self.assertEqual(
            calls[1].args,
            (self.root, ["npm", "--ignore-scripts", "run", "test"]),
        )
        for call in calls:
            self.assertEqual(call.kwargs["runtime"], "node")
            self.assertEqual(call.kwargs["env"]["HOME"], "/tmp")
            self.assertNotIn("network", call.kwargs)
        self.assertTrue(build_result["passed"])
        self.assertTrue(test_result["passed"])
        self.assertTrue(build_result["isolated"])
        self.assertTrue(test_result["isolated"])

    async def test_npm_check_reports_script_failure(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        toolbox.write_file(
            "package.json",
            '{"scripts": {"build": "next build"}}',
        )
        (self.root / "node_modules").mkdir()

        with patch(
            "app.core.developer_executor.DockerSandbox"
        ) as sandbox_class:
            sandbox_class.return_value.run = AsyncMock(
                return_value={
                    "returncode": 1,
                    "passed": False,
                    "stdout": "",
                    "stderr": "Build failed",
                    "isolated": True,
                    "runtime": "node",
                }
            )

            result = await toolbox.run_check("npm_build")

        self.assertFalse(result["passed"])
        self.assertEqual(result["returncode"], 1)
        self.assertIn("Build failed", result["output"])

    async def test_test_execution_remains_disabled_by_default(self):
        with self.assertRaises(PermissionError):
            await self.toolbox.run_check("unittest")


    def test_write_multiple_files_and_create_directories(self):
        result = self.toolbox.write_files([
            {"path": "src/app.ts", "content": "export default 1;"},
            {"path": "src/components/card.tsx", "content": "export const Card = () => null;"},
            {"path": "package.json", "content": '{"name":"example"}'},
        ])

        self.assertEqual(result["files_written"], 3)
        self.assertTrue((self.root / "src/app.ts").is_file())
        self.assertTrue((self.root / "src/components/card.tsx").is_file())
        self.assertEqual(
            self.toolbox.read_file("package.json"),
            '{"name":"example"}',
        )

    def test_batch_rejects_unsafe_path_without_writing_any_files(self):
        with self.assertRaises(PermissionError):
            self.toolbox.write_files([
                {"path": "safe.txt", "content": "should not be written"},
                {"path": "../outside.txt", "content": "forbidden"},
            ])

        self.assertFalse((self.root / "safe.txt").exists())

    def test_batch_rejects_duplicate_paths(self):
        with self.assertRaises(ValueError):
            self.toolbox.write_files([
                {"path": "same.txt", "content": "first"},
                {"path": "same.txt", "content": "second"},
            ])

        self.assertFalse((self.root / "same.txt").exists())

    def test_batch_rejects_more_than_50_files(self):
        files = [
            {"path": f"file-{index}.txt", "content": "x"}
            for index in range(51)
        ]

        with self.assertRaises(ValueError):
            self.toolbox.write_files(files)

        self.assertEqual(list(self.root.iterdir()), [])

    def test_batch_rejects_total_size_over_5_mb(self):
        files = [
            {"path": f"file-{index}.txt", "content": "x" * 900_000}
            for index in range(6)
        ]

        with self.assertRaises(ValueError):
            self.toolbox.write_files(files)

        self.assertEqual(list(self.root.iterdir()), [])

    def test_batch_rejects_environment_files(self):
        with self.assertRaises(PermissionError):
            self.toolbox.write_files([
                {"path": "safe.txt", "content": "safe"},
                {"path": ".env", "content": "SECRET=value"},
            ])

        self.assertFalse((self.root / "safe.txt").exists())


if __name__ == "__main__":
    unittest.main()
