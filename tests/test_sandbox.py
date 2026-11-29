import asyncio
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app.core.sandbox import DockerSandbox, SandboxUnavailable


class TestDockerSandbox(unittest.IsolatedAsyncioTestCase):

    def sandbox_env(self, **overrides):
        env = {
            "ODYSSEUS_SANDBOX_ENABLED": "true",
            "ODYSSEUS_SANDBOX_IMAGE": "python:3.12-slim",
            "ODYSSEUS_SANDBOX_NODE_IMAGE": "node:22-bookworm-slim",
            "ODYSSEUS_SANDBOX_MEMORY": "1g",
            "ODYSSEUS_SANDBOX_CPUS": "1.5",
            "ODYSSEUS_SANDBOX_PIDS": "128",
            "ODYSSEUS_SANDBOX_TIMEOUT": "120",
            "ODYSSEUS_SANDBOX_NETWORK": "bridge",
        }
        env.update(overrides)
        return env

    def successful_docker_checks(self):
        return [
            subprocess.CompletedProcess(
                args=["docker", "info"],
                returncode=0,
                stdout="29.9.3",
                stderr="",
            ),
            subprocess.CompletedProcess(
                args=["docker", "image", "inspect"],
                returncode=0,
                stdout="[]",
                stderr="",
            ),
        ]

    def test_execution_is_disabled_by_default(self):
        with patch.dict("os.environ", {}, clear=True):
            sandbox = DockerSandbox()
            self.assertFalse(sandbox.available())

    def test_execution_is_unavailable_when_docker_is_missing(self):
        with patch.dict("os.environ", self.sandbox_env(), clear=True):
            with patch("app.core.sandbox.shutil.which", return_value=None):
                self.assertFalse(DockerSandbox().available())

    def test_execution_is_unavailable_when_daemon_is_down(self):
        with patch.dict("os.environ", self.sandbox_env(), clear=True):
            with patch(
                "app.core.sandbox.shutil.which",
                return_value="/usr/bin/docker",
            ):
                with patch(
                    "app.core.sandbox.subprocess.run",
                    return_value=subprocess.CompletedProcess(
                        args=["docker", "info"],
                        returncode=1,
                        stdout="",
                        stderr="Docker is unavailable",
                    ),
                ):
                    self.assertFalse(DockerSandbox().available())

    def test_execution_is_unavailable_when_image_is_missing(self):
        checks = self.successful_docker_checks()
        checks[1].returncode = 1

        with patch.dict("os.environ", self.sandbox_env(), clear=True):
            with patch(
                "app.core.sandbox.shutil.which",
                return_value="/usr/bin/docker",
            ):
                with patch(
                    "app.core.sandbox.subprocess.run",
                    side_effect=checks,
                ):
                    self.assertFalse(DockerSandbox().available("node"))

    def test_selects_python_and_node_images(self):
        with patch.dict("os.environ", self.sandbox_env(), clear=True):
            sandbox = DockerSandbox()

            self.assertEqual(
                sandbox.images["python"],
                "python:3.12-slim",
            )
            self.assertEqual(
                sandbox.images["node"],
                "node:22-bookworm-slim",
            )

    def test_rejects_unknown_runtime(self):
        with patch.dict("os.environ", self.sandbox_env(), clear=True):
            sandbox = DockerSandbox()

            self.assertFalse(sandbox.available("ruby"))

    async def test_unavailable_sandbox_never_executes_on_host(self):
        with patch.dict(
            "os.environ",
            self.sandbox_env(ODYSSEUS_SANDBOX_ENABLED="false"),
            clear=True,
        ):
            sandbox = DockerSandbox()

            with patch(
                "app.core.sandbox.asyncio.create_subprocess_exec",
                new_callable=AsyncMock,
            ) as execute:
                with tempfile.TemporaryDirectory() as temp:
                    with self.assertRaises(SandboxUnavailable):
                        await sandbox.run(temp, ["python", "--version"])

                execute.assert_not_awaited()

    async def test_docker_command_enforces_security_settings(self):
        with patch.dict("os.environ", self.sandbox_env(), clear=True):
            with patch(
                "app.core.sandbox.shutil.which",
                return_value="/usr/bin/docker",
            ):
                with patch(
                    "app.core.sandbox.subprocess.run",
                    side_effect=self.successful_docker_checks(),
                ):
                    sandbox = DockerSandbox()

                    process = unittest.mock.Mock()
                    process.communicate = AsyncMock(
                        return_value=(b"Python OK", b"")
                    )
                    process.returncode = 0

                    with tempfile.TemporaryDirectory() as temp:
                        with patch(
                            "app.core.sandbox.asyncio.create_subprocess_exec",
                            new_callable=AsyncMock,
                            return_value=process,
                        ) as execute:
                            result = await sandbox.run(
                                temp,
                                ["python", "--version"],
                            )

            command = execute.await_args.args

            self.assertIn("--pull=never", command)
            self.assertIn("--network", command)
            self.assertEqual(
                command[command.index("--network") + 1],
                "none",
            )

            self.assertIn("--memory", command)
            self.assertIn("1g", command)
            self.assertIn("--cpus", command)
            self.assertIn("1.5", command)
            self.assertIn("--pids-limit", command)
            self.assertIn("128", command)

            self.assertIn("--read-only", command)
            self.assertIn("--cap-drop", command)
            self.assertIn("ALL", command)
            self.assertIn("--security-opt", command)
            self.assertIn("no-new-privileges", command)
            self.assertIn("--user", command)
            user_index = command.index("--user")
            self.assertEqual(
                command[user_index + 1],
                f"{__import__('os').getuid()}:{__import__('os').getgid()}",
            )

            self.assertIn("python:3.12-slim", command)
            self.assertTrue(result["passed"])
            self.assertTrue(result["isolated"])
            self.assertEqual(result["stdout"], "Python OK")
            self.assertEqual(result["runtime"], "python")

    async def test_node_runtime_uses_node_image(self):
        with patch.dict("os.environ", self.sandbox_env(), clear=True):
            with patch(
                "app.core.sandbox.shutil.which",
                return_value="/usr/bin/docker",
            ):
                with patch(
                    "app.core.sandbox.subprocess.run",
                    side_effect=self.successful_docker_checks(),
                ):
                    sandbox = DockerSandbox()

                    process = unittest.mock.Mock()
                    process.communicate = AsyncMock(
                        return_value=(b"v22.0.0", b"")
                    )
                    process.returncode = 0

                    with tempfile.TemporaryDirectory() as temp:
                        with patch(
                            "app.core.sandbox.asyncio.create_subprocess_exec",
                            new_callable=AsyncMock,
                            return_value=process,
                        ) as execute:
                            result = await sandbox.run(
                                temp,
                                ["node", "--version"],
                                runtime="node",
                            )

            command = execute.await_args.args

            self.assertIn("node:22-bookworm-slim", command)
            self.assertEqual(result["runtime"], "node")
            self.assertTrue(result["passed"])

    async def test_timeout_forces_container_cleanup(self):
        with patch.dict("os.environ", self.sandbox_env(), clear=True):
            with patch(
                "app.core.sandbox.shutil.which",
                return_value="/usr/bin/docker",
            ):
                with patch(
                    "app.core.sandbox.subprocess.run",
                    side_effect=self.successful_docker_checks(),
                ):
                    sandbox = DockerSandbox()

                    process = unittest.mock.Mock()
                    process.communicate = AsyncMock(
                        side_effect=[
                            asyncio.TimeoutError(),
                            (b"", b""),
                        ]
                    )
                    process.kill = unittest.mock.Mock()

                    cleanup = unittest.mock.Mock()
                    cleanup.communicate = AsyncMock(
                        return_value=(b"", b"")
                    )

                    with tempfile.TemporaryDirectory() as temp:
                        with patch(
                            "app.core.sandbox.asyncio.create_subprocess_exec",
                            new_callable=AsyncMock,
                            side_effect=[process, cleanup],
                        ) as execute:
                            with self.assertRaisesRegex(
                                TimeoutError,
                                "cleanup was attempted",
                            ):
                                await sandbox.run(
                                    temp,
                                    ["python", "--version"],
                                )

                    process.kill.assert_called_once()
                    self.assertEqual(execute.await_count, 2)

                    run_command = execute.await_args_list[0].args
                    cleanup_command = execute.await_args_list[1].args

                    self.assertIn("--name", run_command)
                    container_name = run_command[
                        run_command.index("--name") + 1
                    ]

                    self.assertEqual(
                        cleanup_command,
                        ("docker", "rm", "--force", container_name),
                    )
                    cleanup.communicate.assert_awaited_once()

    async def test_rejects_invalid_project_directory(self):
        with patch.dict("os.environ", self.sandbox_env(), clear=True):
            with patch(
                "app.core.sandbox.shutil.which",
                return_value="/usr/bin/docker",
            ):
                with patch(
                    "app.core.sandbox.subprocess.run",
                    side_effect=self.successful_docker_checks(),
                ):
                    sandbox = DockerSandbox()

                    with self.assertRaises((FileNotFoundError, ValueError)):
                        await sandbox.run(
                            "/path/that/does/not/exist",
                            ["python"],
                        )

    async def test_rejects_invalid_command_arguments(self):
        with patch.dict("os.environ", self.sandbox_env(), clear=True):
            with patch(
                "app.core.sandbox.shutil.which",
                return_value="/usr/bin/docker",
            ):
                with patch(
                    "app.core.sandbox.subprocess.run",
                    side_effect=self.successful_docker_checks(),
                ):
                    sandbox = DockerSandbox()

                    with tempfile.TemporaryDirectory() as temp:
                        with self.assertRaises(ValueError):
                            await sandbox.run(temp, [])

                        with self.assertRaises(ValueError):
                            await sandbox.run(
                                temp,
                                ["python", "\x00invalid"],
                            )


if __name__ == "__main__":
    unittest.main()
