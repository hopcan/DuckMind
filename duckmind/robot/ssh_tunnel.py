"""Automatic SSH tunnel manager and strictly allowlisted robotctl runner."""

from __future__ import annotations

import asyncio
import logging
import socket
import subprocess
from typing import Any

log = logging.getLogger(__name__)

# Strict static allowlist of native 0.25.0 commands. LLM input is never interpolated into shell strings.
ALLOWLISTED_MODES: dict[tuple[str, bool], list[str]] = {
    ("flashlight", True): ["robotctl", "flashlight", "on"],
    ("flashlight", False): ["robotctl", "flashlight", "off"],
}


def find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


class SshTunnelManager:
    """Maintains an SSH port-forwarding tunnel to Microduck 0.25.0 loopback ports and runs robotctl."""

    def __init__(
        self,
        duck_ip: str,
        ssh_user: str = "microduck",
        remote_web_port: int = 8080,
        remote_signal_port: int = 8443,
    ):
        self.duck_ip = duck_ip
        self.ssh_user = ssh_user
        self.remote_web_port = remote_web_port
        self.remote_signal_port = remote_signal_port
        self.local_web_port: int = 0
        self.local_signal_port: int = 0
        self._proc: subprocess.Popen[Any] | None = None
        self._theremin_proc: subprocess.Popen[Any] | None = None

    @property
    def destination(self) -> str:
        return f"{self.ssh_user}@{self.duck_ip}"

    async def start_tunnel(self) -> tuple[int, int]:
        if self._proc and self._proc.poll() is None:
            return self.local_web_port, self.local_signal_port

        self.local_web_port = find_free_port("127.0.0.1")
        self.local_signal_port = find_free_port("127.0.0.1")

        cmd = [
            "ssh",
            "-N",
            "-o", "BatchMode=yes",
            "-o", "ExitOnForwardFailure=yes",
            "-o", "ServerAliveInterval=15",
            "-o", "ServerAliveCountMax=3",
            "-o", "StrictHostKeyChecking=accept-new",
            "-L", f"127.0.0.1:{self.local_web_port}:127.0.0.1:{self.remote_web_port}",
            "-L", f"127.0.0.1:{self.local_signal_port}:127.0.0.1:{self.remote_signal_port}",
            self.destination,
        ]
        log.info(
            "Starting SSH tunnel to %s (local web=%d, signal=%d)",
            self.destination,
            self.local_web_port,
            self.local_signal_port,
        )
        self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)

        # Wait up to 8 seconds for local forwarded ports to start accepting TCP connections
        for _ in range(40):
            if self._proc.poll() is not None:
                stderr = (self._proc.stderr.read() if self._proc.stderr else "").strip()
                raise RuntimeError(
                    f"SSH tunnel to {self.destination} failed (code {self._proc.returncode}): {stderr or 'check passwordless SSH'}"
                )
            if self._port_open(self.local_web_port) and self._port_open(self.local_signal_port):
                log.info("SSH tunnel ready (127.0.0.1:%d / :%d)", self.local_web_port, self.local_signal_port)
                return self.local_web_port, self.local_signal_port
            await asyncio.sleep(0.2)

        raise RuntimeError(f"Timed out waiting for SSH tunnel to {self.destination}")

    @staticmethod
    def _port_open(port: int) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return True
        except OSError:
            return False

    def stop_tunnel(self) -> None:
        self._stop_theremin_local()
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None

    def _stop_theremin_local(self) -> None:
        if self._theremin_proc and self._theremin_proc.poll() is None:
            self._theremin_proc.terminate()
            try:
                self._theremin_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._theremin_proc.kill()
        self._theremin_proc = None

    async def run_remote(self, argv: list[str], timeout_s: float = 8.0) -> dict[str, Any]:
        """Run a fixed command list over passwordless SSH without shell expansion."""
        cmd = [
            "ssh",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=4",
            "-o", "StrictHostKeyChecking=accept-new",
            self.destination,
            "--",
            *argv,
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
        except asyncio.TimeoutError:
            proc.kill()
            raise RuntimeError(f"SSH command timed out: {' '.join(argv)}")

        out_text = stdout.decode("utf-8", errors="replace").strip()
        err_text = stderr.decode("utf-8", errors="replace").strip()
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": out_text,
            "stderr": err_text,
        }

    async def set_mode(self, mode: str, enabled: bool) -> dict[str, Any]:
        if mode == "theremin":
            return await self._set_theremin(enabled)
        argv = ALLOWLISTED_MODES.get((mode, enabled))
        if not argv:
            raise ValueError(f"Unsupported native mode: {mode!r}")
        res = await self.run_remote(argv)
        if not res["ok"]:
            raise RuntimeError(res["stderr"] or res["stdout"] or f"Failed to run {' '.join(argv)}")
        return {"ok": True, "mode": mode, "enabled": enabled, "output": res["stdout"]}

    async def _set_theremin(self, enabled: bool) -> dict[str, Any]:
        if not enabled:
            self._stop_theremin_local()
            res = await self.run_remote(["robotctl", "theremin", "--off"], timeout_s=5.0)
            if not res["ok"]:
                raise RuntimeError(res["stderr"] or res["stdout"] or "robotctl theremin --off failed")
            return {"ok": True, "mode": "theremin", "enabled": False}

        if self._theremin_proc and self._theremin_proc.poll() is None:
            return {"ok": True, "mode": "theremin", "enabled": True}

        cmd = [
            "ssh",
            "-tt",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=4",
            "-o", "StrictHostKeyChecking=accept-new",
            self.destination,
            "robotctl theremin",
        ]
        self._theremin_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        await asyncio.sleep(0.6)
        if self._theremin_proc.poll() is not None:
            err = (self._theremin_proc.stderr.read() if self._theremin_proc.stderr else "").strip()
            self._theremin_proc = None
            raise RuntimeError(err or "robotctl theremin exited immediately (check [theremin] enabled = true in robotd.toml)")
        return {"ok": True, "mode": "theremin", "enabled": True}

    async def quack(self) -> dict[str, Any]:
        res = await self.run_remote(["robotctl", "quack"])
        if not res["ok"]:
            raise RuntimeError(res["stderr"] or res["stdout"] or "robotctl quack failed")
        return {"ok": True, "output": res["stdout"]}

    async def relax(self) -> dict[str, Any]:
        res = await self.run_remote(["robotctl", "robot", "relax", "--yes"])
        if not res["ok"]:
            raise RuntimeError(res["stderr"] or res["stdout"] or "robotctl robot relax --yes failed")
        return {"ok": True, "output": res["stdout"]}

    async def set_padd(self, enabled: bool) -> dict[str, Any]:
        verb = "start" if enabled else "stop"
        res = await self.run_remote(["sudo", "-n", "systemctl", verb, "padd.service"])
        if not res["ok"]:
            hint = f"sudo systemctl {verb} padd.service"
            raise RuntimeError(
                f"Passwordless sudo not configured on duck for padd.service. Run manually on duck: `{hint}` ({res['stderr']})"
            )
        return {"ok": True, "padd_enabled": enabled}
