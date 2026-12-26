"""Abstract interface shared by PhysicalRobot and MockRobot."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

LOOK_DIRECTIONS = ("up", "down", "left", "right", "center")
NATIVE_MODES = ("theremin", "flashlight")

LOOK_TARGETS: dict[str, dict[str, float]] = {
    "up": {"x": 1.0, "y": 0.0, "z": 0.5, "neck_pitch": 0.0},
    "down": {"x": 1.0, "y": 0.0, "z": -0.5, "neck_pitch": 0.0},
    "left": {"x": 1.0, "y": 0.5, "z": 0.0, "neck_pitch": 0.0},
    "right": {"x": 1.0, "y": -0.5, "z": 0.0, "neck_pitch": 0.0},
    "center": {"x": 1.0, "y": 0.0, "z": 0.0, "neck_pitch": 0.0},
}


class RobotBackend(ABC):
    """Unified async interface for physical Microduck 0.25.0 and MockRobot."""

    @abstractmethod
    async def connect(self) -> None:
        """Start transport connections."""

    @abstractmethod
    async def close(self) -> None:
        """Cleanly stop transport connections."""

    async def reconnect(self, duck_ip: str | None = None) -> dict[str, Any]:
        """Close and re-establish robot transport connections (optionally switching duck IP)."""
        await self.close()
        await self.connect()
        st = self.status()
        connected = bool(st.get("connected"))
        return {
            "ok": connected,
            "connected": connected,
            "duck_ip": st.get("duck_ip"),
            "error": st.get("error"),
        }

    @abstractmethod
    def status(self) -> dict[str, Any]:
        """Return latest robot telemetry, connection state, ToF, and active modes."""

    @abstractmethod
    def get_tof(self) -> dict[str, Any]:
        """Return latest 8x8 ToF snapshot."""

    @abstractmethod
    async def get_camera_jpeg(self) -> bytes:
        """Return a fresh JPEG frame from the head camera."""

    @abstractmethod
    async def send_velocity(self, vx: float, vyaw: float) -> dict[str, Any]:
        """Send a single robot.move velocity tick."""

    @abstractmethod
    async def stop(self) -> dict[str, Any]:
        """Send robot.stop and confirm stop."""

    @abstractmethod
    async def look(self, direction: str) -> dict[str, Any]:
        """Move head to one of LOOK_DIRECTIONS."""

    @abstractmethod
    async def look_target(self, x: float, y: float, z: float, neck_pitch: float = 0.0) -> dict[str, Any]:
        """Stream a continuous head-look target without blocking settle sleep."""

    @abstractmethod
    async def set_head(
        self,
        neck_pitch: float,
        head_pitch: float,
        head_yaw: float,
        head_roll: float = 0.0,
    ) -> dict[str, Any]:
        """Stream direct head joint targets (radians) via robot.head, matching official padd."""

    @abstractmethod
    async def sit(self) -> dict[str, Any]:
        """Transition duck to seated posture."""

    @abstractmethod
    async def stand(self) -> dict[str, Any]:
        """Ensure motors are homed/enabled and transition duck to standing posture."""

    @abstractmethod
    async def wake(self) -> dict[str, Any]:
        """Home (robot.init) motors to the held pose."""

    @abstractmethod
    async def hold(self) -> dict[str, Any]:
        """Pause the active policy while holding the current stiff pose (robot.enable off)."""

    @abstractmethod
    async def relax(self) -> dict[str, Any]:
        """Stop motion and disable motor power (limp/rest)."""

    @abstractmethod
    async def chirp(self) -> dict[str, Any]:
        """Play stock chirp sound over WebRTC."""

    @abstractmethod
    async def quack(self) -> dict[str, Any]:
        """Play robot's unique SoC-derived quack (0.25.0 native)."""

    @abstractmethod
    async def set_mode(self, mode: str, enabled: bool) -> dict[str, Any]:
        """Toggle a native 0.25.0 mode (theremin, laser_track, flashlight)."""

    @abstractmethod
    async def set_padd(self, enabled: bool) -> dict[str, Any]:
        """Pause or resume the duck's gamepad daemon (padd.service)."""
