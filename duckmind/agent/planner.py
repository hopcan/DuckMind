"""Pure-Python OpenAI tool-calling agent loop for DuckMind."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import httpx

from ..config import DuckMindConfig, ROOT_DIR
from ..control.actions import ActionExecutor
from .tools import build_tool_schemas

log = logging.getLogger(__name__)


class DuckAgent:
    """Orchestrates LLM tool selection, supervised execution, and VLM observations."""

    def __init__(self, config: DuckMindConfig, actions: ActionExecutor):
        self.config = config
        self.actions = actions
        self.history: list[dict[str, Any]] = []
        self._busy = False

    def _system_prompt(self) -> str:
        soul_path = ROOT_DIR / "SOUL.md"
        if soul_path.is_file():
            return soul_path.read_text(encoding="utf-8").strip()
        return "You are DuckMind, a helpful MicroDuck robot. Use tools for all robot actions and camera observations."

    def reset(self) -> None:
        self.history.clear()

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.llm.api_key:
            headers["Authorization"] = f"Bearer {self.config.llm.api_key}"
        return headers

    async def _call_llm(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.config.llm.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "parallel_tool_calls": False,
            "max_tokens": self.config.llm.max_tokens,
            "temperature": self.config.llm.temperature,
            "top_p": self.config.llm.top_p,
            "stream": False,
            "chat_template_kwargs": {"enable_thinking": self.config.llm.thinking},
        }
        url = self.config.llm.base_url.rstrip("/") + "/chat/completions"
        async with httpx.AsyncClient(timeout=self.config.llm.timeout_s, trust_env=False) as client:
            resp = await client.post(url, json=payload, headers=self._headers())
            resp.raise_for_status()
            return resp.json()

    async def _dispatch_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "robot_status":
            return await self.actions.get_status()
        if name == "robot_sequence":
            return await self.actions.execute_sequence(args.get("actions") or [])
        if name == "robot_mode":
            return await self.actions.set_mode(args["mode"], bool(args["enabled"]))
        if name == "inspect_scene":
            return await self.actions.inspect_scene(str(args["question"]))
        if name == "look_around":
            return await self.actions.look_around()
        if name == "search_scene":
            return await self.actions.search_scene(str(args["target"]))
        raise ValueError(f"Unknown tool: {name!r}")

    async def chat(self, user_message: str) -> dict[str, Any]:
        text = user_message.strip()
        if not text:
            raise ValueError("Message cannot be empty.")
        if self._busy:
            raise RuntimeError("Agent is currently processing another request.")

        self._busy = True
        started = time.monotonic()
        tool_events: list[dict[str, Any]] = []
        tools = build_tool_schemas(
            vision_enabled=self.config.vlm.enabled and self.actions.vision is not None,
            max_motion_seconds=self.config.motion.max_motion_seconds,
        )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self._system_prompt()},
            *self.history,
            {"role": "user", "content": text},
        ]

        final_reply = ""
        try:
            for _ in range(self.config.agent.max_iterations):
                data = await self._call_llm(messages, tools)
                choice = (data.get("choices") or [{}])[0]
                assistant_msg = choice.get("message") or {}
                tool_calls = assistant_msg.get("tool_calls") or []
                content = (assistant_msg.get("content") or "").strip()

                if not tool_calls:
                    final_reply = content or "Done!"
                    messages.append({"role": "assistant", "content": final_reply})
                    break

                messages.append(
                    {
                        "role": "assistant",
                        "content": content or None,
                        "tool_calls": tool_calls,
                    }
                )

                for call in tool_calls:
                    fn = call.get("function") or {}
                    name = fn.get("name", "")
                    raw_args = fn.get("arguments", "{}")
                    t0 = time.monotonic()
                    try:
                        parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                        result = await self._dispatch_tool(name, parsed_args)
                        ok = bool(result.get("ok", True))
                    except Exception as exc:
                        parsed_args = raw_args
                        result = {"ok": False, "error": str(exc)}
                        ok = False

                    elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
                    tool_events.append(
                        {
                            "name": name,
                            "arguments": parsed_args,
                            "ok": ok,
                            "duration_ms": elapsed_ms,
                            "result": result,
                        }
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.get("id", name),
                            "name": name,
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )
            else:
                final_reply = "I finished the requested steps."

            # Save compact user + assistant turn to bounded history
            self.history.append({"role": "user", "content": text})
            self.history.append({"role": "assistant", "content": final_reply})
            max_msgs = self.config.agent.history_max_turns * 2
            if len(self.history) > max_msgs:
                self.history = self.history[-max_msgs:]

            return {
                "ok": True,
                "reply": final_reply,
                "tool_events": tool_events,
                "elapsed_s": round(time.monotonic() - started, 2),
            }
        finally:
            self._busy = False
