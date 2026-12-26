"""Physical Microduck 0.25.0 backend combining SSH tunnel + WebRTC peer + robotctl."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from ..config import RobotConfig
from .base import LOOK_DIRECTIONS, LOOK_TARGETS, NATIVE_MODES, RobotBackend
from .ssh_tunnel import SshTunnelManager
from .webrtc_peer import WebRtcPeer

log = logging.getLogger(__name__)


class PhysicalRobot(RobotBackend):
    """Controls a real Microduck 0.25.0 without installing any extra services on the duck."""

    def __init__(self, duck_ip: str, config: RobotConfig):
        self.duck_ip = duck_ip
        self.config = config
        self.ssh = SshTunnelManager(
            duck_ip=duck_ip,
            ssh_user=config.ssh_user,
            remote_web_port=config.remote_web_port,
            remote_signal_port=config.remote_signal_port,
        )
        self.peer: WebRtcPeer | None = None
        self.active_modes: dict[str, bool] = {m: False for m in NATIVE_MODES}
        self.padd_enabled: bool | None = None
        self.gaze: str = "center"
        self._connect_error: str | None = None
        self._reconnect_lock = asyncio.Lock()

    async def connect(self) -> None:
        try:
            web_port, signal_port = await self.ssh.start_tunnel()
            self.peer = WebRtcPeer(
                host="127.0.0.1",
                web_port=web_port,
                signal_port=signal_port,
                serial=self.config.serial,
                state_hz=self.config.state_hz,
            )
            await self.peer.start()
            self._connect_error = None
        except Exception as exc:
            self._connect_error = str(exc)
            log.error("Failed to connect to physical duck %s: %s", self.duck_ip, exc)

    async def close(self) -> None:
        if self.peer:
            await self.peer.close()
            self.peer = None
        self.ssh.stop_tunnel()

    async def reconnect(self, duck_ip: str | None = None) -> dict[str, Any]:
        async with self._reconnect_lock:
            target_ip = (duck_ip or "").strip()
            if target_ip:
                self.duck_ip = target_ip
                self.ssh.duck_ip = target_ip
            await self.close()
            await self.connect()
            st = self.status()
            connected = bool(st.get("connected"))
            return {
                "ok": connected,
                "connected": connected,
                "duck_ip": self.duck_ip,
                "error": self._connect_error or st.get("error"),
            }

    def status(self) -> dict[str, Any]:
        peer = self.peer
        ssh_alive = bool(self.ssh._proc is not None and self.ssh._proc.poll() is None)
        connected = bool(peer and peer.connected and ssh_alive)
        state = (peer.state if peer else {}) or {}
        safety = state.get("safety") or {}
        telemetry_age = round(time.monotonic() - peer.state_at, 2) if (peer and peer.state_at) else None
        homed = peer.policies.get("homed") if peer else None
        enabled = peer.policies.get("enabled") if peer else None
        raw_policy = state.get("policy")
        is_sitting = raw_policy == "sit" or (peer is not None and peer.policies.get("sitting") is True)
        if not connected:
            control_mode = "offline"
        elif safety.get("limp") is True or (homed is False and not enabled):
            control_mode = "limp"
        elif raw_policy == "held" or (homed is True and enabled is False):
            control_mode = "held"
        elif is_sitting:
            control_mode = "sit"
        else:
            control_mode = "walk"
        posture = "sitting" if is_sitting else "standing"
        return {
            "mode": "physical",
            "connected": connected,
            "duck_ip": self.duck_ip,
            "serial": (peer.identity.get("serial") if peer else None) or self.config.serial,
            "name": (peer.identity.get("name") if peer else None) or "microduck",
            "release": peer.identity.get("release") if peer else None,
            "error": (peer.last_error if peer else None) or self._connect_error,
            "telemetry_age_s": telemetry_age,
            "posture": posture,
            "policy": raw_policy,
            "control_mode": control_mode,
            "policy_mode": peer.policies.get("mode") if peer else None,
            "gaze": self.gaze,
            "homed": homed,
            "enabled": enabled,
            "safety": safety,
            "battery_percent": state.get("battery_percent") or (peer.health.get("battery_percent") if peer else None),
            "cpu_temp_c": state.get("cpu_temp_c") or (peer.health.get("cpu_temp_c") if peer else None),
            "tof": self.get_tof(),
            "native_modes": dict(self.active_modes),
            "padd_enabled": self.padd_enabled,
        }

    def get_tof(self) -> dict[str, Any]:
        if not self.peer:
            return {"available": False, "zones": [], "nearest_m": None}
        return self.peer.tof

    async def get_camera_jpeg(self) -> bytes:
        if not self.peer:
            raise RuntimeError("WebRTC peer is not initialized")
        return await self.peer.capture_jpeg()

    async def send_velocity(self, vx: float, vyaw: float) -> dict[str, Any]:
        if not self.peer:
            raise RuntimeError("Robot not connected")
        return await self.peer.rpc("robot.move", {"vx": float(vx), "vy": 0.0, "vyaw": float(vyaw)}, timeout_ms=1500)

    async def stop(self) -> dict[str, Any]:
        if not self.peer:
            return {"accepted": False, "error": "Not connected"}
        res = await self.peer.rpc("robot.stop", {}, timeout_ms=2000)
        return {"accepted": True, "result": res}

    async def look(self, direction: str) -> dict[str, Any]:
        if direction not in LOOK_DIRECTIONS:
            raise ValueError(f"Unknown look direction: {direction!r}")
        if not self.peer:
            raise RuntimeError("Robot not connected")
        target = LOOK_TARGETS[direction]
        res = await self.peer.rpc("robot.look", target, timeout_ms=2500)
        self.gaze = direction
        await asyncio.sleep(0.75)
        return {"accepted": True, "direction": direction, "result": res}

    async def look_target(self, x: float, y: float, z: float, neck_pitch: float = 0.0) -> dict[str, Any]:
        if not self.peer:
            raise RuntimeError("Robot not connected")
        target = {"x": float(x), "y": float(y), "z": float(z), "neck_pitch": float(neck_pitch)}
        res = await self.peer.rpc("robot.look", target, timeout_ms=1000)
        if abs(y) < 0.12 and abs(z) < 0.12:
            self.gaze = "center"
        elif abs(y) >= abs(z):
            self.gaze = "left" if y > 0 else "right"
        else:
            self.gaze = "up" if z > 0 else "down"
        return {"accepted": True, "target": target, "gaze": self.gaze, "result": res}

    async def set_head(
        self,
        neck_pitch: float,
        head_pitch: float,
        head_yaw: float,
        head_roll: float = 0.0,
    ) -> dict[str, Any]:
        if not self.peer:
            raise RuntimeError("Robot not connected")
        params = {
            "neck_pitch": float(neck_pitch),
            "head_pitch": float(head_pitch),
            "head_yaw": float(head_yaw),
            "head_roll": float(head_roll),
        }
        res = await self.peer.rpc("robot.head", params, timeout_ms=1000)
        if abs(head_yaw) < 0.15 and abs(head_pitch) < 0.15:
            self.gaze = "center"
        elif abs(head_yaw) >= abs(head_pitch):
            self.gaze = "left" if head_yaw > 0 else "right"
        else:
            self.gaze = "up" if head_pitch < 0 else "down"
        return {"accepted": True, "head": params, "gaze": self.gaze, "result": res}

    async def sit(self) -> dict[str, Any]:
        if not self.peer:
            raise RuntimeError("Robot not connected")
        if self.peer.state.get("seated") is True:
            return {"accepted": True, "posture": "sitting", "already": True}
        res = await self.peer.rpc("robot.do", {"skill": "sit_toggle"}, timeout_ms=3000)
        await asyncio.sleep(0.6)
        return {"accepted": True, "posture": "sitting", "result": res}

    async def wake(self) -> dict[str, Any]:
        """Power joints and ramp to home pose (robot.init, like first '+' press on gamepad)."""
        if not self.peer:
            raise RuntimeError("Robot not connected")
        policies = await self.peer.rpc("robot.policies", {}, timeout_ms=3000)
        if isinstance(policies, dict):
            self.peer.policies = policies

        steps: list[str] = []
        if not self.peer.policies.get("homed"):
            res = await self.peer.rpc("robot.init", {}, timeout_ms=5000)
            log.info("robot.init -> %s", res)
            steps.append("init")
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline:
                await asyncio.sleep(0.35)
                policies = await self.peer.rpc("robot.policies", {}, timeout_ms=3000)
                if isinstance(policies, dict):
                    self.peer.policies = policies
                    if policies.get("homed"):
                        break

        return {
            "accepted": True,
            "steps": steps,
            "homed": self.peer.policies.get("homed"),
            "enabled": self.peer.policies.get("enabled"),
            "policy": self.peer.state.get("policy"),
        }

    async def hold(self) -> dict[str, Any]:
        """Pause active walking policy while holding the current stiff pose (robot.enable off)."""
        if not self.peer:
            raise RuntimeError("Robot not connected")
        await self.peer.rpc("robot.stop", {}, timeout_ms=2000)
        res = await self.peer.rpc("robot.enable", {"on": False, "toggle": False}, timeout_ms=3000)
        log.info("robot.enable(on=False) [hold] -> %s", res)
        try:
            policies = await self.peer.rpc("robot.policies", {}, timeout_ms=2000)
            if isinstance(policies, dict):
                self.peer.policies = policies
        except Exception:
            pass
        return {
            "accepted": True,
            "enabled": False,
            "policy": self.peer.state.get("policy") or "held",
            "result": res,
        }

    async def relax(self) -> dict[str, Any]:
        """Stop motion and cut power to the joints via native `robotctl robot relax --yes`."""
        if self.peer and self.peer.connected:
            try:
                await self.peer.rpc("robot.stop", {}, timeout_ms=2000)
            except Exception:
                pass
        res = await self.ssh.relax()
        log.info("robotctl robot relax --yes -> %s", res)
        if self.peer and self.peer.connected:
            try:
                policies = await self.peer.rpc("robot.policies", {}, timeout_ms=2000)
                if isinstance(policies, dict):
                    self.peer.policies = policies
            except Exception:
                pass
        return {"accepted": True, "enabled": False, "result": res}

    async def stand(self) -> dict[str, Any]:
        """Hand the robot to the walk policy (like second '+' press) and stand up if seated."""
        if not self.peer:
            raise RuntimeError("Robot not connected")
        policies = await self.peer.rpc("robot.policies", {}, timeout_ms=3000)
        if isinstance(policies, dict):
            self.peer.policies = policies

        steps: list[str] = []
        if not self.peer.policies.get("homed"):
            wake_res = await self.wake()
            steps.extend(wake_res.get("steps") or [])

        if not self.peer.policies.get("enabled") or self.peer.state.get("policy") == "held":
            res = await self.peer.rpc("robot.enable", {"on": True, "toggle": False}, timeout_ms=4000)
            log.info("robot.enable(on=True) -> %s", res)
            steps.append("enable")
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                await asyncio.sleep(0.35)
                policies = await self.peer.rpc("robot.policies", {}, timeout_ms=3000)
                if isinstance(policies, dict):
                    self.peer.policies = policies
                    if policies.get("enabled") and self.peer.state.get("policy") in ("walk", "stand", "sit"):
                        break

        is_sitting = self.peer.policies.get("sitting") is True or self.peer.state.get("policy") == "sit"
        if is_sitting:
            await self.peer.rpc("robot.do", {"skill": "sit_toggle"}, timeout_ms=3000)
            steps.append("sit_toggle")
            await asyncio.sleep(1.0)

        try:
            await self.peer.rpc("robot.pose", {"active": False}, timeout_ms=2000)
            steps.append("pose_release")
        except Exception as exc:
            log.debug("robot.pose release skipped: %s", exc)

        policies = await self.peer.rpc("robot.policies", {}, timeout_ms=3000)
        if isinstance(policies, dict):
            self.peer.policies = policies

        return {
            "accepted": True,
            "posture": "standing",
            "policy": self.peer.state.get("policy") or "walk",
            "policy_mode": self.peer.policies.get("mode"),
            "steps": steps,
        }

    async def chirp(self) -> dict[str, Any]:
        if not self.peer:
            raise RuntimeError("Robot not connected")
        res = await self.peer.rpc("robot.sound", {"tag": "chirp"}, timeout_ms=2000)
        return {"accepted": True, "sound": "chirp", "result": res}

    async def quack(self) -> dict[str, Any]:
        return await self.ssh.quack()

    async def set_mode(self, mode: str, enabled: bool) -> dict[str, Any]:
        res = await self.ssh.set_mode(mode, enabled)
        self.active_modes[mode] = enabled
        return res

    async def set_padd(self, enabled: bool) -> dict[str, Any]:
        res = await self.ssh.set_padd(enabled)
        self.padd_enabled = enabled
        return res
