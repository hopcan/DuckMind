"""FastAPI application exposing DuckMind REST API and modern Web Dashboard."""

from __future__ import annotations

from collections import deque
from contextlib import asynccontextmanager
import asyncio
import logging
from pathlib import Path
import subprocess
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..agent.planner import DuckAgent
from ..config import DuckMindConfig
from ..control.actions import ActionExecutor
from ..control.reflex import ReflexEngine
from ..control.safety import SafetyController, center_upper_tof_min_m
from ..models.manager import ModelManager
from ..models.vision import VisionClient
from ..robot.base import RobotBackend
from ..robot.duckctl import DuckctlManager
from ..robot.mock_robot import MockRobot
from ..robot.physical_robot import PhysicalRobot

log = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


def _discover_hotspot_duck_sync(ssh_user: str, subnet_prefix: str = "10.42.0.", host_ip: str = "10.42.0.1") -> str | None:
    """Scan ARP neighbors and dnsmasq leases on the Thor hotspot subnet for a reachable duck."""
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(ip: str) -> None:
        ip = ip.strip()
        if ip.startswith(subnet_prefix) and ip != host_ip and ip not in seen:
            seen.add(ip)
            candidates.append(ip)

    try:
        proc = subprocess.run(["ip", "neigh", "show"], capture_output=True, text=True, timeout=3)
        for line in proc.stdout.splitlines():
            parts = line.split()
            if parts:
                _add(parts[0])
    except Exception:
        pass

    for lease_dir in (Path("/var/lib/NetworkManager"), Path("/var/lib/misc")):
        if not lease_dir.is_dir():
            continue
        for lease_file in lease_dir.glob("*leases*"):
            try:
                for line in lease_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                    parts = line.split()
                    if len(parts) >= 3:
                        _add(parts[2])
            except Exception:
                pass

    for ip in candidates:
        try:
            probe = subprocess.run(
                [
                    "ssh",
                    "-o", "BatchMode=yes",
                    "-o", "ConnectTimeout=2",
                    "-o", "StrictHostKeyChecking=accept-new",
                    f"{ssh_user}@{ip}",
                    "true",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=4,
            )
            if probe.returncode == 0:
                return ip
        except Exception:
            continue
    return None


class MemoryLogHandler(logging.Handler):
    """Ring-buffer logging handler exposed to the Dashboard's Live Logs panel."""

    def __init__(self, maxlen: int = 200):
        super().__init__()
        self.entries: deque[dict[str, Any]] = deque(maxlen=maxlen)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.entries.append(
                {
                    "time": time.strftime("%H:%M:%S", time.localtime(record.created)),
                    "level": record.levelname,
                    "logger": record.name.replace("duckmind.", ""),
                    "message": record.getMessage(),
                }
            )
        except Exception:
            pass

    def recent(self, limit: int = 80) -> list[dict[str, Any]]:
        items = list(self.entries)
        return items[-max(1, min(limit, len(items))) :] if items else []

    def clear(self) -> None:
        self.entries.clear()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=600)


class ModeRequest(BaseModel):
    mode: str
    enabled: bool = True


class QuickActionRequest(BaseModel):
    action: str
    duration_seconds: float | None = None


class MockHandRequest(BaseModel):
    near: bool


class DuckctlOpenRequest(BaseModel):
    name: str | None = None


class JoystickAxesRequest(BaseModel):
    x: float = Field(ge=-1.0, le=1.0)
    y: float = Field(ge=-1.0, le=1.0)


class ReconnectRequest(BaseModel):
    duck_ip: str | None = None


def create_app(
    *,
    config: DuckMindConfig,
    mock: bool = False,
    duck_ip: str | None = None,
    robot_override: RobotBackend | None = None,
) -> FastAPI:
    if robot_override is not None:
        robot = robot_override
    elif mock:
        robot = MockRobot(serial=config.robot.serial)
    else:
        if not duck_ip:
            raise ValueError("duck_ip is required when mock=False")
        robot = PhysicalRobot(duck_ip=duck_ip, config=config.robot)

    models = ModelManager(config)
    vision = VisionClient(config.vlm) if config.vlm.enabled else None
    safety = SafetyController(robot, config.motion)
    actions = ActionExecutor(robot, safety, vision)
    reflex = ReflexEngine(robot, safety, config.reflex)
    agent = DuckAgent(config, actions)
    duckctl = DuckctlManager(default_name=config.robot.name, mock=isinstance(robot, MockRobot))
    joystick_state: dict[str, Any] = {"active": False, "last_at": 0.0}
    reconnect_state: dict[str, Any] = {
        "reconnecting": False,
        "attempts": 0,
        "next_retry_s": None,
        "last_error": None,
    }
    deadman_task: asyncio.Task[None] | None = None
    reconnect_task: asyncio.Task[None] | None = None
    log_buffer = MemoryLogHandler(maxlen=250)
    duckmind_logger = logging.getLogger("duckmind")
    duckmind_logger.addHandler(log_buffer)
    if duckmind_logger.level == logging.NOTSET:
        duckmind_logger.setLevel(logging.INFO)

    async def _joystick_deadman_loop() -> None:
        while True:
            await asyncio.sleep(0.15)
            if joystick_state["active"] and (time.monotonic() - joystick_state["last_at"]) > 0.45:
                joystick_state["active"] = False
                safety.is_moving = False
                try:
                    await robot.stop()
                except Exception:
                    pass

    async def _auto_reconnect_loop() -> None:
        if isinstance(robot, MockRobot):
            return
        last_attempt_at = 0.0
        while True:
            await asyncio.sleep(1.0)
            if duckctl.status().get("running"):
                reconnect_state["reconnecting"] = False
                reconnect_state["next_retry_s"] = None
                continue
            st = robot.status()
            if st.get("connected"):
                if reconnect_state["attempts"] > 0:
                    log.info("Robot reconnected to %s", st.get("duck_ip"))
                reconnect_state["attempts"] = 0
                reconnect_state["reconnecting"] = False
                reconnect_state["next_retry_s"] = None
                reconnect_state["last_error"] = None
                continue
            if reconnect_state["reconnecting"]:
                continue
            interval = 5.0 if reconnect_state["attempts"] < 3 else 15.0
            elapsed = time.monotonic() - last_attempt_at
            remaining = max(0.0, interval - elapsed)
            reconnect_state["next_retry_s"] = round(remaining, 1)
            if remaining > 0.0:
                continue

            reconnect_state["attempts"] += 1
            reconnect_state["reconnecting"] = True
            reconnect_state["next_retry_s"] = None
            last_attempt_at = time.monotonic()
            current_ip = str(st.get("duck_ip") or "")
            log.info(
                "Auto-reconnect attempt #%d to %s",
                reconnect_state["attempts"],
                current_ip,
            )
            try:
                target_ip: str | None = None
                if current_ip.startswith("10.42.0."):
                    found_ip = await asyncio.to_thread(_discover_hotspot_duck_sync, config.robot.ssh_user)
                    if found_ip and found_ip != current_ip:
                        log.info("Auto-discovered duck on hotspot at %s (was %s)", found_ip, current_ip)
                        target_ip = found_ip
                res = await robot.reconnect(duck_ip=target_ip)
                reconnect_state["last_error"] = res.get("error")
                if res.get("connected"):
                    reconnect_state["attempts"] = 0
                    log.info("Auto-reconnect succeeded (%s)", res.get("duck_ip"))
            except Exception as exc:
                reconnect_state["last_error"] = str(exc)
                log.warning("Auto-reconnect error: %s", exc)
            finally:
                reconnect_state["reconnecting"] = False

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        nonlocal deadman_task, reconnect_task
        log.info("DuckMind starting (mock=%s, duck_ip=%s)", isinstance(robot, MockRobot), duck_ip)
        await robot.connect()
        await models.start()
        reflex.start()
        deadman_task = asyncio.create_task(_joystick_deadman_loop())
        reconnect_task = asyncio.create_task(_auto_reconnect_loop())
        try:
            yield
        finally:
            for task in (deadman_task, reconnect_task):
                if task is not None:
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass
            duckctl.close()
            await reflex.stop()
            await robot.close()
            models.stop()
            duckmind_logger.removeHandler(log_buffer)

    app = FastAPI(title="DuckMind", version="0.1.0", lifespan=lifespan)
    app.state.duckmind = {
        "config": config,
        "robot": robot,
        "models": models,
        "safety": safety,
        "actions": actions,
        "reflex": reflex,
        "agent": agent,
        "mock": isinstance(robot, MockRobot),
    }

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/status")
    async def api_status() -> dict[str, Any]:
        return {
            "robot": robot.status(),
            "models": models.status(),
            "reflex": reflex.status(),
            "detection": actions.last_detection,
            "reconnect": dict(reconnect_state),
            "duckctl": duckctl.status(),
            "safety": {
                "is_moving": safety.is_moving,
                "heartbeat_fresh": safety.heartbeat_fresh(),
                "last_stop_reason": safety.last_stop_reason,
                "max_motion_seconds": config.motion.max_motion_seconds,
                "tof_brake_cm": round(config.motion.tof_brake_m * 100, 1),
            },
            "mock": isinstance(robot, MockRobot),
        }

    @app.get("/api/logs")
    async def api_logs(limit: int = 80) -> dict[str, Any]:
        return {"entries": log_buffer.recent(limit)}

    @app.post("/api/logs/clear")
    async def api_logs_clear() -> dict[str, Any]:
        log_buffer.clear()
        return {"ok": True}

    @app.post("/api/models/refresh")
    async def api_models_refresh() -> dict[str, Any]:
        return await models.refresh_status()

    @app.get("/api/camera/frame")
    async def api_camera_frame() -> Response:
        try:
            jpeg = await robot.get_camera_jpeg()
        except Exception as exc:
            raise HTTPException(status_code=503, detail=str(exc))
        return Response(content=jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/camera/stream")
    async def api_camera_stream() -> StreamingResponse:
        async def frame_generator():
            while True:
                try:
                    jpeg = await robot.get_camera_jpeg()
                    header = (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
                    )
                    yield header + jpeg + b"\r\n"
                    await asyncio.sleep(0.08)
                except asyncio.CancelledError:
                    break
                except Exception:
                    await asyncio.sleep(0.4)

        return StreamingResponse(
            frame_generator(),
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/heartbeat")
    async def api_heartbeat() -> dict[str, Any]:
        safety.record_heartbeat()
        return {"ok": True, "heartbeat_fresh": True}

    @app.post("/api/chat")
    async def api_chat(req: ChatRequest) -> dict[str, Any]:
        safety.record_heartbeat()
        try:
            return await agent.chat(req.message)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except Exception as exc:
            log.exception("Chat request failed")
            raise HTTPException(status_code=502, detail=str(exc))

    @app.post("/api/chat/reset")
    async def api_chat_reset() -> dict[str, Any]:
        agent.reset()
        return {"ok": True}

    @app.post("/api/stop")
    async def api_stop() -> dict[str, Any]:
        joystick_state["active"] = False
        res = await safety.emergency_stop("Dashboard STOP button")
        log.warning("STOP executed: %s", res)
        return res

    @app.post("/api/joystick/move")
    async def api_joystick_move(req: JoystickAxesRequest) -> dict[str, Any]:
        safety.record_heartbeat()
        st = robot.status()
        mode = st.get("control_mode")
        if mode != "walk":
            raise HTTPException(status_code=409, detail=f"Locomotion joystick requires walk mode (current: {mode})")

        # Apply official gamepad deadzone to prevent drift
        dz = config.motion.joystick_deadzone
        x = 0.0 if abs(req.x) < dz else req.x
        y = 0.0 if abs(req.y) < dz else req.y
        if x == 0.0 and y == 0.0:
            joystick_state["active"] = False
            safety.is_moving = False
            await robot.stop()
            return {"ok": True, "vx": 0.0, "vyaw": 0.0, "braked": False}

        vx = y * (config.motion.forward_speed_mps if y >= 0 else config.motion.reverse_speed_mps)
        vyaw = -x * config.motion.turn_speed_radps
        braked = False
        if vx > 0:
            nearest = center_upper_tof_min_m(robot.get_tof())
            if nearest is not None and nearest <= config.motion.tof_brake_m:
                vx = 0.0
                braked = True

        try:
            await robot.send_velocity(vx, vyaw)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))

        joystick_state["active"] = True
        joystick_state["last_at"] = time.monotonic()
        safety.is_moving = True
        return {"ok": True, "vx": round(vx, 3), "vyaw": round(vyaw, 3), "braked": braked}

    @app.post("/api/joystick/head")
    async def api_joystick_head(req: JoystickAxesRequest) -> dict[str, Any]:
        safety.record_heartbeat()
        st = robot.status()
        mode = st.get("control_mode")
        if mode not in ("walk", "sit"):
            raise HTTPException(status_code=409, detail=f"Head joystick requires walk or sit mode (current: {mode})")

        # Official padd [pad_head] expo curve + HeadDriveAxes inverted signs
        dz = config.motion.joystick_deadzone
        sx = 0.0 if abs(req.x) < dz else req.x
        sy = 0.0 if abs(req.y) < dz else req.y
        e = config.motion.head_expo
        shaped_x = (1.0 - e) * sx + e * (sx ** 3)
        shaped_y = (1.0 - e) * sy + e * (sy ** 3)
        head_yaw = round(-shaped_x * config.motion.head_yaw_max_rad, 3)
        head_pitch = round(-shaped_y * config.motion.head_pitch_max_rad, 3)
        try:
            res = await robot.set_head(0.0, head_pitch, head_yaw, 0.0)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))
        return {"ok": True, "gaze": res.get("gaze"), "head_pitch": head_pitch, "head_yaw": head_yaw}

    @app.post("/api/joystick/stop")
    async def api_joystick_stop() -> dict[str, Any]:
        joystick_state["active"] = False
        safety.is_moving = False
        try:
            await robot.stop()
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))
        return {"ok": True, "stopped": True}

    @app.post("/api/mode")
    async def api_mode(req: ModeRequest) -> dict[str, Any]:
        log.info("UI mode request: %s=%s", req.mode, req.enabled)
        try:
            if req.mode == "reflex":
                return {"ok": True, "reflex": reflex.set_enabled(req.enabled)}
            if req.mode == "padd":
                res = await robot.set_padd(req.enabled)
                log.info("padd result: %s", res)
                return res
            if req.mode == "quack":
                res = await robot.quack()
                log.info("quack result: %s", res)
                return res
            if req.mode == "chirp":
                res = await robot.chirp()
                log.info("chirp result: %s", res)
                return res
            res = await actions.set_mode(req.mode, req.enabled)
            log.info("mode %s result: %s", req.mode, res)
            return res
        except ValueError as exc:
            log.error("mode %s invalid: %s", req.mode, exc)
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            log.error("mode %s failed: %s", req.mode, exc)
            raise HTTPException(status_code=502, detail=str(exc))

    @app.post("/api/action")
    async def api_quick_action(req: QuickActionRequest) -> dict[str, Any]:
        safety.record_heartbeat()
        log.info("UI quick action: %s (duration=%s)", req.action, req.duration_seconds)
        try:
            res = await actions.execute_sequence(
                [{"action": req.action, "duration_seconds": req.duration_seconds}]
            )
            log.info("action %s result: %s", req.action, res)
            return res
        except ValueError as exc:
            log.error("action %s invalid: %s", req.action, exc)
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            log.error("action %s failed: %s", req.action, exc)
            raise HTTPException(status_code=502, detail=str(exc))

    @app.post("/api/mock/hand")
    async def api_mock_hand(req: MockHandRequest) -> dict[str, Any]:
        if not isinstance(robot, MockRobot):
            raise HTTPException(status_code=404, detail="Available in Mock mode only")
        robot.set_hand_near(req.near)
        return {"ok": True, "hand_near": req.near}

    @app.post("/api/robot/reconnect")
    async def api_robot_reconnect(req: ReconnectRequest | None = None) -> dict[str, Any]:
        if duckctl.status().get("running"):
            raise HTTPException(
                status_code=409,
                detail="Cannot reconnect while duckctl console is active; close duckctl first.",
            )
        target_ip = (req.duck_ip or "").strip() if req else ""
        if target_ip and any(ch.isspace() for ch in target_ip):
            raise HTTPException(status_code=400, detail="Invalid duck IP address.")
        reconnect_state["attempts"] = 0
        reconnect_state["next_retry_s"] = None
        reconnect_state["reconnecting"] = True
        log.info("Manual reconnect requested (duck_ip=%s)", target_ip or robot.status().get("duck_ip"))
        try:
            res = await robot.reconnect(duck_ip=target_ip or None)
            reconnect_state["last_error"] = res.get("error")
            if res.get("connected"):
                log.info("Manual reconnect succeeded (%s)", res.get("duck_ip"))
            else:
                log.warning("Manual reconnect failed: %s", res.get("error"))
            return res
        finally:
            reconnect_state["reconnecting"] = False

    @app.post("/api/duckctl/open")
    async def api_duckctl_open(req: DuckctlOpenRequest | None = None) -> dict[str, Any]:
        target_name = req.name if req and req.name else config.robot.name
        await safety.emergency_stop("Switching to duckctl native console")
        await robot.close()
        try:
            res = await duckctl.open(target_name)
            return res
        except Exception as exc:
            await robot.connect()
            raise HTTPException(status_code=502, detail=str(exc))

    @app.post("/api/duckctl/close")
    async def api_duckctl_close() -> dict[str, Any]:
        res = duckctl.close()
        await robot.connect()
        return {**res, "robot_reconnected": bool(robot.status().get("connected"))}

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    return app
