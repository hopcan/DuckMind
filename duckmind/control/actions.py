"""Atomic actions, composite expressions, native 0.25.0 modes, and vision workflows."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import re
import time
from typing import Any

from PIL import Image

from ..models.vision import VisionClient
from ..robot.base import LOOK_DIRECTIONS, NATIVE_MODES, RobotBackend
from .safety import SafetyController, center_upper_tof_min_m

log = logging.getLogger(__name__)

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def _resized_dimensions(jpeg_bytes: bytes, max_side: int) -> tuple[int, int]:
    """Return the (width, height) that VisionClient.inspect sends to the VLM."""
    try:
        with Image.open(io.BytesIO(jpeg_bytes)) as img:
            w, h = img.size
        longest = max(w, h)
        if longest > max_side and max_side > 0:
            scale = max_side / float(longest)
            return max(1, int(w * scale)), max(1, int(h * scale))
        return max(1, w), max(1, h)
    except Exception:
        return 640, 360


def _normalize_bbox(raw_bbox: Any, img_w: int, img_h: int) -> list[float] | None:
    """Normalize [x1, y1, x2, y2] from [0,1], [0,1000], or pixel coords into [0,1]."""
    if not isinstance(raw_bbox, (list, tuple)) or len(raw_bbox) != 4:
        return None
    try:
        x1, y1, x2, y2 = (float(v) for v in raw_bbox)
    except (TypeError, ValueError):
        return None

    max_val = max(abs(x1), abs(y1), abs(x2), abs(y2))
    if max_val <= 1.01:
        nx1, ny1, nx2, ny2 = x1, y1, x2, y2
    elif max_val > max(img_w, img_h) * 1.05 and max_val <= 1005.0:
        nx1, ny1, nx2, ny2 = x1 / 1000.0, y1 / 1000.0, x2 / 1000.0, y2 / 1000.0
    else:
        nx1, ny1, nx2, ny2 = x1 / float(img_w), y1 / float(img_h), x2 / float(img_w), y2 / float(img_h)

    nx1 = max(0.0, min(1.0, nx1))
    ny1 = max(0.0, min(1.0, ny1))
    nx2 = max(0.0, min(1.0, nx2))
    ny2 = max(0.0, min(1.0, ny2))
    if nx2 < nx1:
        nx1, nx2 = nx2, nx1
    if ny2 < ny1:
        ny1, ny2 = ny2, ny1
    if (nx2 - nx1) < 0.005 or (ny2 - ny1) < 0.005:
        return None
    return [round(nx1, 4), round(ny1, 4), round(nx2, 4), round(ny2, 4)]


def _parse_approach_vlm(answer: str, img_w: int = 640, img_h: int = 360) -> dict[str, Any]:
    """Parse VLM bounding-box JSON into normalized geometry metrics."""
    m = _JSON_BLOCK_RE.search(answer or "")
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict):
                visible = bool(obj.get("visible", False))
                raw_bbox = obj.get("bbox_2d")
                if raw_bbox is None:
                    raw_bbox = obj.get("bbox")
                bbox = _normalize_bbox(raw_bbox, img_w, img_h) if visible else None
                note = str(obj.get("note", "")).strip()
                if bbox is not None:
                    x1, y1, x2, y2 = bbox
                    w = x2 - x1
                    h = y2 - y1
                    cx = (x1 + x2) / 2.0
                    cy = (y1 + y2) / 2.0
                    return {
                        "visible": True,
                        "bbox": bbox,
                        "cx": round(cx, 3),
                        "cy": round(cy, 3),
                        "w": round(w, 3),
                        "h": round(h, 3),
                        "y2": round(y2, 3),
                        "area": round(w * h, 4),
                        "offset": round(0.5 - cx, 3),
                        "note": note,
                    }
                return {"visible": False, "bbox": None, "note": note}
        except Exception as exc:
            log.warning("Failed to parse approach VLM JSON (%s): %r", exc, answer[:160])
    log.warning("approach_target VLM returned no valid bbox JSON: %r", (answer or "")[:160])
    return {"visible": False, "bbox": None, "note": (answer or "")[:120]}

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
        self.last_detection: dict[str, Any] | None = None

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
        aligning = True
        head_pitch = 0.0
        max_side = getattr(getattr(self.vision, "config", None), "max_image_side", 768)

        async with self.safety.lock:
            self.safety.clear_cancel()
            await self.safety.disable_conflicting_modes()
            try:
                for step in range(1, steps_cap + 1):
                    if self.safety.is_cancelled():
                        stop_reason = "Cancelled by Stop"
                        break
                    if not self.safety.heartbeat_fresh():
                        stop_reason = "Dashboard heartbeat lost"
                        break

                    # Lock head joints straight ahead (or slightly pitched down when near) before each capture
                    # to prevent idle_head drift from skewing camera-to-body alignment.
                    try:
                        await self.robot.set_head(0.0, head_pitch, 0.0, 0.0)
                    except Exception:
                        pass

                    jpeg = await self.robot.get_camera_jpeg()
                    img_w, img_h = _resized_dimensions(jpeg, max_side)
                    prompt = (
                        f"Detect '{target}' in this {img_w}x{img_h} image.\n"
                        'Reply with ONLY ONE JSON object (no markdown): '
                        '{"visible": true, "bbox_2d": [x1, y1, x2, y2], "note": "short reason"}.\n'
                        f"bbox_2d coordinates are pixel integers in [0, {img_w}] for x and [0, {img_h}] for y (top-left origin). "
                        f"If '{target}' is not visible, reply {{\"visible\": false, \"bbox_2d\": null, \"note\": \"not visible\"}}."
                    )
                    try:
                        vlm_res = await self.vision.inspect(jpeg, prompt, json_mode=True)
                    except TypeError:
                        vlm_res = await self.vision.inspect(jpeg, prompt)
                    obs = _parse_approach_vlm(vlm_res.get("answer", ""), img_w=img_w, img_h=img_h)
                    nearest_m = center_upper_tof_min_m(self.robot.get_tof())
                    tof_cm = round(nearest_m * 100, 1) if nearest_m is not None else None

                    visible = bool(obs.get("visible", False)) and obs.get("bbox") is not None
                    cx = float(obs.get("cx", 0.5)) if visible else None
                    y2 = float(obs.get("y2", 0.0)) if visible else None
                    w = float(obs.get("w", 0.0)) if visible else None
                    h = float(obs.get("h", 0.0)) if visible else None
                    area = float(obs.get("area", 0.0)) if visible else None
                    offset = float(obs.get("offset", 0.0)) if visible else None

                    bottom_arrived = visible and (y2 >= 0.92 and h >= 0.14)
                    size_arrived = visible and (h >= 0.38 or area >= 0.16)
                    tof_arrived = visible and (tof_cm is not None and tof_cm <= 25.0)
                    is_arrived = bottom_arrived or size_arrived or tof_arrived
                    is_near = visible and ((y2 >= 0.72 and h >= 0.10) or (h >= 0.18))
                    # Slightly pitch head down while near so a floor ball stays visible longer
                    head_pitch = 0.25 if is_near else 0.0

                    self.last_detection = {
                        "target": target,
                        "visible": visible,
                        "bbox": obs.get("bbox"),
                        "cx": cx,
                        "y2": y2,
                        "w": w,
                        "h": h,
                        "area": area,
                        "offset": offset,
                        "arrived": is_arrived,
                        "step": step,
                        "updated_at": time.time(),
                    }

                    step_log: dict[str, Any] = {
                        "step": step,
                        "visible": visible,
                        "bbox": obs.get("bbox"),
                        "cx": cx,
                        "y2": y2,
                        "w": w,
                        "h": h,
                        "offset": offset,
                        "near": is_near,
                        "tof_cm": tof_cm,
                        "note": obs.get("note", ""),
                        "moves": [],
                    }

                    if is_arrived:
                        arrived = True
                        if bottom_arrived:
                            stop_reason = "Reached target (bottom border)"
                        elif size_arrived:
                            stop_reason = "Reached target (large in frame)"
                        else:
                            stop_reason = f"Reached target (ToF {tof_cm} cm)"
                        log.info(
                            "approach_target('%s') step %d/%d: ARRIVED (cx=%.2f y2=%.2f w=%.2f h=%.2f tof=%s cm) — %s",
                            target,
                            step,
                            steps_cap,
                            cx,
                            y2,
                            w,
                            h,
                            tof_cm,
                            stop_reason,
                        )
                        trace.append(step_log)
                        break

                    if not visible:
                        if last_step_was_close_forward:
                            arrived = True
                            stop_reason = "Reached target (disappeared under camera after close approach)"
                            self.last_detection["arrived"] = True
                            log.info(
                                "approach_target('%s') step %d/%d: ARRIVED (disappeared under beak after forward step)",
                                target,
                                step,
                                steps_cap,
                            )
                            trace.append(step_log)
                            break
                        last_step_was_close_forward = False
                        head_pitch = 0.0
                        lost_count += 1
                        if lost_count >= 4:
                            stop_reason = f"Lost sight of '{target}'"
                            log.info("approach_target('%s') step %d/%d: target lost", target, step, steps_cap)
                            trace.append(step_log)
                            break
                        # If the previous turn overshot and hid the target, reverse direction with an expanding gentle sweep.
                        if last_turn_dir is not None:
                            search_side = "right" if last_turn_dir == "left" else "left"
                        else:
                            search_side = last_side
                        search_act = "turn_left" if search_side == "left" else "turn_right"
                        search_dur = round(min(1.2, 0.55 + 0.25 * (lost_count - 1)), 2)
                        search_vyaw = (1.0 if search_side == "left" else -1.0) * round(0.75 * self.safety.motion_cfg.turn_speed_radps, 3)
                        last_turn_dir = search_side
                        aligning = True
                        step_log["moves"].append(f"{search_act}(vyaw={search_vyaw}, {search_dur}s)")
                        log.info(
                            "approach_target('%s') step %d/%d: not visible -> %s(vyaw=%.2f, %.2fs)",
                            target,
                            step,
                            steps_cap,
                            search_act,
                            search_vyaw,
                            search_dur,
                        )
                        await self.safety.run_timed_velocity(0.0, search_vyaw, search_dur, label=search_act)
                        await asyncio.sleep(0.5)
                        trace.append(step_log)
                        continue

                    lost_count = 0
                    assert offset is not None
                    if offset > 0.05:
                        last_side = "left"
                    elif offset < -0.05:
                        last_side = "right"

                    fwd = self.safety.motion_cfg.forward_speed_mps
                    turn = self.safety.motion_cfg.turn_speed_radps
                    abs_off = abs(offset)

                    # Hysteresis turn-then-walk state machine (inspired by official soccer.rs):
                    # Enter in-place alignment when |offset| > 0.16; switch to straight walk when |offset| <= 0.10.
                    if aligning:
                        if abs_off <= 0.10:
                            aligning = False
                    elif abs_off > 0.16:
                        aligning = True

                    if aligning:
                        err = min(1.0, max(0.0, (abs_off - 0.10) / 0.40))
                        sign = 1.0 if offset > 0 else -1.0
                        lbl = "turn_left" if sign > 0 else "turn_right"
                        vx = 0.0
                        vyaw = sign * turn * 0.70
                        dur = min(0.85, 0.40 + 0.45 * err)
                    else:
                        lbl = "forward"
                        vx = fwd
                        vyaw = 0.0
                        dur = 0.70 if is_near else 1.20

                    vx = round(vx, 3)
                    vyaw = round(vyaw, 3)
                    dur = round(dur, 2)
                    planned = [(lbl, vx, vyaw, dur)]
                    step_log["moves"] = [f"{lbl}(vx={vx}, vyaw={vyaw}, {dur}s)"]
                    log.info(
                        "approach_target('%s') step %d/%d: cx=%.2f y2=%.2f w=%.2f h=%.2f off=%+.2f near=%s align=%s tof=%s cm -> %s",
                        target,
                        step,
                        steps_cap,
                        cx,
                        y2,
                        w,
                        h,
                        offset,
                        is_near,
                        aligning,
                        tof_cm,
                        ", ".join(step_log["moves"]),
                    )

                    braked_early = False
                    moved_forward = False
                    for p_lbl, p_vx, p_vyaw, p_dur in planned:
                        if self.safety.is_cancelled():
                            stop_reason = "Cancelled by Stop"
                            break
                        if p_vx > 0:
                            moved_forward = True
                        if p_vyaw > 0:
                            last_turn_dir = "left"
                        elif p_vyaw < 0:
                            last_turn_dir = "right"
                        mres = await self.safety.run_timed_velocity(p_vx, p_vyaw, p_dur, label=p_lbl)
                        if mres.get("stopped_early"):
                            early = str(mres["stopped_early"])
                            step_log["stopped_early"] = early
                            if "ToF obstacle brake" in early and p_vx > 0:
                                arrived = True
                                self.last_detection["arrived"] = True
                                stop_reason = f"Reached target ({early})"
                            else:
                                stop_reason = early
                            braked_early = True
                            break

                    # Only treat a subsequent disappearance as "rolled under beak" when we were genuinely close
                    really_close = (y2 >= 0.85 and h >= 0.12) or (h >= 0.22) or (tof_cm is not None and tof_cm <= 35.0)
                    last_step_was_close_forward = moved_forward and really_close
                    trace.append(step_log)
                    if braked_early or stop_reason == "Cancelled by Stop":
                        break
                    await asyncio.sleep(0.5)
            finally:
                try:
                    await self.robot.set_head(0.0, 0.0, 0.0, 0.0)
                except Exception:
                    pass

        return {
            "ok": arrived or len(trace) > 0,
            "target": target,
            "arrived": arrived,
            "steps_taken": len(trace),
            "reason": stop_reason,
            "trace": trace,
        }
