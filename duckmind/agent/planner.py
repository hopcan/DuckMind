"""Pure-Python OpenAI tool-calling agent loop for DuckMind."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import httpx

from ..config import DuckMindConfig, ROOT_DIR
from ..control.actions import ActionExecutor
from .tools import build_tool_schemas

log = logging.getLogger(__name__)

_TOOL_CALL_TAG_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL | re.IGNORECASE)
_XML_FUNC_RE = re.compile(r"<function=([a-zA-Z0-9_]+)>\s*(.*?)\s*</function>", re.DOTALL)
_XML_PARAM_RE = re.compile(r"<parameter=([a-zA-Z0-9_]+)>\s*(.*?)\s*</parameter>", re.DOTALL)


def _extract_fallback_tool_calls(content: str) -> list[dict[str, Any]]:
    """Fallback parser if llama-server emits raw <tool_call> XML/JSON inside content."""
    if "<tool_call>" not in content.lower():
        return []
    calls: list[dict[str, Any]] = []
    for idx, block in enumerate(_TOOL_CALL_TAG_RE.findall(content), start=1):
        block = block.strip()
        # 1) Nemotron / Qwen3 XML: <function=name><parameter=k>v</parameter></function>
        m_fn = _XML_FUNC_RE.search(block)
        if m_fn:
            fn_name = m_fn.group(1).strip()
            body = m_fn.group(2)
            args: dict[str, Any] = {}
            for pname, pval in _XML_PARAM_RE.findall(body):
                raw = pval.strip()
                try:
                    args[pname.strip()] = json.loads(raw)
                except Exception:
                    args[pname.strip()] = raw
            calls.append(
                {
                    "id": f"fallback_{idx}",
                    "type": "function",
                    "function": {"name": fn_name, "arguments": json.dumps(args, ensure_ascii=False)},
                }
            )
            continue
        # 2) Hermes / Qwen2.5 JSON inside <tool_call>...</tool_call>
        try:
            obj = json.loads(block)
            if isinstance(obj, dict) and isinstance(obj.get("name"), str):
                fn_args = obj.get("arguments", {})
                if not isinstance(fn_args, str):
                    fn_args = json.dumps(fn_args, ensure_ascii=False)
                calls.append(
                    {
                        "id": f"fallback_{idx}",
                        "type": "function",
                        "function": {"name": obj["name"], "arguments": fn_args},
                    }
                )
        except Exception:
            continue
    return calls


_ACTION_HINT_RE = re.compile(
    r"\b(walk|go\s+to|approach|move|forward|back|turn|left|right|look|see|find|search|"
    r"stand|sit|wake|hold|relax|stop|shake|nod|greet|quack|chirp|theremin|flashlight|status|battery)\b"
    r"|(走|去|靠近|前进|后退|转|看|找|站|坐|唤醒|保持|放松|停|摇头|点头|打招呼|叫|手距|补光|状态|电量)",
    re.IGNORECASE,
)


def _looks_like_action_request(text: str) -> bool:
    return bool(_ACTION_HINT_RE.search(text or ""))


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

    async def _call_llm(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        tool_choice: str = "auto",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.config.llm.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": tool_choice,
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
        if name == "approach_target":
            return await self.actions.approach_target(
                str(args["target"]),
                max_steps=int(args.get("max_steps", 10)),
            )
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
        retried_required = False
        try:
            for turn in range(self.config.agent.max_iterations):
                data = await self._call_llm(messages, tools)
                choice = (data.get("choices") or [{}])[0]
                finish_reason = choice.get("finish_reason")
                assistant_msg = choice.get("message") or {}
                tool_calls = assistant_msg.get("tool_calls") or []
                content = (assistant_msg.get("content") or "").strip()

                if not tool_calls and content:
                    fallback_calls = _extract_fallback_tool_calls(content)
                    if fallback_calls:
                        log.info("Parsed %d fallback <tool_call> block(s) from content", len(fallback_calls))
                        tool_calls = fallback_calls
                        content = ""

                log.info(
                    "LLM turn %d (history=%d): finish=%s tool_calls=%d content=%r",
                    turn + 1,
                    len(self.history),
                    finish_reason,
                    len(tool_calls),
                    content[:160],
                )

                if not tool_calls and turn == 0 and not retried_required and _looks_like_action_request(text):
                    retried_required = True
                    log.warning("Turn 1 skipped tool call for action request %r; retrying with tool_choice='required'", text)
                    try:
                        data = await self._call_llm(messages, tools, tool_choice="required")
                    except TypeError:
                        data = await self._call_llm(messages, tools)
                    choice = (data.get("choices") or [{}])[0]
                    finish_reason = choice.get("finish_reason")
                    assistant_msg = choice.get("message") or {}
                    tool_calls = assistant_msg.get("tool_calls") or []
                    content = (assistant_msg.get("content") or "").strip()
                    if not tool_calls and content:
                        fallback_calls = _extract_fallback_tool_calls(content)
                        if fallback_calls:
                            tool_calls = fallback_calls
                            content = ""
                    log.info(
                        "LLM turn 1 retry (required): finish=%s tool_calls=%d content=%r",
                        finish_reason,
                        len(tool_calls),
                        content[:160],
                    )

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
