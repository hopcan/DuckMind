"""Manages local LLM (llama-server) and VLM (Ollama / OpenAI-compatible) endpoints."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import shutil
import subprocess
import time
from typing import Any

import httpx

from ..config import DuckMindConfig, ROOT_DIR

log = logging.getLogger(__name__)


class ModelManager:
    """Checks, reuses, or optionally starts local model servers."""

    def __init__(self, config: DuckMindConfig):
        self.config = config
        self._processes: dict[str, subprocess.Popen[Any]] = {}
        self.llm_ready: bool = False
        self.vlm_ready: bool = False
        self.llm_error: str | None = None
        self.vlm_error: str | None = None

    def _headers(self, api_key: str | None) -> dict[str, str]:
        return {"Authorization": f"Bearer {api_key}"} if api_key else {}

    async def probe_endpoint(self, base_url: str, expected_model: str, api_key: str | None = None) -> tuple[bool, str | None]:
        url = base_url.rstrip("/") + "/models"
        try:
            async with httpx.AsyncClient(timeout=3.0, trust_env=False) as client:
                resp = await client.get(url, headers=self._headers(api_key))
                resp.raise_for_status()
                payload = resp.json()
            ids = {item.get("id") for item in payload.get("data", []) if isinstance(item, dict)}
            if expected_model in ids:
                return True, None
            return False, f"Model {expected_model!r} not served at {url} (found: {sorted(x for x in ids if x)})"
        except Exception as exc:
            return False, f"Endpoint {url} unreachable: {exc}"

    async def start(self) -> None:
        # 1. Check or start LLM
        ok, err = await self.probe_endpoint(self.config.llm.base_url, self.config.llm.model, self.config.llm.api_key)
        if ok:
            self.llm_ready, self.llm_error = True, None
            log.info("Reusing running LLM %s at %s", self.config.llm.model, self.config.llm.base_url)
        elif self.config.llm.auto_start and self.config.llm.command:
            await self._start_llm_process()
        else:
            self.llm_ready, self.llm_error = False, err
            log.warning("LLM not ready: %s", err)

        # 2. Check VLM
        if not self.config.vlm.enabled:
            self.vlm_ready, self.vlm_error = False, "Vision disabled in config"
            return
        ok, err = await self.probe_endpoint(self.config.vlm.base_url, self.config.vlm.model, self.config.vlm.api_key)
        self.vlm_ready, self.vlm_error = ok, err
        if ok:
            log.info("VLM %s ready at %s", self.config.vlm.model, self.config.vlm.base_url)
        else:
            log.warning("VLM not ready: %s", err)

    async def _start_llm_process(self) -> None:
        cmd = self.config.llm.resolved_command()
        executable = cmd[0]
        if not (Path(executable).is_file() or shutil.which(executable)):
            self.llm_ready = False
            self.llm_error = f"LLM executable {executable!r} not found in PATH"
            log.warning(self.llm_error)
            return

        log_dir = ROOT_DIR / "data" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "llm.log"
        log.info("Starting LLM process: %s (log: %s)", " ".join(cmd[:4]), log_path)
        log_file = log_path.open("a", encoding="utf-8")
        proc = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT)
        self._processes["llm"] = proc

        deadline = time.monotonic() + self.config.llm.startup_timeout_s
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                self.llm_ready = False
                self.llm_error = f"LLM process exited with code {proc.returncode}; inspect {log_path}"
                log.error(self.llm_error)
                return
            ok, _ = await self.probe_endpoint(self.config.llm.base_url, self.config.llm.model, self.config.llm.api_key)
            if ok:
                self.llm_ready, self.llm_error = True, None
                log.info("LLM %s is ready.", self.config.llm.model)
                return
            await asyncio.sleep(1.0)

        self.llm_ready = False
        self.llm_error = f"LLM startup timed out after {self.config.llm.startup_timeout_s}s"
        log.error(self.llm_error)

    async def refresh_status(self) -> dict[str, Any]:
        ok_llm, err_llm = await self.probe_endpoint(
            self.config.llm.base_url, self.config.llm.model, self.config.llm.api_key
        )
        self.llm_ready, self.llm_error = ok_llm, err_llm

        if self.config.vlm.enabled:
            ok_vlm, err_vlm = await self.probe_endpoint(
                self.config.vlm.base_url, self.config.vlm.model, self.config.vlm.api_key
            )
            self.vlm_ready, self.vlm_error = ok_vlm, err_vlm
        else:
            self.vlm_ready, self.vlm_error = False, "Vision disabled"

        return self.status()

    def status(self) -> dict[str, Any]:
        return {
            "llm": {
                "model": self.config.llm.model,
                "base_url": self.config.llm.base_url,
                "ready": self.llm_ready,
                "error": self.llm_error,
                "managed": "llm" in self._processes,
            },
            "vlm": {
                "enabled": self.config.vlm.enabled,
                "model": self.config.vlm.model,
                "base_url": self.config.vlm.base_url,
                "ready": self.vlm_ready,
                "error": self.vlm_error,
            },
        }

    def stop(self) -> None:
        for name, proc in list(self._processes.items()):
            if proc.poll() is None:
                log.info("Stopping managed model process %s (pid=%s)", name, proc.pid)
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
            self._processes.pop(name, None)
