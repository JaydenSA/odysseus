"""Disposable Docker sandbox. No host-shell fallback is provided."""
from __future__ import annotations
import asyncio
import os
import shutil
from pathlib import Path

class SandboxUnavailable(RuntimeError):
    pass

class DockerSandbox:
    def __init__(self):
        self.image = os.getenv("ODYSSEUS_SANDBOX_IMAGE", "python:3.12-slim")
        self.memory = os.getenv("ODYSSEUS_SANDBOX_MEMORY", "1g")
        self.cpus = os.getenv("ODYSSEUS_SANDBOX_CPUS", "1.5")
        self.pids = os.getenv("ODYSSEUS_SANDBOX_PIDS", "128")
        self.timeout = int(os.getenv("ODYSSEUS_SANDBOX_TIMEOUT", "120"))
        self.network = os.getenv("ODYSSEUS_SANDBOX_NETWORK", "none")
        self.enabled = os.getenv("ODYSSEUS_SANDBOX_ENABLED", "false").lower() in {"1","true","yes"}

    def available(self) -> bool:
        return self.enabled and shutil.which("docker") is not None

    async def run(self, project_root: str | Path, argv: list[str]) -> dict:
        if not self.available():
            raise SandboxUnavailable(
                "Isolated execution is unavailable. Enable ODYSSEUS_SANDBOX_ENABLED and install Docker. "
                "ODYSSEUS will not fall back to executing project code on the host."
            )
        root = Path(project_root).resolve(strict=True)
        if not root.is_dir() or not argv or any(not isinstance(x, str) or "\x00" in x for x in argv):
            raise ValueError("Invalid sandbox project path or command.")
        command = [
            "docker", "run", "--rm",
            "--network", self.network,
            "--memory", self.memory, "--cpus", self.cpus, "--pids-limit", self.pids,
            "--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=256m",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--user", "65534:65534",
            "--mount", f"type=bind,src={root},dst=/workspace,rw",
            "--workdir", "/workspace",
            self.image, *argv,
        ]
        proc = await asyncio.create_subprocess_exec(
            *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=self.timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            raise TimeoutError(f"Sandbox command exceeded {self.timeout} seconds.")
        return {
            "returncode": proc.returncode,
            "passed": proc.returncode == 0,
            "stdout": out.decode("utf-8", "replace")[-12000:],
            "stderr": err.decode("utf-8", "replace")[-12000:],
            "isolated": True,
        }
