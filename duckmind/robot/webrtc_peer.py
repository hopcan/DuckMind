"""Playwright headless Chromium WebRTC client for Microduck mediad."""

from __future__ import annotations

import asyncio
import base64
import logging
from pathlib import Path
import time
from typing import Any

log = logging.getLogger(__name__)
PEER_JS = (Path(__file__).resolve().parent / "peer.js").read_text(encoding="utf-8")


def decode_tof_frame(frame: dict[str, Any]) -> dict[str, Any]:
    """Decode Microduck 8x8 ToF frame into normalized zone objects."""
    if not isinstance(frame, dict) or frame.get("rows") != 8 or frame.get("cols") != 8:
        return {"available": False, "zones": []}
    distances = frame.get("distance_mm") or []
    statuses = frame.get("status") or []
    if len(distances) != 64 or len(statuses) != 64:
        return {"available": False, "zones": []}
    zones = []
    for dist, status in zip(distances, statuses):
        valid = status in (5, 9) and isinstance(dist, int) and dist > 0
        zones.append(
            {
                "kind": "range" if valid else ("no_target" if status == 255 else "unusable"),
                "status": status,
                "distance_m": round(dist / 1000.0, 4) if valid else None,
            }
        )
    valid_ranges = [z["distance_m"] for z in zones if z["distance_m"] is not None]
    return {
        "available": True,
        "rows": 8,
        "cols": 8,
        "seq": frame.get("seq", 0),
        "zones": zones,
        "nearest_m": min(valid_ranges) if valid_ranges else None,
        "updated_at": time.monotonic(),
    }


class WebRtcPeer:
    """Async wrapper around a headless Chromium page connected to mediad via WebRTC."""

    def __init__(self, host: str, web_port: int, signal_port: int, serial: str, state_hz: int = 10):
        self.host = host
        self.web_port = web_port
        self.signal_port = signal_port
        self.serial = serial
        self.state_hz = state_hz

        self._pw = None
        self._browser = None
        self._page = None
        self.connected = False
        self.last_error: str | None = None
        self.identity: dict[str, Any] = {}
        self.state: dict[str, Any] = {}
        self.state_at: float = 0.0
        self.health: dict[str, Any] = {}
        self.policies: dict[str, Any] = {}
        self.tof: dict[str, Any] = {"available": False, "zones": [], "nearest_m": None}
        self._channel_ready = asyncio.Event()

    async def start(self) -> None:
        from playwright.async_api import async_playwright

        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--autoplay-policy=no-user-gesture-required"],
        )
        context = await self._browser.new_context()
        self._page = await context.new_page()
        self._page.on("pageerror", lambda e: log.warning("Peer JS error: %s", e))

        await self._page.expose_function("__duckPeerEmit", self._on_event)
        origin = f"http://{self.host}:{self.web_port}/"
        await self._page.goto(origin, wait_until="domcontentloaded", timeout=8000)
        await self._page.set_content("<!doctype html><title>DuckMind Peer</title>")

        await self._page.evaluate(
            PEER_JS,
            {
                "host": self.host,
                "serial": self.serial,
                "signal_port": self.signal_port,
                "state_hz": self.state_hz,
                "frame_max_side": 768,
            },
        )
        try:
            await asyncio.wait_for(self._channel_ready.wait(), timeout=12.0)
            log.info("WebRTC control channel open for %s", self.identity.get("name") or self.serial)
        except asyncio.TimeoutError:
            self.last_error = "Timed out waiting for WebRTC control channel"
            log.warning(self.last_error)

    async def _on_event(self, event: dict[str, Any]) -> None:
        kind = event.get("kind")
        if kind == "identity":
            self.identity = event.get("meta") or {}
        elif kind == "channel_open":
            self.connected = True
            self.last_error = None
            self._channel_ready.set()
        elif kind == "telemetry":
            self.state = event.get("state") or {}
            self.state_at = time.monotonic()
            self.connected = True
        elif kind == "health":
            self.health = event.get("health") or {}
            self.policies = event.get("policies") or {}
        elif kind == "tof_frame":
            self.tof = decode_tof_frame(event.get("frame") or {})
        elif kind == "disconnected":
            self.connected = False
            self.last_error = event.get("error") or "Disconnected"
            log.warning("WebRTC peer disconnected: %s", self.last_error)
        elif kind == "warn":
            log.warning("WebRTC peer warning: %s", event.get("error"))

    async def rpc(self, method: str, params: dict[str, Any] | None = None, timeout_ms: int = 3000) -> Any:
        if not self._page or not self.connected:
            raise RuntimeError(self.last_error or "Robot WebRTC channel is not connected")
        return await self._page.evaluate(
            "([m, p, t]) => window.__duckPeer.rpc(m, p, t)",
            [method, params or {}, timeout_ms],
        )

    async def capture_jpeg(self) -> bytes:
        if not self._page or not self.connected:
            raise RuntimeError("Camera unavailable: WebRTC peer is not connected")
        b64 = await self._page.evaluate("() => window.__duckPeer.captureFrame()")
        if not b64:
            raise RuntimeError("No camera video frame available yet")
        return base64.b64decode(b64)

    async def close(self) -> None:
        self.connected = False
        if self._page:
            try:
                await self._page.evaluate("() => window.__duckPeer && window.__duckPeer.close()")
            except Exception:
                pass
        if self._browser:
            try:
                await self._browser.close()
            except Exception:
                pass
        if self._pw:
            try:
                await self._pw.stop()
            except Exception:
                pass
        self._page = self._browser = self._pw = None
