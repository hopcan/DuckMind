"""OpenAI-compatible Vision-Language Model (VLM) client."""

from __future__ import annotations

import base64
import io
from typing import Any

import httpx
from PIL import Image

from ..config import VlmConfig


def resize_jpeg(jpeg_bytes: bytes, max_side: int) -> bytes:
    """Resize a JPEG image so its longest side fits within max_side."""
    with Image.open(io.BytesIO(jpeg_bytes)) as img:
        rgb = img.convert("RGB")
        width, height = rgb.size
        longest = max(width, height)
        if longest > max_side:
            scale = max_side / float(longest)
            rgb = rgb.resize((max(1, int(width * scale)), max(1, int(height * scale))), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        rgb.save(out, format="JPEG", quality=85)
        return out.getvalue()


class VisionClient:
    """Sends robot camera frames to an OpenAI-compatible image-chat VLM."""

    def __init__(self, config: VlmConfig):
        self.config = config

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    async def inspect(self, jpeg_bytes: bytes, question: str) -> dict[str, Any]:
        if not self.config.enabled:
            raise RuntimeError("Vision model is disabled in configuration.")
        resized = resize_jpeg(jpeg_bytes, self.config.max_image_side)
        encoded = base64.b64encode(resized).decode("ascii")
        data_url = f"data:image/jpeg;base64,{encoded}"

        payload = {
            "model": self.config.model,
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
            "stream": False,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are the vision system of a small bipedal robot duck. "
                        "Answer concisely and factually based only on what is clearly visible in the camera frame."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": question},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                },
            ],
        }
        url = self.config.base_url.rstrip("/") + "/chat/completions"
        async with httpx.AsyncClient(timeout=self.config.timeout_s, trust_env=False) as client:
            resp = await client.post(url, json=payload, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()

        choices = data.get("choices") or []
        content = (choices[0].get("message") or {}).get("content") if choices else ""
        if isinstance(content, list):
            text = " ".join(part.get("text", "") for part in content if isinstance(part, dict)).strip()
        else:
            text = str(content or "").strip()
        return {"ok": True, "answer": text or "I could not make out anything clearly.", "model": self.config.model}
