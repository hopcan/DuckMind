"""FastAPI endpoint tests against MockRobot."""

from fastapi.testclient import TestClient

from duckmind.config import DuckMindConfig
from duckmind.web.server import create_app


def _make_client() -> TestClient:
    cfg = DuckMindConfig()
    cfg.llm.auto_start = False
    cfg.vlm.auto_start = False
    app = create_app(config=cfg, mock=True)
    return TestClient(app)


def test_dashboard_and_status_endpoints():
    with _make_client() as client:
        r_home = client.get("/")
        assert r_home.status_code == 200
        assert "DuckMind" in r_home.text

        r_status = client.get("/api/status")
        assert r_status.status_code == 200
        body = r_status.json()
        assert body["mock"] is True
        assert body["robot"]["connected"] is True
        assert len(body["robot"]["tof"]["zones"]) == 64


def test_camera_frame_returns_jpeg():
    with _make_client() as client:
        r = client.get("/api/camera/frame")
        assert r.status_code == 200
        assert r.headers["content-type"] == "image/jpeg"
        assert r.content[:2] == b"\xff\xd8"


def test_mode_toggles_and_stop():
    with _make_client() as client:
        r = client.post("/api/mode", json={"mode": "theremin", "enabled": True})
        assert r.status_code == 200
        assert r.json()["enabled"] is True

        r_stop = client.post("/api/stop")
        assert r_stop.status_code == 200
        assert r_stop.json()["stopped"] is True
        assert "theremin" in r_stop.json()["disabled_modes"]


def test_mock_hand_and_reflex_toggle():
    with _make_client() as client:
        assert client.post("/api/mode", json={"mode": "reflex", "enabled": True}).status_code == 200
        assert client.post("/api/mock/hand", json={"near": True}).status_code == 200
        st = client.get("/api/status").json()
        assert st["robot"]["hand_near"] is True
        assert st["reflex"]["enabled"] is True


def test_duckctl_open_pauses_robot_and_close_reconnects():
    with _make_client() as client:
        r_open = client.post("/api/duckctl/open", json={})
        assert r_open.status_code == 200
        body = r_open.json()
        assert body["running"] is True
        assert body["url"].startswith("http://127.0.0.1:")

        # Robot WebRTC is paused while duckctl owns the duck
        st_open = client.get("/api/status").json()
        assert st_open["robot"]["connected"] is False
        assert st_open["duckctl"]["running"] is True

        r_close = client.post("/api/duckctl/close", json={})
        assert r_close.status_code == 200
        assert r_close.json()["running"] is False
        assert r_close.json()["robot_reconnected"] is True

        st_closed = client.get("/api/status").json()
        assert st_closed["robot"]["connected"] is True


def test_live_logs_endpoint_and_clear():
    with _make_client() as client:
        client.post("/api/action", json={"action": "chirp"})
        r_logs = client.get("/api/logs?limit=20")
        assert r_logs.status_code == 200
        entries = r_logs.json()["entries"]
        assert any("chirp" in e["message"] for e in entries)

        assert client.post("/api/logs/clear").status_code == 200
        assert client.get("/api/logs").json()["entries"] == []


def test_control_mode_transitions():
    with _make_client() as client:
        assert client.get("/api/status").json()["robot"]["control_mode"] == "walk"

        assert client.post("/api/action", json={"action": "sit"}).status_code == 200
        assert client.get("/api/status").json()["robot"]["control_mode"] == "sit"

        assert client.post("/api/action", json={"action": "hold"}).status_code == 200
        assert client.get("/api/status").json()["robot"]["control_mode"] == "held"

        assert client.post("/api/action", json={"action": "relax"}).status_code == 200
        assert client.get("/api/status").json()["robot"]["control_mode"] == "limp"

        assert client.post("/api/action", json={"action": "stand"}).status_code == 200
        assert client.get("/api/status").json()["robot"]["control_mode"] == "walk"


def test_joystick_endpoints_respect_control_mode():
    with _make_client() as client:
        # In walk mode: official gamepad speeds (vx_max=0.4, vyaw_max=1.0) and robot.head (2.5 rad, expo=0.6)
        r_move = client.post("/api/joystick/move", json={"x": -0.5, "y": 1.0})
        assert r_move.status_code == 200
        assert r_move.json()["vx"] == 0.4
        assert r_move.json()["vyaw"] == 0.5

        r_head = client.post("/api/joystick/head", json={"x": 1.0, "y": 0.0})
        assert r_head.status_code == 200
        assert r_head.json()["gaze"] == "right"
        assert r_head.json()["head_yaw"] == -2.5
        assert r_head.json()["head_pitch"] == 0.0

        r_up = client.post("/api/joystick/head", json={"x": 0.0, "y": 1.0})
        assert r_up.status_code == 200
        assert r_up.json()["gaze"] == "up"
        assert r_up.json()["head_pitch"] == -2.5

        assert client.post("/api/joystick/stop").status_code == 200

        # In sit mode: move is blocked (409), head still works
        assert client.post("/api/action", json={"action": "sit"}).status_code == 200
        assert client.post("/api/joystick/move", json={"x": 0.0, "y": 1.0}).status_code == 409
        assert client.post("/api/joystick/head", json={"x": -0.9, "y": 0.0}).status_code == 200

        # In held mode: both move and head are blocked (409)
        assert client.post("/api/action", json={"action": "hold"}).status_code == 200
        assert client.post("/api/joystick/move", json={"x": 0.0, "y": 1.0}).status_code == 409
        assert client.post("/api/joystick/head", json={"x": 0.0, "y": 0.5}).status_code == 409


def test_robot_reconnect_endpoint_and_duckctl_guard():
    with _make_client() as client:
        st = client.get("/api/status").json()
        assert "reconnect" in st
        assert st["reconnect"]["reconnecting"] is False

        r = client.post("/api/robot/reconnect", json={})
        assert r.status_code == 200
        assert r.json()["connected"] is True

        # Blocked while duckctl owns the duck
        assert client.post("/api/duckctl/open", json={}).status_code == 200
        assert client.post("/api/robot/reconnect", json={}).status_code == 409

        # Works again after closing duckctl
        assert client.post("/api/duckctl/close", json={}).status_code == 200
        assert client.post("/api/robot/reconnect", json={}).status_code == 200




