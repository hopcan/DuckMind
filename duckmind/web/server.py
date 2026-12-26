"""FastAPI application exposing DuckMind REST API and modern Web Dashboard."""

from __future__ import annotations

from contextlib import asynccontextmanager
import asyncio
import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..agent.planner import DuckAgent
from ..config import DuckMindConfig
from ..control.actions import ActionExecutor
from ..control.reflex import ReflexEngine
from ..control.safety import SafetyController
from ..models.manager import ModelManager
from ..models.vision import VisionClient
from ..robot.base import RobotBackend
from ..robot.duckctl import DuckctlManager
from ..robot.mock_robot import MockRobot
from ..robot.physical_robot import PhysicalRobot

log = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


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

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await robot.connect()
        await models.start()
        reflex.start()
        try:
            yield
        finally:
            duckctl.close()
            await reflex.stop()
            await robot.close()
            models.stop()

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
        return await safety.emergency_stop("Dashboard STOP button")

    @app.post("/api/mode")
    async def api_mode(req: ModeRequest) -> dict[str, Any]:
        try:
            if req.mode == "reflex":
                return {"ok": True, "reflex": reflex.set_enabled(req.enabled)}
            if req.mode == "padd":
                return await robot.set_padd(req.enabled)
            if req.mode == "quack":
                return await robot.quack()
            if req.mode == "chirp":
                return await robot.chirp()
            return await actions.set_mode(req.mode, req.enabled)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    @app.post("/api/action")
    async def api_quick_action(req: QuickActionRequest) -> dict[str, Any]:
        safety.record_heartbeat()
        try:
            return await actions.execute_sequence(
                [{"action": req.action, "duration_seconds": req.duration_seconds}]
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    @app.post("/api/mock/hand")
    async def api_mock_hand(req: MockHandRequest) -> dict[str, Any]:
        if not isinstance(robot, MockRobot):
            raise HTTPException(status_code=404, detail="Available in Mock mode only")
        robot.set_hand_near(req.near)
        return {"ok": True, "hand_near": req.near}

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
