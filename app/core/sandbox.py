"""Disposable Docker sandbox. No host-shell fallback is provided."""
from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4


class SandboxUnavailable(RuntimeError):
    """Raised when isolated execution cannot be used."""


class DockerSandbox:
    """Runs project checks inside a restricted Docker container."""

    RUNTIMES = {
        "python": "ODYSSEUS_SANDBOX_IMAGE",
        "node": "ODYSSEUS_SANDBOX_NODE_IMAGE",
    }

    DEFAULT_IMAGES = {
        "python": "python:3.12-slim",
        "node": "node:22-bookworm-slim",
    }

    def __init__(self):
        self.images = {
            runtime: os.getenv(variable, self.DEFAULT_IMAGES[runtime])
            for runtime, variable in self.RUNTIMES.items()
        }
        self.memory = os.getenv("ODYSSEUS_SANDBOX_MEMORY", "1g")
        self.cpus = os.getenv("ODYSSEUS_SANDBOX_CPUS", "1.5")
        self.pids = os.getenv("ODYSSEUS_SANDBOX_PIDS", "128")
        self.timeout = int(os.getenv("ODYSSEUS_SANDBOX_TIMEOUT", "120"))
        self.enabled = os.getenv(
            "ODYSSEUS_SANDBOX_ENABLED", "false"
        ).lower() in {"1", "true", "yes"}
        # Network policy: containers have NO network unless an install step is
        # explicitly allowed. Installs always run with package scripts disabled.
        self.allow_install = os.getenv(
            "ODYSSEUS_SANDBOX_ALLOW_INSTALL", "false"
        ).lower() in {"1", "true", "yes"}

    def available(self, runtime: str = "python") -> bool:
        """Verify execution is enabled, Docker is running and image is cached."""
        if runtime not in self.images:
            return False

        docker = shutil.which("docker")
        if not self.enabled or docker is None:
            return False

        try:
            daemon = subprocess.run(
                [docker, "info", "--format", "{{.ServerVersion}}"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if daemon.returncode != 0:
                return False

            image = subprocess.run(
                [docker, "image", "inspect", self.images[runtime]],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return image.returncode == 0

        except (OSError, subprocess.TimeoutExpired):
            return False

    async def run(
        self,
        project_root: str | Path,
        argv: list[str],
        runtime: str = "python",
        network: bool = False,
        env: dict[str, str] | None = None,
    ) -> dict:
        """Run a command in an isolated container.

        The network is disabled unless ``network=True``, which is only honoured
        when ODYSSEUS_SANDBOX_ALLOW_INSTALL is enabled.
        """
        if network and not self.allow_install:
            raise PermissionError(
                "Network access inside the sandbox is disabled. Set "
                "ODYSSEUS_SANDBOX_ALLOW_INSTALL=true to allow dependency installs."
            )
        env = env or {}
        if any(
            not isinstance(k, str) or not isinstance(v, str)
            or not k.replace("_", "").isalnum() or "\x00" in v
            for k, v in env.items()
        ):
            raise ValueError("Invalid sandbox environment variables.")
        if runtime not in self.images:
            raise ValueError(f"Unsupported sandbox runtime: {runtime}")

        if (
            not isinstance(argv, list)
            or not argv
            or any(
                not isinstance(arg, str) or "\x00" in arg
                for arg in argv
            )
        ):
            raise ValueError("Invalid sandbox command arguments.")

        if not self.available(runtime):
            raise SandboxUnavailable(
                f"Isolated {runtime} execution is unavailable. "
                "Check ODYSSEUS_SANDBOX_ENABLED, Docker daemon health "
                "and whether the required image is installed locally. "
                "ODYSSEUS will not pull images or execute project code "
                "on the host."
            )

        root = Path(project_root).resolve(strict=True)

        if not root.is_dir():
            raise ValueError("Sandbox project path must be a directory.")

        if self.timeout < 1:
            raise ValueError("Sandbox timeout must be positive.")

        container_name = f"odysseus-{uuid4().hex}"

        command = [
            "docker",
            "run",
            "--rm",
            "--name",
            container_name,
            "--pull=never",
            "--network",
            "bridge" if network else "none",
            "--memory",
            self.memory,
            "--cpus",
            self.cpus,
            "--pids-limit",
            self.pids,
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=256m",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--mount",
            f"type=bind,src={root},dst=/workspace",
            "--workdir",
            "/workspace",
            *[
                item
                for key, value in sorted(env.items())
                for item in ("--env", f"{key}={value}")
            ],
            self.images[runtime],
            *argv,
        ]

        try:
            proc = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            raise SandboxUnavailable(
                f"Could not start Docker: {exc}"
            ) from exc

        try:
            out, err = await asyncio.wait_for(
                proc.communicate(),
                timeout=self.timeout,
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()

            try:
                cleanup = await asyncio.create_subprocess_exec(
                    "docker",
                    "rm",
                    "--force",
                    container_name,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )

                try:
                    await asyncio.wait_for(
                        cleanup.communicate(),
                        timeout=10,
                    )
                except asyncio.TimeoutError:
                    cleanup.kill()
                    await cleanup.communicate()

            except OSError:
                pass

            raise TimeoutError(
                f"Sandbox command exceeded {self.timeout} seconds. "
                "Container cleanup was attempted."
            )

        return {
            "returncode": proc.returncode,
            "passed": proc.returncode == 0,
            "stdout": out.decode("utf-8", "replace")[-12000:],
            "stderr": err.decode("utf-8", "replace")[-12000:],
            "isolated": True,
            "runtime": runtime,
            "image": self.images[runtime],
            "network": network,
        }
