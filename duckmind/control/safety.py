"""Safety guardrails: heartbeat watchdog, ToF proximity brake, and native mode mutex."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from ..config import MotionConfig
from ..robot.base import RobotBackend

log = logging.getLogger(__name__)

# Native modes that actively command head/legs/audio and conflict with direct motion
CONFLICTING_MODES = ("theremin",)


def center_upper_tof_min_m(tof: dict[str, Any], *, full_width: bool = False) -> float | None:
    """Return nearest valid distance (meters) in upper 6 rows of 8x8 ToF grid (excluding floor rows)."""
    if not isinstance(tof, dict) or not tof.get("available"):
        return None
    zones = tof.get("zones") or []
    if len(zones) != 64:
        return None
    dists = []
    for idx, zone in enumerate(zones):
        row, col = idx // 8, idx % 8
        if row >= 6:
            continue
        if not full_width and not (2 <= col <= 5):
            continue
        if zone.get("kind") == "range" and isinstance(zone.get("distance_m"), (int, float)):
            dists.append(float(zone["distance_m"]))
    return min(dists) if dists else None


class SafetyController:
    """Owns motion locking, cancellation, heartbeat watchdog, and mode mutual exclusion."""

    def __init__(self, robot: RobotBackend, motion_cfg: MotionConfig):
        self.robot = robot
        self.motion_cfg = motion_cfg
        self.lock = asyncio.Lock()
        self._cancel = asyncio.Event()
        self.is_moving = False
        self.last_heartbeat: float = time.monotonic()
        self.heartbeat_active: bool = False
        self.last_stop_reason: str | None = None

    def record_heartbeat(self) -> None:
        self.last_heartbeat = time.monotonic()
        self.heartbeat_active = True

    def heartbeat_fresh(self) -> bool:
        if not self.heartbeat_active:
            return True
        return (time.monotonic() - self.last_heartbeat) <= self.motion_cfg.heartbeat_timeout_s

    def clear_cancel(self) -> None:
        self._cancel.clear()

    def is_cancelled(self) -> bool:
        return self._cancel.is_set()

    async def disable_conflicting_modes(self) -> list[str]:
        """Turn off active theremin/laser_track before direct motion or Stop."""
        status = self.robot.status()
        active = status.get("native_modes") or {}
        disabled = []
        for mode in CONFLICTING_MODES:
            if active.get(mode):
                try:
                    await self.robot.set_mode(mode, False)
                    disabled.append(mode)
                    log.info("Auto-disabled conflicting mode %s before motion/stop", mode)
                except Exception as exc:
                    log.warning("Could not disable %s: %s", mode, exc)
        return disabled

    async def emergency_stop(self, reason: str = "User requested Stop") -> dict[str, Any]:
        self._cancel.set()
        self.last_stop_reason = reason
        disabled = await self.disable_conflicting_modes()
        res = await self.robot.stop()
        self.is_moving = False
        return {"ok": True, "stopped": True, "reason": reason, "disabled_modes": disabled, "robot": res}

    def clamp_duration(self, seconds: float | None) -> float:
        dur = self.motion_cfg.default_motion_seconds if seconds is None else float(seconds)
        if dur <= 0:
            raise ValueError("Duration must be greater than 0 seconds.")
        if dur > self.motion_cfg.max_motion_seconds:
            raise ValueError(
                f"Requested duration {dur:g}s exceeds safety limit of {self.motion_cfg.max_motion_seconds:g}s."
            )
        return dur

    async def run_timed_motion(self, action: str, seconds: float | None = None) -> dict[str, Any]:
        dur = self.clamp_duration(seconds)
        if action == "forward":
            vx, vyaw = self.motion_cfg.forward_speed_mps, 0.0
        elif action == "back":
            vx, vyaw = -self.motion_cfg.reverse_speed_mps, 0.0
        elif action == "turn_left":
            vx, vyaw = 0.0, self.motion_cfg.turn_speed_radps
        elif action == "turn_right":
            vx, vyaw = 0.0, -self.motion_cfg.turn_speed_radps
        else:
            raise ValueError(f"Not a timed motion action: {action!r}")

        return await self.run_timed_velocity(vx, vyaw, dur, label=action)

    async def run_timed_velocity(
        self,
        vx: float,
        vyaw: float,
        seconds: float | None = None,
        *,
        label: str = "move",
    ) -> dict[str, Any]:
        dur = self.clamp_duration(seconds)
        status = self.robot.status()
        safety = status.get("safety") or {}
        if any(safety.get(k) is True for k in ("fallen", "limp", "picked_up")):
            raise RuntimeError("Robot is not upright and ready (fallen/limp/picked_up).")

        disabled = await self.disable_conflicting_modes()
        self.is_moving = True
        started = time.monotonic()
        deadline = started + dur
        stopped_early_reason: str | None = None

        try:
            while time.monotonic() < deadline:
                if self._cancel.is_set():
                    stopped_early_reason = "Cancelled by Stop"
                    break
                if not self.heartbeat_fresh():
                    stopped_early_reason = "Dashboard heartbeat lost"
                    break
                if vx > 0:
                    nearest = center_upper_tof_min_m(self.robot.get_tof())
                    if nearest is not None and nearest <= self.motion_cfg.tof_brake_m:
                        stopped_early_reason = f"ToF obstacle brake triggered at {nearest * 100:.1f} cm"
                        break
                await self.robot.send_velocity(vx, vyaw)
                await asyncio.sleep(0.1)
        finally:
            await self.robot.stop()
            self.is_moving = False

        elapsed = round(time.monotonic() - started, 2)
        return {
            "ok": stopped_early_reason is None,
            "action": label,
            "vx": round(vx, 3),
            "vyaw": round(vyaw, 3),
            "requested_seconds": dur,
            "elapsed_seconds": elapsed,
            "disabled_modes": disabled,
            "stopped_early": stopped_early_reason,
        }
