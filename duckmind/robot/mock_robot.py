"""Built-in MockRobot for offline testing on Windows/Linux without physical hardware."""

from __future__ import annotations

import asyncio
import io
import math
import time
from typing import Any

from PIL import Image, ImageDraw

from .base import LOOK_DIRECTIONS, NATIVE_MODES, RobotBackend


class MockRobot(RobotBackend):
    """Simulates a Microduck 0.25.0 with synthetic camera, 8x8 ToF, odometry, and native modes."""

    def __init__(self, serial: str = "mock-duck-0250"):
        self.serial = serial
        self.connected = False
        self.homed = True
        self.enabled = True
        self.posture = "standing"
        self.policy = "walk"
        self.gaze = "center"
        self.x = 0.0
        self.y = 0.0
        self.yaw = 0.0
        self.vx = 0.0
        self.vyaw = 0.0
        self.battery_percent = 86.0
        self.cpu_temp_c = 44.5
        self.active_modes: dict[str, bool] = {m: False for m in NATIVE_MODES}
        self.padd_enabled: bool = False
        self.hand_near: bool = False
        self.obstacle_m: float = 1.45
        self.action_log: list[dict[str, Any]] = []
        self._frame_seq = 0

    async def connect(self) -> None:
        self.connected = True

    async def close(self) -> None:
        self.connected = False

    async def reconnect(self, duck_ip: str | None = None) -> dict[str, Any]:
        await self.close()
        await self.connect()
        return {"ok": True, "connected": True, "duck_ip": "mock://local", "error": None}

    def set_hand_near(self, near: bool) -> None:
        self.hand_near = near

    def set_obstacle_distance(self, distance_m: float) -> None:
        self.obstacle_m = max(0.05, float(distance_m))

    def get_tof(self) -> dict[str, Any]:
        zones = []
        base_m = 0.14 if self.hand_near else self.obstacle_m
        for i in range(64):
            row, col = i // 8, i % 8
            if self.hand_near and row < 6 and 1 <= col <= 6:
                dist = round(base_m + 0.01 * abs(col - 3.5), 3)
            elif row >= 6:
                dist = round(0.45 + 0.03 * (7 - row), 3)
            else:
                dist = round(base_m + 0.05 * abs(col - 3.5), 3)
            zones.append({"kind": "range", "status": 5, "distance_m": dist})
        return {
            "available": True,
            "rows": 8,
            "cols": 8,
            "seq": self._frame_seq,
            "zones": zones,
            "nearest_m": min(z["distance_m"] for z in zones),
            "updated_at": time.monotonic(),
        }

    def status(self) -> dict[str, Any]:
        if not self.connected:
            control_mode = "offline"
        elif not self.homed and not self.enabled:
            control_mode = "limp"
        elif self.policy == "held" or (self.homed and not self.enabled):
            control_mode = "held"
        elif self.posture == "sitting" or self.policy == "sit":
            control_mode = "sit"
        else:
            control_mode = "walk"
        return {
            "mode": "mock",
            "connected": self.connected,
            "duck_ip": "mock://local",
            "serial": self.serial,
            "name": "duck-mock",
            "release": "0.25.0-mock",
            "error": None,
            "telemetry_age_s": 0.02,
            "posture": self.posture,
            "policy": self.policy,
            "control_mode": control_mode,
            "policy_mode": "walk",
            "gaze": self.gaze,
            "homed": self.homed,
            "enabled": self.enabled,
            "odom": {"x": round(self.x, 3), "y": round(self.y, 3), "yaw_deg": round(math.degrees(self.yaw), 1)},
            "safety": {"fallen": False, "limp": not self.enabled, "picked_up": False},
            "battery_percent": self.battery_percent,
            "cpu_temp_c": self.cpu_temp_c,
            "tof": self.get_tof(),
            "native_modes": dict(self.active_modes),
            "padd_enabled": self.padd_enabled,
            "hand_near": self.hand_near,
        }

    async def get_camera_jpeg(self) -> bytes:
        self._frame_seq += 1
        img = Image.new("RGB", (640, 360), color=(22, 30, 46))
        draw = ImageDraw.Draw(img)

        # Simulated floor + horizon
        draw.rectangle([0, 220, 640, 360], fill=(34, 44, 62))
        draw.line([0, 220, 640, 220], fill=(80, 110, 150), width=2)

        # Shift virtual objects based on head gaze
        shift = {"left": 140, "right": -140, "center": 0, "up": 0, "down": 0}.get(self.gaze, 0)
        y_shift = {"up": 55, "down": -55}.get(self.gaze, 0)

        # Blue ball, red cone, green mug
        draw.ellipse([270 + shift, 195 + y_shift, 330 + shift, 255 + y_shift], fill=(56, 152, 255), outline=(200, 230, 255))
        draw.polygon([(140 + shift, 255 + y_shift), (170 + shift, 175 + y_shift), (200 + shift, 255 + y_shift)], fill=(235, 82, 82))
        draw.rectangle([430 + shift, 190 + y_shift, 475 + shift, 255 + y_shift], fill=(52, 200, 120))

        if self.hand_near:
            draw.rounded_rectangle([200, 80, 440, 310], radius=36, fill=(238, 190, 154), outline=(255, 225, 195), width=3)
            draw.text((255, 185), "HAND NEAR (14 cm)", fill=(40, 20, 10))

        modes = ", ".join(k for k, v in self.active_modes.items() if v) or "none"
        hud = f"MOCK POV | posture={self.posture} | gaze={self.gaze} | modes={modes} | frame={self._frame_seq}"
        draw.rectangle([0, 0, 640, 28], fill=(10, 14, 22))
        draw.text((10, 8), hud, fill=(190, 220, 255))

        out = io.BytesIO()
        img.save(out, format="JPEG", quality=82)
        return out.getvalue()

    async def send_velocity(self, vx: float, vyaw: float) -> dict[str, Any]:
        self.vx = vx
        self.vyaw = vyaw
        dt = 0.1
        self.yaw += vyaw * dt
        self.x += vx * math.cos(self.yaw) * dt
        self.y += vx * math.sin(self.yaw) * dt
        return {"accepted": True, "vx": vx, "vyaw": vyaw}

    async def stop(self) -> dict[str, Any]:
        self.vx = 0.0
        self.vyaw = 0.0
        self.action_log.append({"action": "stop", "t": time.monotonic()})
        return {"accepted": True, "stop_verified": True}

    async def look(self, direction: str) -> dict[str, Any]:
        if direction not in LOOK_DIRECTIONS:
            raise ValueError(f"Unknown look direction: {direction!r}")
        await asyncio.sleep(0.05)
        self.gaze = direction
        self.action_log.append({"action": f"look_{direction}", "t": time.monotonic()})
        return {"accepted": True, "direction": direction}

    async def look_target(self, x: float, y: float, z: float, neck_pitch: float = 0.0) -> dict[str, Any]:
        if abs(y) < 0.12 and abs(z) < 0.12:
            self.gaze = "center"
        elif abs(y) >= abs(z):
            self.gaze = "left" if y > 0 else "right"
        else:
            self.gaze = "up" if z > 0 else "down"
        return {"accepted": True, "target": {"x": x, "y": y, "z": z, "neck_pitch": neck_pitch}, "gaze": self.gaze}

    async def set_head(
        self,
        neck_pitch: float,
        head_pitch: float,
        head_yaw: float,
        head_roll: float = 0.0,
    ) -> dict[str, Any]:
        if abs(head_yaw) < 0.15 and abs(head_pitch) < 0.15:
            self.gaze = "center"
        elif abs(head_yaw) >= abs(head_pitch):
            self.gaze = "left" if head_yaw > 0 else "right"
        else:
            self.gaze = "up" if head_pitch < 0 else "down"
        return {
            "accepted": True,
            "head": {
                "neck_pitch": neck_pitch,
                "head_pitch": head_pitch,
                "head_yaw": head_yaw,
                "head_roll": head_roll,
            },
            "gaze": self.gaze,
        }

    async def sit(self) -> dict[str, Any]:
        await asyncio.sleep(0.05)
        self.posture = "sitting"
        self.policy = "sit"
        self.action_log.append({"action": "sit", "t": time.monotonic()})
        return {"accepted": True, "posture": "sitting", "policy": "sit"}

    async def wake(self) -> dict[str, Any]:
        await asyncio.sleep(0.05)
        steps = []
        if not self.homed:
            self.homed = True
            self.policy = "held"
            steps.append("init")
        self.action_log.append({"action": "wake", "steps": steps, "t": time.monotonic()})
        return {"accepted": True, "steps": steps, "homed": True, "enabled": self.enabled, "policy": self.policy}

    async def hold(self) -> dict[str, Any]:
        await self.stop()
        self.homed = True
        self.enabled = False
        self.policy = "held"
        self.action_log.append({"action": "hold", "t": time.monotonic()})
        return {"accepted": True, "enabled": False, "policy": "held"}

    async def relax(self) -> dict[str, Any]:
        await self.stop()
        self.homed = False
        self.enabled = False
        self.policy = "limp"
        self.action_log.append({"action": "relax", "t": time.monotonic()})
        return {"accepted": True, "enabled": False, "policy": "limp"}

    async def stand(self) -> dict[str, Any]:
        steps = []
        if not self.homed:
            wake_res = await self.wake()
            steps.extend(wake_res["steps"])
        if not self.enabled or self.policy == "held":
            self.enabled = True
            steps.append("enable")
        await asyncio.sleep(0.05)
        self.posture = "standing"
        self.policy = "walk"
        steps.append("pose_release")
        self.action_log.append({"action": "stand", "policy": "walk", "t": time.monotonic()})
        return {"accepted": True, "posture": "standing", "policy": "walk", "steps": steps}

    async def chirp(self) -> dict[str, Any]:
        self.action_log.append({"action": "chirp", "t": time.monotonic()})
        return {"accepted": True, "sound": "chirp"}

    async def quack(self) -> dict[str, Any]:
        self.action_log.append({"action": "quack", "t": time.monotonic()})
        return {"ok": True, "sound": "quack"}

    async def set_mode(self, mode: str, enabled: bool) -> dict[str, Any]:
        if mode not in NATIVE_MODES:
            raise ValueError(f"Unsupported native mode: {mode!r}")
        self.active_modes[mode] = enabled
        self.action_log.append({"action": f"mode:{mode}", "enabled": enabled, "t": time.monotonic()})
        return {"ok": True, "mode": mode, "enabled": enabled}

    async def set_padd(self, enabled: bool) -> dict[str, Any]:
        self.padd_enabled = enabled
        self.action_log.append({"action": "padd", "enabled": enabled, "t": time.monotonic()})
        return {"ok": True, "padd_enabled": enabled}
