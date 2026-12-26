"""OpenAI-compatible Vision-Language Model (VLM) client."""

from __future__ import annotations

import base64
import io
import logging
from typing import Any

import httpx
from PIL import Image

from ..config import VlmConfig

log = logging.getLogger(__name__)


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

    async def inspect(
        self,
        jpeg_bytes: bytes,
        question: str,
        *,
        json_mode: bool = False,
    ) -> dict[str, Any]:
        if not self.config.enabled:
            raise RuntimeError("Vision model is disabled in configuration.")
        resized = resize_jpeg(jpeg_bytes, self.config.max_image_side)
        encoded = base64.b64encode(resized).decode("ascii")
        system_prompt = (
            "You are the vision system of a small bipedal robot duck. "
            "Answer concisely and factually based only on what is clearly visible in the camera frame."
        )

        base = self.config.base_url.rstrip("/")
        is_ollama = ":11434" in base or "ollama" in base.lower()

        async with httpx.AsyncClient(timeout=self.config.timeout_s, trust_env=False) as client:
            if is_ollama:
                # Use Ollama native /api/chat so `think: false` is guaranteed to disable
                # Qwen3-VL reasoning tokens (preventing slow replies and empty JSON).
                ollama_base = base[:-3] if base.endswith("/v1") else base
                url = f"{ollama_base}/api/chat"
                payload: dict[str, Any] = {
                    "model": self.config.model,
                    "stream": False,
                    "think": False,
                    "options": {
                        "num_predict": max(self.config.max_tokens, 512 if json_mode else self.config.max_tokens),
                        "temperature": self.config.temperature,
                    },
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": question, "images": [encoded]},
                    ],
                }
                if json_mode:
                    payload["format"] = "json"
                resp = await client.post(url, json=payload, headers=self._headers())
                resp.raise_for_status()
                data = resp.json()
                msg = data.get("message") or {}
                text = str(msg.get("content") or "").strip()
                if not text:
                    thinking = str(msg.get("thinking") or "").strip()
                    log.warning(
                        "Ollama VLM returned empty content (model=%s done_reason=%s eval_count=%s thinking_len=%d)",
                        self.config.model,
                        data.get("done_reason"),
                        data.get("eval_count"),
                        len(thinking),
                    )
                    if json_mode and "{" in thinking:
                        text = thinking
            else:
                data_url = f"data:image/jpeg;base64,{encoded}"
                payload = {
                    "model": self.config.model,
                    "max_tokens": self.config.max_tokens,
                    "temperature": self.config.temperature,
                    "stream": False,
                    "chat_template_kwargs": {"enable_thinking": False},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": question},
                                {"type": "image_url", "image_url": {"url": data_url}},
                            ],
                        },
                    ],
                }
                if json_mode:
                    payload["response_format"] = {"type": "json_object"}
                url = f"{base}/chat/completions"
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
