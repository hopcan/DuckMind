"""Atomic actions, composite expressions, native 0.25.0 modes, and vision workflows."""

from __future__ import annotations

import asyncio
from typing import Any

from ..models.vision import VisionClient
from ..robot.base import LOOK_DIRECTIONS, NATIVE_MODES, RobotBackend
from .safety import SafetyController, center_upper_tof_min_m

TIMED_ACTIONS = {"forward", "back", "turn_left", "turn_right"}
LOOK_ACTIONS = {f"look_{d}": d for d in LOOK_DIRECTIONS}
COMPOSITE_ACTIONS = {"shake_head", "nod", "greet"}
ALL_SEQUENCE_ACTIONS = (
    TIMED_ACTIONS
    | set(LOOK_ACTIONS)
    | COMPOSITE_ACTIONS
    | {"wake", "relax", "stand", "sit", "chirp", "quack", "stop"}
)


class ActionExecutor:
    """Executes validated single or multi-step actions through SafetyController."""

    def __init__(self, robot: RobotBackend, safety: SafetyController, vision: VisionClient | None = None):
        self.robot = robot
        self.safety = safety
        self.vision = vision

    async def get_status(self) -> dict[str, Any]:
        st = self.robot.status()
        nearest = center_upper_tof_min_m(st.get("tof") or {})
        return {
            "ok": True,
            "connected": st.get("connected"),
            "name": st.get("name"),
            "mode": st.get("mode"),
            "posture": st.get("posture"),
            "gaze": st.get("gaze"),
            "battery_percent": st.get("battery_percent"),
            "cpu_temp_c": st.get("cpu_temp_c"),
            "nearest_obstacle_cm": round(nearest * 100, 1) if nearest is not None else None,
            "native_modes": st.get("native_modes"),
            "padd_enabled": st.get("padd_enabled"),
        }

    async def execute_sequence(self, steps: list[dict[str, Any]]) -> dict[str, Any]:
        if not steps or len(steps) > 4:
            raise ValueError("A sequence must contain 1 to 4 steps.")
        if any(step.get("action") == "stop" for step in steps):
            return await self.safety.emergency_stop("Agent requested stop")

        async with self.safety.lock:
            self.safety.clear_cancel()
            results = []
            for step in steps:
                if self.safety.is_cancelled():
                    results.append({"ok": False, "action": step.get("action"), "error": "Cancelled by Stop"})
                    break
                res = await self._run_one(step["action"], step.get("duration_seconds"))
                results.append(res)
                if not res.get("ok", True):
                    break
            all_ok = all(r.get("ok", True) for r in results)
            return {"ok": all_ok, "steps": results}

    async def _run_one(self, action: str, duration_seconds: float | None = None) -> dict[str, Any]:
        if action not in ALL_SEQUENCE_ACTIONS:
            raise ValueError(f"Unsupported action: {action!r}")

        if action in TIMED_ACTIONS:
            return await self.safety.run_timed_motion(action, duration_seconds)

        if action in LOOK_ACTIONS:
            await self.safety.disable_conflicting_modes()
            res = await self.robot.look(LOOK_ACTIONS[action])
            return {"ok": True, "action": action, **res}

        if action == "wake":
            await self.safety.disable_conflicting_modes()
            res = await self.robot.wake()
            return {"ok": True, "action": "wake", **res}

        if action == "relax":
            await self.safety.disable_conflicting_modes()
            res = await self.robot.relax()
            return {"ok": True, "action": "relax", **res}

        if action == "stand":
            await self.safety.disable_conflicting_modes()
            res = await self.robot.stand()
            return {"ok": True, "action": "stand", **res}

        if action == "sit":
            await self.safety.disable_conflicting_modes()
            res = await self.robot.sit()
            return {"ok": True, "action": "sit", **res}

        if action == "chirp":
            res = await self.robot.chirp()
            return {"ok": True, "action": "chirp", **res}

        if action == "quack":
            res = await self.robot.quack()
            return {"ok": True, "action": "quack", **res}

        if action == "shake_head":
            await self.safety.disable_conflicting_modes()
            for direction in ("left", "right", "left", "center"):
                if self.safety.is_cancelled():
                    return {"ok": False, "action": "shake_head", "error": "Cancelled"}
                await self.robot.look(direction)
            return {"ok": True, "action": "shake_head", "pattern": ["left", "right", "left", "center"]}

        if action == "nod":
            await self.safety.disable_conflicting_modes()
            for direction in ("up", "down", "center"):
                if self.safety.is_cancelled():
                    return {"ok": False, "action": "nod", "error": "Cancelled"}
                await self.robot.look(direction)
            return {"ok": True, "action": "nod", "pattern": ["up", "down", "center"]}

        if action == "greet":
            await self.safety.disable_conflicting_modes()
            try:
                await self.robot.quack()
            except Exception:
                await self.robot.chirp()
            for direction in ("up", "down", "center"):
                if self.safety.is_cancelled():
                    return {"ok": False, "action": "greet", "error": "Cancelled"}
                await self.robot.look(direction)
            return {"ok": True, "action": "greet"}

        raise ValueError(f"Unhandled action: {action!r}")

    async def set_mode(self, mode: str, enabled: bool) -> dict[str, Any]:
        if mode not in NATIVE_MODES:
            raise ValueError(f"Unsupported mode {mode!r}; expected one of {NATIVE_MODES}")
        async with self.safety.lock:
            # Ensure theremin and laser_track are mutually exclusive
            if enabled and mode == "theremin" and self.robot.status().get("native_modes", {}).get("laser_track"):
                await self.robot.set_mode("laser_track", False)
            elif enabled and mode == "laser_track" and self.robot.status().get("native_modes", {}).get("theremin"):
                await self.robot.set_mode("theremin", False)
            return await self.robot.set_mode(mode, enabled)

    async def inspect_scene(self, question: str) -> dict[str, Any]:
        if not self.vision:
            raise RuntimeError("Vision client is not configured.")
        jpeg = await self.robot.get_camera_jpeg()
        return await self.vision.inspect(jpeg, question)

    async def look_around(self) -> dict[str, Any]:
        if not self.vision:
            raise RuntimeError("Vision client is not configured.")
        views = []
        async with self.safety.lock:
            self.safety.clear_cancel()
            await self.safety.disable_conflicting_modes()
            for direction in ("left", "center", "right"):
                if self.safety.is_cancelled():
                    break
                await self.robot.look(direction)
                await asyncio.sleep(0.15)
                jpeg = await self.robot.get_camera_jpeg()
                reply = await self.vision.inspect(
                    jpeg,
                    f"Briefly list the main objects visible while looking {direction}.",
                )
                views.append({"direction": direction, "description": reply["answer"]})
            await self.robot.look("center")
        return {"ok": True, "views": views}

    async def search_scene(self, target: str) -> dict[str, Any]:
        if not self.vision:
            raise RuntimeError("Vision client is not configured.")
        observations = []
        found_at = None
        async with self.safety.lock:
            self.safety.clear_cancel()
            await self.safety.disable_conflicting_modes()
            for direction in ("center", "left", "right", "down"):
                if self.safety.is_cancelled():
                    break
                await self.robot.look(direction)
                await asyncio.sleep(0.15)
                jpeg = await self.robot.get_camera_jpeg()
                reply = await self.vision.inspect(
                    jpeg,
                    f"Do you clearly see '{target}' in this frame? Start with YES or NO, then explain briefly.",
                )
                answer = reply["answer"]
                observations.append({"direction": direction, "answer": answer})
                if answer.upper().startswith("YES"):
                    found_at = direction
                    break
            if found_at is None:
                await self.robot.look("center")
        return {"ok": True, "target": target, "found": found_at is not None, "direction": found_at, "observations": observations}
