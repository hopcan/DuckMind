"""Atomic actions, composite expressions, native 0.25.0 modes, and vision workflows."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from ..models.vision import VisionClient
from ..robot.base import LOOK_DIRECTIONS, NATIVE_MODES, RobotBackend
from .safety import SafetyController, center_upper_tof_min_m

log = logging.getLogger(__name__)

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def _parse_approach_vlm(answer: str) -> dict[str, Any]:
    """Parse structured JSON from VLM, with graceful text fallback."""
    m = _JSON_BLOCK_RE.search(answer or "")
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict):
                return {
                    "visible": bool(obj.get("visible", False)),
                    "horizontal": str(obj.get("horizontal", "none")).lower().strip(),
                    "distance": str(obj.get("distance", "none")).lower().strip(),
                    "at_bottom": bool(obj.get("at_bottom", False)),
                    "note": str(obj.get("note", "")).strip(),
                }
        except Exception:
            pass
    low = (answer or "").lower()
    visible = not any(k in low for k in ("not visible", "no ", "cannot see", "don't see", "not_found"))
    if "slight_left" in low or "slightly left" in low:
        horiz = "slight_left"
    elif "slight_right" in low or "slightly right" in low:
        horiz = "slight_right"
    elif "left" in low:
        horiz = "left"
    elif "right" in low:
        horiz = "right"
    elif "center" in low or "middle" in low or "ahead" in low:
        horiz = "center"
    else:
        horiz = "none"
    at_bottom = any(k in low for k in ("bottom edge", "bottom border", "cut off at the bottom", "touching the bottom", "at the bottom edge"))
    if "arrived" in low or "very close" in low or at_bottom:
        dist = "arrived"
    elif "near" in low or "close" in low:
        dist = "near"
    elif visible:
        dist = "far"
    else:
        dist = "none"
    return {"visible": visible and horiz != "none", "horizontal": horiz, "distance": dist, "at_bottom": at_bottom, "note": answer[:120]}

TIMED_ACTIONS = {"forward", "back", "turn_left", "turn_right"}
LOOK_ACTIONS = {f"look_{d}": d for d in LOOK_DIRECTIONS}
COMPOSITE_ACTIONS = {"shake_head", "nod", "greet"}
ALL_SEQUENCE_ACTIONS = (
    TIMED_ACTIONS
    | set(LOOK_ACTIONS)
    | COMPOSITE_ACTIONS
    | {"wake", "hold", "relax", "stand", "sit", "chirp", "quack", "stop"}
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

        if action == "hold":
            await self.safety.disable_conflicting_modes()
            res = await self.robot.hold()
            return {"ok": True, "action": "hold", **res}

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

    async def approach_target(self, target: str, max_steps: int = 10) -> dict[str, Any]:
        """Closed-loop visual servoing: look -> align left/right -> walk a short step -> repeat."""
        if not self.vision:
            raise RuntimeError("Vision client is not configured.")
        steps_cap = max(1, min(int(max_steps), 15))
        st = self.robot.status()
        control_mode = st.get("control_mode")
        if control_mode and control_mode != "walk":
            return {
                "ok": False,
                "target": target,
                "arrived": False,
                "error": f"Robot must be in walk mode to approach a target (current mode: {control_mode}).",
            }

        trace: list[dict[str, Any]] = []
        arrived = False
        stop_reason = "Reached max steps"
        lost_count = 0
        last_side = "left"
        last_turn_dir: str | None = None
        last_step_was_close_forward = False

        prompt = (
            f"Locate '{target}' in this robot camera image.\n"
            'Reply with ONLY ONE JSON object (no markdown): '
            '{"visible": true/false, "horizontal": "left"|"slight_left"|"center"|"slight_right"|"right"|"none", '
            '"distance": "arrived"|"near"|"far"|"none", "at_bottom": true/false, "note": "short reason"}.\n'
            f"Set \"at_bottom\": true ONLY if the bottom of '{target}' is literally touching or cut off by the very bottom edge (last row of pixels) of the image. If there is visible floor below it, set false.\n"
            f"Set \"distance\": \"far\" if >60 cm away, \"near\" if 30-60 cm away, \"arrived\" ONLY if within ~30 cm right in front of the robot."
        )

        async with self.safety.lock:
            self.safety.clear_cancel()
            await self.safety.disable_conflicting_modes()
            try:
                await self.robot.look("center")
            except Exception:
                pass

            for step in range(1, steps_cap + 1):
                if self.safety.is_cancelled():
                    stop_reason = "Cancelled by Stop"
                    break
                if not self.safety.heartbeat_fresh():
                    stop_reason = "Dashboard heartbeat lost"
                    break

                jpeg = await self.robot.get_camera_jpeg()
                vlm_res = await self.vision.inspect(jpeg, prompt)
                obs = _parse_approach_vlm(vlm_res.get("answer", ""))
                nearest_m = center_upper_tof_min_m(self.robot.get_tof())
                tof_cm = round(nearest_m * 100, 1) if nearest_m is not None else None

                visible = obs["visible"]
                horiz = obs["horizontal"]
                dist = obs["distance"]
                at_bottom = bool(obs.get("at_bottom", False))

                step_log: dict[str, Any] = {
                    "step": step,
                    "visible": visible,
                    "horizontal": horiz,
                    "distance": dist,
                    "at_bottom": at_bottom,
                    "tof_cm": tof_cm,
                    "note": obs["note"],
                    "moves": [],
                }

                if visible and (
                    dist == "arrived"
                    or (at_bottom and dist != "far")
                    or (tof_cm is not None and tof_cm <= 25.0)
                ):
                    arrived = True
                    stop_reason = "Reached target (bottom border)" if at_bottom else "Reached target"
                    log.info(
                        "approach_target('%s') step %d/%d: ARRIVED (dist=%s, at_bottom=%s, tof=%s cm)",
                        target,
                        step,
                        steps_cap,
                        dist,
                        at_bottom,
                        tof_cm,
                    )
                    trace.append(step_log)
                    break

                if not visible:
                    if last_step_was_close_forward:
                        arrived = True
                        stop_reason = "Reached target (disappeared under camera after close approach)"
                        log.info(
                            "approach_target('%s') step %d/%d: ARRIVED (disappeared under beak after forward step)",
                            target,
                            step,
                            steps_cap,
                        )
                        trace.append(step_log)
                        break
                    last_step_was_close_forward = False
                    lost_count += 1
                    if lost_count >= 3:
                        stop_reason = f"Lost sight of '{target}'"
                        log.info("approach_target('%s') step %d/%d: target lost", target, step, steps_cap)
                        trace.append(step_log)
                        break
                    # If the previous turn overshot and hid the target, reverse direction to find it again.
                    if last_turn_dir is not None:
                        search_side = "right" if last_turn_dir == "left" else "left"
                    else:
                        search_side = last_side
                    search_act = "turn_left" if search_side == "left" else "turn_right"
                    last_turn_dir = search_side
                    step_log["moves"].append(f"{search_act}(1.2s)")
                    log.info("approach_target('%s') step %d/%d: not visible -> %s(1.2s)", target, step, steps_cap, search_act)
                    await self.safety.run_timed_motion(search_act, 1.2)
                    await asyncio.sleep(0.25)
                    trace.append(step_log)
                    continue

                lost_count = 0
                if horiz in ("left", "slight_left"):
                    last_side = "left"
                elif horiz in ("right", "slight_right"):
                    last_side = "right"

                fwd = self.safety.motion_cfg.forward_speed_mps
                turn = self.safety.motion_cfg.turn_speed_radps
                planned: list[tuple[str, float, float, float]] = []
                if horiz == "left":
                    if dist == "near":
                        planned.append(("turn_left", 0.0, turn, 1.2))
                    else:
                        planned.append(("arc_left", 0.45 * fwd, turn, 1.2))
                elif horiz == "right":
                    if dist == "near":
                        planned.append(("turn_right", 0.0, -turn, 1.2))
                    else:
                        planned.append(("arc_right", 0.45 * fwd, -turn, 1.2))
                elif horiz == "slight_left":
                    planned.append(("arc_left", 0.8 * fwd, 0.75 * turn, 0.85 if dist == "near" else 1.2))
                elif horiz == "slight_right":
                    planned.append(("arc_right", 0.8 * fwd, -0.75 * turn, 0.85 if dist == "near" else 1.2))
                else:
                    planned.append(("forward", fwd, 0.0, 0.7 if dist == "near" else 1.25))

                step_log["moves"] = [f"{lbl}({d}s)" for lbl, _vx, _vyaw, d in planned]
                log.info(
                    "approach_target('%s') step %d/%d: horiz=%s dist=%s tof=%s cm -> %s",
                    target,
                    step,
                    steps_cap,
                    horiz,
                    dist,
                    tof_cm,
                    ", ".join(step_log["moves"]),
                )

                braked_early = False
                moved_forward = False
                for lbl, vx, vyaw, dur in planned:
                    if self.safety.is_cancelled():
                        stop_reason = "Cancelled by Stop"
                        break
                    if vx > 0:
                        moved_forward = True
                    if vyaw > 0:
                        last_turn_dir = "left"
                    elif vyaw < 0:
                        last_turn_dir = "right"
                    mres = await self.safety.run_timed_velocity(vx, vyaw, dur, label=lbl)
                    if mres.get("stopped_early"):
                        early = str(mres["stopped_early"])
                        step_log["stopped_early"] = early
                        if "ToF obstacle brake" in early and vx > 0:
                            arrived = True
                            stop_reason = f"Reached target ({early})"
                        else:
                            stop_reason = early
                        braked_early = True
                        break

                last_step_was_close_forward = moved_forward and (dist == "near" or (at_bottom and dist != "far"))
                trace.append(step_log)
                if braked_early or stop_reason == "Cancelled by Stop":
                    break
                await asyncio.sleep(0.5)

        return {
            "ok": arrived or len(trace) > 0,
            "target": target,
            "arrived": arrived,
            "steps_taken": len(trace),
            "reason": stop_reason,
            "trace": trace,
        }
