import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from unittest.mock import AsyncMock, patch

from app.core.developer_executor import DeveloperExecutor, DeveloperToolbox
from app.core.sandbox import DockerSandbox
from tests.test_developer_gate import ScriptedModel, call, new_repo, make_task


class SandboxNetworkPolicyTests(unittest.IsolatedAsyncioTestCase):
    async def test_network_requires_explicit_opt_in(self):
        with patch.dict(os.environ, {"ODYSSEUS_SANDBOX_ENABLED": "true"}, clear=True):
            with self.assertRaises(PermissionError):
                await DockerSandbox().run(".", ["true"], network=True)

    async def test_install_uses_bridge_network_and_env_only_when_allowed(self):
        env = {"ODYSSEUS_SANDBOX_ENABLED": "true", "ODYSSEUS_SANDBOX_ALLOW_INSTALL": "true"}
        captured = {}

        class Proc:
            returncode = 0
            async def communicate(self):
                return b"ok", b""

        async def fake_exec(*command, **kwargs):
            captured["command"] = list(command)
            return Proc()

        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, env, clear=True):
                sandbox = DockerSandbox()
                with patch.object(DockerSandbox, "available", return_value=True), \
                     patch("asyncio.create_subprocess_exec", fake_exec):
                    result = await sandbox.run(
                        tmp, ["npm", "install"], runtime="node",
                        network=True, env={"HOME": "/tmp"},
                    )
        command = captured["command"]
        self.assertEqual(command[command.index("--network") + 1], "bridge")
        self.assertIn("HOME=/tmp", command)
        self.assertTrue(result["network"])

    async def test_default_run_has_no_network(self):
        captured = {}

        class Proc:
            returncode = 0
            async def communicate(self):
                return b"", b""

        async def fake_exec(*command, **kwargs):
            captured["command"] = list(command)
            return Proc()

        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"ODYSSEUS_SANDBOX_ENABLED": "true"}, clear=True):
                with patch.object(DockerSandbox, "available", return_value=True), \
                     patch("asyncio.create_subprocess_exec", fake_exec):
                    await DockerSandbox().run(tmp, ["true"])
        command = captured["command"]
        self.assertEqual(command[command.index("--network") + 1], "none")

    async def test_invalid_env_names_rejected(self):
        with patch.dict(os.environ, {"ODYSSEUS_SANDBOX_ENABLED": "true"}, clear=True):
            with patch.object(DockerSandbox, "available", return_value=True):
                with self.assertRaises(ValueError):
                    await DockerSandbox().run(".", ["true"], env={"A=B": "x"})


class InstallToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_install_blocked_unless_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            toolbox = DeveloperToolbox(tmp, allow_code_execution=True)
            toolbox.write_file("package.json", "{}")
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaisesRegex(PermissionError, "disabled"):
                    await toolbox.run_check("npm_install")

    async def test_npm_install_disables_scripts_and_allows_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            toolbox = DeveloperToolbox(tmp, allow_code_execution=True)
            toolbox.write_file("package.json", "{}")
            fake = AsyncMock(return_value={
                "returncode": 0, "passed": True, "stdout": "added", "stderr": "",
                "isolated": True, "runtime": "node",
            })
            with patch("app.core.developer_executor.DockerSandbox") as cls:
                cls.return_value.allow_install = True
                cls.return_value.run = fake
                result = await toolbox.run_check("npm_install")
        args = fake.await_args.args[1]
        self.assertIn("--ignore-scripts", args)
        self.assertTrue(fake.await_args.kwargs["network"])
        self.assertTrue(result["passed"])

    def test_sandbox_deps_directory_is_not_readable_by_developer(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sandbox-deps").mkdir()
            (Path(tmp) / ".sandbox-deps" / "x.py").write_text("x")
            toolbox = DeveloperToolbox(tmp)
            with self.assertRaises(PermissionError):
                toolbox.read_file(".sandbox-deps/x.py")


class VerificationStageTests(unittest.IsolatedAsyncioTestCase):
    async def test_failed_build_is_sent_back_for_repair_then_passes(self):
        pkg = json.dumps({"scripts": {"build": "tsc"}})
        model = ScriptedModel([
            call(action="write_file", path="package.json", content=pkg),
            call(action="finish", summary="written"),
            call(action="write_file", path="fixed.txt", content="fix"),
            call(action="finish", summary="fixed the build"),
        ])
        outcomes = iter([
            {"command": "npm --ignore-scripts run build", "returncode": 1,
             "passed": False, "output": "error TS2304: Cannot find name 'x'", "isolated": True},
            {"command": "npm --ignore-scripts run build", "returncode": 0,
             "passed": True, "output": "built", "isolated": True},
        ])

        async def fake_check(self_, command, target=None):
            if command == "npm_build":
                return next(outcomes)
            raise AssertionError(command)

        with tempfile.TemporaryDirectory() as logs, new_repo() as tmp:
            (Path(tmp) / "node_modules").mkdir()
            with patch.dict(os.environ, {"ODYSSEUS_LOG_DIR": logs, "ODYSSEUS_PLANNER": "off"}), \
                 patch("app.core.developer_executor.DockerSandbox") as cls, \
                 patch.object(DeveloperToolbox, "run_check", fake_check):
                cls.return_value.available.return_value = True
                result = await DeveloperExecutor(model, allow_code_execution=True).execute(
                    make_task("Build it"), tmp
                )
            artifacts = list(Path(logs).rglob("*.txt"))
        self.assertTrue(result["sandbox"]["ran"])
        self.assertEqual(result["sandbox"]["failed"], [])
        self.assertIn("Sandbox repair round 1", result["summary"])
        self.assertIn("npm_build: passed", result["report"])
        self.assertEqual(len(artifacts), 2)
        repair = model.requests[2]["messages"][1]["content"]
        self.assertIn("AUTOMATIC BUILD/TEST OR COMPLETENESS CHECKS FAILED", repair)
        self.assertIn("TS2304", repair)

    async def test_report_says_not_run_when_execution_disabled(self):
        model = ScriptedModel([
            call(action="write_file", path="package.json", content='{"scripts":{"build":"x"}}'),
            call(action="finish", summary="done"),
        ])
        with new_repo() as tmp:
            result = await DeveloperExecutor(model).execute(make_task("x"), tmp)
        self.assertFalse(result["sandbox"]["ran"])
        self.assertIn("Sandbox build/test: NOT RUN", result["report"])

    async def test_generated_directories_are_never_committed(self):
        model = ScriptedModel([
            call(action="write_file", path="a.txt", content="real"),
            call(action="finish", summary="ok"),
        ])
        with new_repo() as tmp:
            for d in ("node_modules/pkg", ".next", ".sandbox-deps"):
                (Path(tmp) / d).mkdir(parents=True)
                (Path(tmp) / d / "junk.js").write_text("x")
            result = await DeveloperExecutor(model).execute(make_task("x"), tmp)
            tracked = subprocess.run(
                ["git", "-C", tmp, "ls-files"], capture_output=True, text=True
            ).stdout.split()
        self.assertEqual(tracked, ["a.txt"])
        self.assertIsNotNone(result["commit"])
