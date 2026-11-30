"""Real Docker sandbox tests (no mocks).

These run actual containers, so they are skipped automatically when Docker or
the default images are not available locally. ODYSSEUS never pulls images, and
neither do these tests. Set ODYSSEUS_SKIP_DOCKER_TESTS=1 to skip them anyway.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.core.developer_executor import DeveloperExecutor, DeveloperToolbox
from app.core.sandbox import DockerSandbox

PYTHON_IMAGE = DockerSandbox.DEFAULT_IMAGES["python"]
NODE_IMAGE = DockerSandbox.DEFAULT_IMAGES["node"]


def _image_present(image: str) -> bool:
    docker = shutil.which("docker")
    if not docker:
        return False
    try:
        return subprocess.run([docker, "image", "inspect", image], capture_output=True,
                              timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


SKIP = os.getenv("ODYSSEUS_SKIP_DOCKER_TESTS") == "1"
HAVE_PYTHON = not SKIP and _image_present(PYTHON_IMAGE)
HAVE_NODE = not SKIP and _image_present(NODE_IMAGE)
SANDBOX_ENV = {
    "ODYSSEUS_SANDBOX_ENABLED": "true",
    "ODYSSEUS_SANDBOX_ALLOW_INSTALL": "false",
    "ODYSSEUS_SANDBOX_IMAGE": PYTHON_IMAGE,
    "ODYSSEUS_SANDBOX_NODE_IMAGE": NODE_IMAGE,
    "ODYSSEUS_SANDBOX_TIMEOUT": "60",
}

PASSING_TEST = "import unittest\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertEqual(1 + 1, 2)\n"
FAILING_TEST = "import unittest\n\nclass T(unittest.TestCase):\n    def test_bad(self):\n        self.assertEqual(1 + 1, 3)\n"


def _python_project(root: Path, test_body: str) -> None:
    (root / "tests").mkdir()
    (root / "tests" / "__init__.py").write_text("")
    (root / "tests" / "test_app.py").write_text(test_body)


@unittest.skipUnless(HAVE_PYTHON, f"Docker or image {PYTHON_IMAGE} not available")
class RealSandboxIsolationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = patch.dict(os.environ, SANDBOX_ENV)
        self.env.start()

    async def asyncTearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    async def run_py(self, code: str) -> dict:
        return await DockerSandbox().run(self.root, ["python", "-c", code])

    async def test_command_runs_in_container_and_sees_workspace(self):
        (self.root / "hello.txt").write_text("from host")
        result = await self.run_py("print(open('/workspace/hello.txt').read())")
        self.assertTrue(result["passed"], result)
        self.assertIn("from host", result["stdout"])
        self.assertTrue(result["isolated"])
        self.assertFalse(result["network"])

    async def test_network_is_disabled(self):
        result = await self.run_py(
            "import socket\n"
            "try:\n"
            "    socket.create_connection(('1.1.1.1', 53), timeout=3); print('CONNECTED')\n"
            "except OSError as e:\n"
            "    print('BLOCKED', e)\n"
        )
        self.assertIn("BLOCKED", result["stdout"], result)
        self.assertNotIn("CONNECTED", result["stdout"])

    async def test_root_filesystem_is_read_only_and_runs_as_host_user(self):
        result = await self.run_py(
            "import os\n"
            "print('uid', os.getuid())\n"
            "try:\n"
            "    open('/etc/odysseus-probe', 'w'); print('WROTE')\n"
            "except OSError:\n"
            "    print('READONLY')\n"
        )
        self.assertIn("READONLY", result["stdout"], result)
        self.assertIn(f"uid {os.getuid()}", result["stdout"])

    async def test_nonzero_exit_is_reported_as_failure(self):
        result = await self.run_py("raise SystemExit(3)")
        self.assertFalse(result["passed"])
        self.assertEqual(result["returncode"], 3)

    async def test_disabled_sandbox_refuses_without_host_fallback(self):
        with patch.dict(os.environ, {"ODYSSEUS_SANDBOX_ENABLED": "false"}):
            from app.core.sandbox import SandboxUnavailable
            with self.assertRaises(SandboxUnavailable):
                await DockerSandbox().run(self.root, ["python", "-c", "print(1)"])


@unittest.skipUnless(HAVE_PYTHON, f"Docker or image {PYTHON_IMAGE} not available")
class RealVerificationStageTests(unittest.IsolatedAsyncioTestCase):
    """The Developer's post-task build/test stage against real containers."""

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        self.root.mkdir()
        self.logs = Path(self.tmp.name) / "logs"
        self.env = patch.dict(os.environ, {**SANDBOX_ENV, "ODYSSEUS_LOG_DIR": str(self.logs)})
        self.env.start()
        self.executor = DeveloperExecutor(model_client=None, allow_code_execution=True)
        self.task = SimpleNamespace(id="docker-it", title="T", description="d",
                                    git_repository_path=None)

    async def asyncTearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    async def verify(self):
        toolbox = DeveloperToolbox(self.root, allow_code_execution=True)
        history: list = []
        return await self.executor._run_verification(self.task, toolbox, history), history

    async def test_passing_project_runs_and_saves_artifact(self):
        _python_project(self.root, PASSING_TEST)
        outcome, history = await self.verify()
        self.assertTrue(outcome["ran"], outcome)
        self.assertEqual(outcome["failed"], [])
        self.assertEqual([r["check"] for r in outcome["results"]], ["unittest"])
        self.assertTrue(outcome["results"][0]["isolated"])
        artifact = Path(outcome["results"][0]["artifact"])
        self.assertTrue(artifact.is_file())
        self.assertIn("passed: True", artifact.read_text())
        self.assertTrue(history)

    async def test_failing_project_is_reported_for_repair(self):
        _python_project(self.root, FAILING_TEST)
        outcome, _ = await self.verify()
        self.assertTrue(outcome["ran"])
        self.assertEqual(len(outcome["failed"]), 1)
        self.assertIn("test_bad", outcome["failed"][0]["output"])

    async def test_pip_install_is_skipped_without_install_permission(self):
        _python_project(self.root, PASSING_TEST)
        (self.root / "requirements.txt").write_text("requests\n")
        outcome, _ = await self.verify()
        first = outcome["results"][0]
        self.assertEqual(first["check"], "pip_install")
        self.assertTrue(first.get("skipped"), first)
        self.assertFalse((self.root / ".sandbox-deps").exists())


@unittest.skipUnless(HAVE_NODE, f"Docker or image {NODE_IMAGE} not available")
class RealNodeSandboxTests(unittest.IsolatedAsyncioTestCase):
    async def test_node_syntax_check_runs_in_container(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, SANDBOX_ENV):
            root = Path(tmp)
            (root / "ok.js").write_text("console.log('ok');\n")
            (root / "bad.js").write_text("function (\n")
            toolbox = DeveloperToolbox(root, allow_code_execution=True)
            good = await toolbox.run_check("node_check", "ok.js")
            bad = await toolbox.run_check("node_check", "bad.js")
        self.assertTrue(good["passed"], good)
        self.assertFalse(bad["passed"], bad)


if __name__ == "__main__":
    unittest.main()
