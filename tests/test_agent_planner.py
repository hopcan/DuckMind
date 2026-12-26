"""Tests for DuckAgent OpenAI tool-calling loop with mocked LLM and VLM."""

from __future__ import annotations

import json
import pytest

from duckmind.agent.planner import DuckAgent
from duckmind.config import DuckMindConfig
from duckmind.control.actions import ActionExecutor
from duckmind.control.safety import SafetyController
from duckmind.robot.mock_robot import MockRobot


class StubVision:
    async def inspect(self, jpeg_bytes: bytes, question: str):
        assert len(jpeg_bytes) > 100
        return {"ok": True, "answer": "There is a blue ball and a red cone.", "model": "stub-vlm"}


async def test_agent_executes_tool_call_and_replies():
    cfg = DuckMindConfig()
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, cfg.motion)
    actions = ActionExecutor(robot, safety, vision=StubVision())  # type: ignore[arg-type]
    agent = DuckAgent(cfg, actions)

    responses = [
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "robot_mode",
                                    "arguments": json.dumps({"mode": "theremin", "enabled": True}),
                                },
                            }
                        ],
                    }
                }
            ]
        },
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "Theremin mode is now on! Wave your hand in front of my beak.",
                    }
                }
            ]
        },
    ]

    async def fake_call_llm(messages, tools):
        return responses.pop(0)

    agent._call_llm = fake_call_llm  # type: ignore[method-assign]
    result = await agent.chat("Turn on theremin mode")

    assert result["ok"] is True
    assert robot.active_modes["theremin"] is True
    assert len(result["tool_events"]) == 1
    assert result["tool_events"][0]["name"] == "robot_mode"
    assert "Theremin" in result["reply"]


async def test_agent_inspect_scene_uses_vlm():
    cfg = DuckMindConfig()
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, cfg.motion)
    actions = ActionExecutor(robot, safety, vision=StubVision())  # type: ignore[arg-type]
    agent = DuckAgent(cfg, actions)

    responses = [
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_v",
                                "type": "function",
                                "function": {
                                    "name": "inspect_scene",
                                    "arguments": json.dumps({"question": "What is ahead?"}),
                                },
                            }
                        ],
                    }
                }
            ]
        },
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "I see a blue ball and a red cone ahead!",
                    }
                }
            ]
        },
    ]

    async def fake_call_llm(messages, tools):
        return responses.pop(0)

    agent._call_llm = fake_call_llm  # type: ignore[method-assign]
    result = await agent.chat("What do you see?")

    assert result["ok"] is True
    assert result["tool_events"][0]["name"] == "inspect_scene"
    assert "blue ball" in result["reply"]


async def test_agent_parses_fallback_xml_tool_call():
    cfg = DuckMindConfig()
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, cfg.motion)
    actions = ActionExecutor(robot, safety, vision=StubVision())  # type: ignore[arg-type]
    agent = DuckAgent(cfg, actions)

    xml_reply = (
        "<tool_call>\n"
        "<function=robot_sequence>\n"
        "<parameter=actions>\n"
        '[{"action": "forward", "duration_seconds": 0.3}]\n'
        "</parameter>\n"
        "</function>\n"
        "</tool_call>"
    )
    responses = [
        {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": xml_reply}}]},
        {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "Walked forward!"}}]},
    ]

    async def fake_call_llm(messages, tools):
        return responses.pop(0)

    agent._call_llm = fake_call_llm  # type: ignore[method-assign]
    result = await agent.chat("walk forward for 2s")

    assert result["ok"] is True
    assert len(result["tool_events"]) == 1
    assert result["tool_events"][0]["name"] == "robot_sequence"
    assert result["tool_events"][0]["ok"] is True
    assert "Walked forward" in result["reply"]


async def test_approach_target_visual_servo_aligns_and_arrives():
    cfg = DuckMindConfig()
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, cfg.motion)

    class SequenceVision:
        def __init__(self):
            # Pixel-space 640x360 boxes: left -> center (far) -> bottom border + large height (arrived)
            self.replies = [
                '{"visible": true, "bbox_2d": [64, 150, 144, 210], "note": "ball on left"}',
                '{"visible": true, "bbox_2d": [288, 160, 352, 220], "note": "ball centered"}',
                '{"visible": true, "bbox_2d": [260, 260, 380, 345], "note": "ball at bottom"}',
            ]

        async def inspect(self, jpeg_bytes: bytes, question: str):
            return {"ok": True, "answer": self.replies.pop(0), "model": "stub-vlm"}

    actions = ActionExecutor(robot, safety, vision=SequenceVision())  # type: ignore[arg-type]
    res = await actions.approach_target("ball", max_steps=5)

    assert res["arrived"] is True
    assert res["steps_taken"] == 3
    assert res["trace"][0]["moves"][0].startswith("turn_left(")
    assert res["trace"][1]["moves"][0].startswith("forward(")
    assert res["trace"][2]["moves"] == []
    assert actions.last_detection is not None
    assert actions.last_detection["arrived"] is True
    assert actions.last_detection["bbox"] is not None


async def test_approach_target_reverses_turn_when_overshot():
    cfg = DuckMindConfig()
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, cfg.motion)

    class OvershootVision:
        def __init__(self):
            # Near & far right -> pure turn_right -> not visible -> reverse turn_left(1.2s) -> arrived
            self.replies = [
                '{"visible": true, "bbox_2d": [0.75, 0.55, 0.95, 0.80], "note": "on right"}',
                '{"visible": false, "bbox_2d": null, "note": "overshot right"}',
                '{"visible": true, "bbox_2d": [0.35, 0.72, 0.65, 0.96], "note": "found back"}',
            ]

        async def inspect(self, jpeg_bytes: bytes, question: str):
            return {"ok": True, "answer": self.replies.pop(0), "model": "stub-vlm"}

    actions = ActionExecutor(robot, safety, vision=OvershootVision())  # type: ignore[arg-type]
    res = await actions.approach_target("orange ball", max_steps=5)

    assert res["arrived"] is True
    assert res["trace"][0]["moves"][0].startswith("turn_right(")
    assert res["trace"][1]["moves"][0].startswith("turn_left(")
    assert res["trace"][2]["moves"] == []


async def test_approach_target_stops_at_bottom_border_or_under_beak():
    cfg = DuckMindConfig()
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, cfg.motion)

    # Small box touching bottom (h=0.06 < 0.14) must NOT trigger arrival early!
    class SmallBottomFalsePositiveVision:
        def __init__(self):
            self.replies = [
                '{"visible": true, "bbox_2d": [0.46, 0.88, 0.54, 0.94], "note": "tiny speck"}',
                '{"visible": true, "bbox_2d": [0.36, 0.74, 0.64, 0.96], "note": "actually close"}',
            ]

        async def inspect(self, jpeg_bytes: bytes, question: str):
            return {"ok": True, "answer": self.replies.pop(0), "model": "stub-vlm"}

    actions = ActionExecutor(robot, safety, vision=SmallBottomFalsePositiveVision())  # type: ignore[arg-type]
    res = await actions.approach_target("orange ball", max_steps=5)
    assert res["arrived"] is True
    assert res["steps_taken"] == 2
    assert res["trace"][0]["moves"][0].startswith("forward(")
    assert res["trace"][1]["moves"] == []

    # Near + forward step -> disappears under camera => arrived
    class UnderBeakVision:
        def __init__(self):
            self.replies = [
                '{"visible": true, "bbox_2d": [0.38, 0.68, 0.62, 0.90], "note": "close"}',
                '{"visible": false, "bbox_2d": null, "note": "below frame"}',
            ]

        async def inspect(self, jpeg_bytes: bytes, question: str):
            return {"ok": True, "answer": self.replies.pop(0), "model": "stub-vlm"}

    actions2 = ActionExecutor(robot, safety, vision=UnderBeakVision())  # type: ignore[arg-type]
    res2 = await actions2.approach_target("orange ball", max_steps=5)
    assert res2["arrived"] is True
    assert res2["steps_taken"] == 2
    assert res2["trace"][1]["moves"] == []


async def test_agent_retries_with_required_tool_choice_when_skipped():
    cfg = DuckMindConfig()
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, cfg.motion)
    actions = ActionExecutor(robot, safety, vision=StubVision())  # type: ignore[arg-type]
    agent = DuckAgent(cfg, actions)

    choices_seen: list[str] = []
    responses = [
        {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": "I reached the maximum steps and am not right next to the orange ball yet.",
                    },
                }
            ]
        },
        {
            "choices": [
                {
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_r1",
                                "type": "function",
                                "function": {"name": "robot_status", "arguments": "{}"},
                            }
                        ],
                    },
                }
            ]
        },
        {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": "Checked status!"},
                }
            ]
        },
    ]

    async def fake_call_llm(messages, tools, tool_choice="auto"):
        choices_seen.append(tool_choice)
        return responses.pop(0)

    agent._call_llm = fake_call_llm  # type: ignore[method-assign]
    result = await agent.chat("walk to the orange ball")

    assert choices_seen == ["auto", "required", "auto"]
    assert len(result["tool_events"]) == 1
    assert result["tool_events"][0]["name"] == "robot_status"
