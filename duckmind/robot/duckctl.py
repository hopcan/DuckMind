"""Manages the external `duckctl --name <name> open` native console subprocess."""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import subprocess
from typing import Any

log = logging.getLogger(__name__)
URL_RE = re.compile(r"(http://127\.0\.0\.1:\d+/?)")


class DuckctlManager:
    """Starts and stops `duckctl --name <duck> open` cleanly."""

    def __init__(self, default_name: str = "duck-86c4", *, mock: bool = False):
        self.default_name = default_name
        self.mock = mock
        self._proc: subprocess.Popen[Any] | None = None
        self.running_name: str | None = None
        self.url: str | None = None
        self.last_error: str | None = None

    @property
    def installed(self) -> bool:
        return True if self.mock else bool(shutil.which("duckctl"))

    @property
    def is_running(self) -> bool:
        if self.mock:
            return self.url is not None
        if self.running_name and self._proc is None:
            return True
        return self._proc is not None and self._proc.poll() is None

    async def open(self, name: str | None = None) -> dict[str, Any]:
        target = (name or self.default_name).strip()
        if not target or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", target):
            raise ValueError("Invalid duck name for duckctl.")

        if self.is_running:
            return {"ok": True, **self.status()}

        if self.mock:
            self.running_name = target
            self.url = "http://127.0.0.1:56564/"
            self.last_error = None
            return {"ok": True, **self.status()}

        exe = shutil.which("duckctl")
        if not exe:
            # Allow seamless handoff to a PC-side `duckctl --name <target> open` while DuckMind pauses WebRTC
            self.running_name = target
            self.url = None
            self.last_error = None
            return {
                "ok": True,
                "external": True,
                "command": f"duckctl --name {target} open",
                **self.status(),
                "running": True,
            }

        cmd = [exe, "--name", target, "open"]
        log.info("Starting native console: %s", " ".join(cmd))
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        self.running_name = target
        self.url = None
        self.last_error = None

        # Wait up to 12s for duckctl to print the local console URL
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 12.0
        output_lines: list[str] = []

        while loop.time() < deadline:
            if self._proc.poll() is not None:
                rem = (self._proc.stdout.read() if self._proc.stdout else "") or ""
                output_lines.append(rem.strip())
                self.close()
                msg = " | ".join(line for line in output_lines if line) or "duckctl exited unexpectedly"
                self.last_error = msg
                raise RuntimeError(f"duckctl failed: {msg}")
            if self._proc.stdout is None:
                break
            try:
                line = await asyncio.wait_for(loop.run_in_executor(None, self._proc.stdout.readline), timeout=0.5)
            except asyncio.TimeoutError:
                continue
            if not line:
                await asyncio.sleep(0.1)
                continue
            line = line.strip()
            output_lines.append(line)
            match = URL_RE.search(line)
            if match:
                self.url = match.group(1)
                log.info("duckctl console ready at %s", self.url)
                return {"ok": True, **self.status()}

        self.close()
        self.last_error = "Timed out waiting for duckctl console URL."
        raise RuntimeError(self.last_error)

    def close(self) -> dict[str, Any]:
        if self._proc and self._proc.poll() is None:
            log.info("Stopping duckctl subprocess (pid=%s)", self._proc.pid)
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None
        self.url = None
        self.running_name = None
        return {"ok": True, **self.status()}

    def status(self) -> dict[str, Any]:
        return {
            "running": self.is_running,
            "installed": self.installed,
            "name": self.running_name or self.default_name,
            "url": self.url if self.is_running else None,
            "error": self.last_error,
        }
