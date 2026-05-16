"""Terminal backends inspired by Hermes environments.

The local backend is fully functional. Docker and SSH are wired as guarded
backends: they validate configuration and return clear unavailable errors until
enabled with explicit settings.
"""

from __future__ import annotations

import asyncio
import os
import shlex
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class BackendInfo:
    id: str
    name: str
    available: bool
    status: str
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "available": self.available,
            "status": self.status,
            "description": self.description,
        }


class TerminalManager:
    def __init__(self, default_cwd: Path | str | None = None):
        self.default_cwd = Path(default_cwd or Path.cwd()).expanduser().resolve()

    def list_backends(self) -> dict[str, dict[str, Any]]:
        return {
            "local": BackendInfo(
                "local",
                "Local Shell",
                True,
                "ready",
                "Run commands on the local macOS/Linux shell.",
            ).to_dict(),
            "docker": BackendInfo(
                "docker",
                "Docker Container",
                shutil.which("docker") is not None,
                "ready" if shutil.which("docker") else "docker_not_found",
                "Run commands in a configured Docker image.",
            ).to_dict(),
            "ssh": BackendInfo(
                "ssh",
                "SSH Remote",
                shutil.which("ssh") is not None,
                "ready" if shutil.which("ssh") else "ssh_not_found",
                "Run commands through a configured SSH host.",
            ).to_dict(),
            "modal": BackendInfo(
                "modal",
                "Modal Sandbox",
                False,
                "reserved",
                "Serverless backend placeholder; configuration-compatible only.",
            ).to_dict(),
            "daytona": BackendInfo(
                "daytona",
                "Daytona Workspace",
                False,
                "reserved",
                "Persistent cloud workspace placeholder; configuration-compatible only.",
            ).to_dict(),
        }

    async def run(
        self,
        backend: str,
        command: str,
        workdir: str | None = None,
        timeout: float = 300,
        env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        backend = (backend or "local").lower()
        if backend == "local":
            return await self._run_local(command, workdir=workdir, timeout=timeout, env=env)
        if backend == "docker":
            return await self._run_docker(command, workdir=workdir, timeout=timeout, env=env)
        if backend == "ssh":
            return await self._run_ssh(command, timeout=timeout, env=env)
        if backend in {"modal", "daytona"}:
            info = self.list_backends().get(backend, {})
            return {
                "ok": False,
                "backend": backend,
                "status": info.get("status", "unavailable"),
                "stdout": "",
                "stderr": f"{backend} backend requires explicit configuration before execution.",
                "returncode": 127,
            }
        return {
            "ok": False,
            "backend": backend,
            "status": "unknown_backend",
            "stdout": "",
            "stderr": f"Unknown terminal backend: {backend}",
            "returncode": 127,
            }

    async def _run_docker(
        self,
        command: str,
        workdir: str | None,
        timeout: float,
        env: dict[str, str] | None,
    ) -> dict[str, Any]:
        if shutil.which("docker") is None:
            return {
                "ok": False,
                "backend": "docker",
                "status": "docker_not_found",
                "stdout": "",
                "stderr": "Docker CLI is not installed or not on PATH.",
                "returncode": 127,
            }
        image = (env or {}).get("AEGIS_DOCKER_IMAGE") or os.getenv("AEGIS_DOCKER_IMAGE", "python:3.11-slim")
        cwd = self._resolve_workdir(workdir)
        docker_command = (
            "docker run --rm "
            f"-v {shlex.quote(str(cwd))}:/workspace "
            "-w /workspace "
            f"{shlex.quote(image)} sh -lc {shlex.quote(command)}"
        )
        result = await self._run_local(docker_command, workdir=str(cwd), timeout=timeout, env=env)
        return {**result, "backend": "docker", "docker_image": image}

    async def _run_ssh(
        self,
        command: str,
        timeout: float,
        env: dict[str, str] | None,
    ) -> dict[str, Any]:
        if shutil.which("ssh") is None:
            return {
                "ok": False,
                "backend": "ssh",
                "status": "ssh_not_found",
                "stdout": "",
                "stderr": "SSH CLI is not installed or not on PATH.",
                "returncode": 127,
            }
        host = (env or {}).get("AEGIS_SSH_HOST") or os.getenv("AEGIS_SSH_HOST", "")
        if not host:
            return {
                "ok": False,
                "backend": "ssh",
                "status": "missing_ssh_host",
                "stdout": "",
                "stderr": "Set AEGIS_SSH_HOST to enable the SSH backend.",
                "returncode": 127,
            }
        ssh_command = f"ssh {shlex.quote(host)} {shlex.quote(command)}"
        result = await self._run_local(ssh_command, workdir=str(self.default_cwd), timeout=timeout, env=env)
        return {**result, "backend": "ssh", "ssh_host": host}

    async def _run_local(
        self,
        command: str,
        workdir: str | None,
        timeout: float,
        env: dict[str, str] | None,
    ) -> dict[str, Any]:
        cwd = self._resolve_workdir(workdir)
        merged_env = os.environ.copy()
        if env:
            merged_env.update({str(k): str(v) for k, v in env.items()})
        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                cwd=str(cwd),
                env=merged_env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            stdout = stdout_b.decode(errors="replace")
            stderr = stderr_b.decode(errors="replace")
            return {
                "ok": proc.returncode == 0,
                "backend": "local",
                "status": "completed",
                "command": command,
                "workdir": str(cwd),
                "stdout": stdout,
                "stderr": stderr,
                "returncode": proc.returncode,
            }
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            return {
                "ok": False,
                "backend": "local",
                "status": "timeout",
                "command": command,
                "workdir": str(cwd),
                "stdout": "",
                "stderr": f"Command timed out after {timeout} seconds",
                "returncode": 124,
            }

    def _resolve_workdir(self, workdir: str | None) -> Path:
        candidate = Path(workdir).expanduser() if workdir else self.default_cwd
        if not candidate.is_absolute():
            candidate = self.default_cwd / candidate
        candidate = candidate.resolve()
        if not candidate.exists():
            raise FileNotFoundError(f"Working directory does not exist: {candidate}")
        if not candidate.is_dir():
            raise NotADirectoryError(f"Working directory is not a directory: {candidate}")
        return candidate
