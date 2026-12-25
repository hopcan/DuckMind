"""Proactive ToF hand-proximity reflex engine (< 100 ms, bypasses LLM)."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from ..config import ReflexConfig
from ..robot.base import RobotBackend
from .safety import SafetyController, center_upper_tof_min_m

log = logging.getLogger(__name__)


class ReflexEngine:
    """Polls 8x8 ToF and fires instant chirp/quack when a hand approaches the duck's face."""

    def __init__(self, robot: RobotBackend, safety: SafetyController, config: ReflexConfig):
        self.robot = robot
        self.safety = safety
        self.config = config
        self.enabled: bool = config.enabled
        self._armed: bool = True
        self._last_trigger: float = 0.0
        self.trigger_count: int = 0
        self.last_distance_cm: float | None = None
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop(), name="duckmind-tof-reflex")

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None

    def set_enabled(self, enabled: bool) -> dict[str, Any]:
        self.enabled = bool(enabled)
        if self.enabled:
            self._armed = True
        return self.status()

    async def poll_once(self) -> bool:
        """Evaluate one ToF sample; returns True if reflex fired."""
        if not self.enabled or self.safety.is_moving or self.safety.lock.locked():
            return False
        tof = self.robot.get_tof()
        dist = center_upper_tof_min_m(tof, full_width=True)
        self.last_distance_cm = round(dist * 100, 1) if dist is not None else None
        if dist is None:
            return False

        now = time.monotonic()
        if dist > self.config.release_m:
            self._armed = True
            return False

        if self._armed and dist <= self.config.trigger_m and (now - self._last_trigger) >= self.config.cooldown_s:
            self._armed = False
            self._last_trigger = now
            self.trigger_count += 1
            log.info("ToF hand reflex triggered at %.1f cm -> %s", dist * 100, self.config.action)
            if self.config.action == "quack":
                try:
                    await self.robot.quack()
                except Exception:
                    await self.robot.chirp()
            else:
                await self.robot.chirp()
            return True
        return False

    async def _loop(self) -> None:
        while True:
            try:
                await self.poll_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.debug("ToF reflex tick error: %s", exc)
            await asyncio.sleep(self.config.poll_interval_s)

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "action": self.config.action,
            "trigger_cm": round(self.config.trigger_m * 100, 1),
            "release_cm": round(self.config.release_m * 100, 1),
            "cooldown_s": self.config.cooldown_s,
            "armed": self._armed,
            "trigger_count": self.trigger_count,
            "last_distance_cm": self.last_distance_cm,
        }
