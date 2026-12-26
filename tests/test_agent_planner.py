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
            self.replies = [
                '{"visible": true, "horizontal": "left", "distance": "far", "note": "ball on left"}',
                '{"visible": true, "horizontal": "center", "distance": "near", "note": "ball centered"}',
                '{"visible": true, "horizontal": "center", "distance": "arrived", "note": "right in front"}',
            ]

        async def inspect(self, jpeg_bytes: bytes, question: str):
            return {"ok": True, "answer": self.replies.pop(0), "model": "stub-vlm"}

    actions = ActionExecutor(robot, safety, vision=SequenceVision())  # type: ignore[arg-type]
    res = await actions.approach_target("ball", max_steps=5)

    assert res["arrived"] is True
    assert res["steps_taken"] == 3
    assert res["trace"][0]["moves"] == ["arc_left(1.2s)"]
    assert res["trace"][1]["moves"] == ["forward(0.7s)"]
    assert res["trace"][2]["moves"] == []


async def test_approach_target_reverses_turn_when_overshot():
    cfg = DuckMindConfig()
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, cfg.motion)

    class OvershootVision:
        def __init__(self):
            self.replies = [
                '{"visible": true, "horizontal": "right", "distance": "near", "note": "on right"}',
                '{"visible": false, "horizontal": "none", "distance": "none", "note": "overshot right"}',
                '{"visible": true, "horizontal": "center", "distance": "arrived", "note": "found back"}',
            ]

        async def inspect(self, jpeg_bytes: bytes, question: str):
            return {"ok": True, "answer": self.replies.pop(0), "model": "stub-vlm"}

    actions = ActionExecutor(robot, safety, vision=OvershootVision())  # type: ignore[arg-type]
    res = await actions.approach_target("orange ball", max_steps=5)

    assert res["arrived"] is True
    assert res["trace"][0]["moves"] == ["turn_right(1.2s)"]
    assert res["trace"][1]["moves"] == ["turn_left(1.2s)"]
    assert res["trace"][2]["moves"] == []


async def test_approach_target_stops_at_bottom_border_or_under_beak():
    cfg = DuckMindConfig()
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, cfg.motion)

    class BottomBorderVision:
        async def inspect(self, jpeg_bytes: bytes, question: str):
            return {
                "ok": True,
                "answer": '{"visible": true, "horizontal": "center", "distance": "near", "at_bottom": true, "note": "touching bottom edge"}',
                "model": "stub-vlm",
            }

    actions = ActionExecutor(robot, safety, vision=BottomBorderVision())  # type: ignore[arg-type]
    res = await actions.approach_target("orange ball", max_steps=5)
    assert res["arrived"] is True
    assert res["steps_taken"] == 1
    assert res["trace"][0]["moves"] == []

    class UnderBeakVision:
        def __init__(self):
            self.replies = [
                '{"visible": true, "horizontal": "center", "distance": "near", "at_bottom": false, "note": "close"}',
                '{"visible": false, "horizontal": "none", "distance": "none", "at_bottom": false, "note": "below frame"}',
            ]

        async def inspect(self, jpeg_bytes: bytes, question: str):
            return {"ok": True, "answer": self.replies.pop(0), "model": "stub-vlm"}

    actions2 = ActionExecutor(robot, safety, vision=UnderBeakVision())  # type: ignore[arg-type]
    res2 = await actions2.approach_target("orange ball", max_steps=5)
    assert res2["arrived"] is True
    assert res2["steps_taken"] == 2
    assert res2["trace"][1]["moves"] == []

    class FarBottomFalsePositiveVision:
        def __init__(self):
            self.replies = [
                '{"visible": true, "horizontal": "center", "distance": "far", "at_bottom": true, "note": "floor below"}',
                '{"visible": true, "horizontal": "center", "distance": "arrived", "at_bottom": true, "note": "actually close"}',
            ]

        async def inspect(self, jpeg_bytes: bytes, question: str):
            return {"ok": True, "answer": self.replies.pop(0), "model": "stub-vlm"}

    actions3 = ActionExecutor(robot, safety, vision=FarBottomFalsePositiveVision())  # type: ignore[arg-type]
    res3 = await actions3.approach_target("orange ball", max_steps=5)
    assert res3["arrived"] is True
    assert res3["steps_taken"] == 2
    assert res3["trace"][0]["moves"] == ["forward(1.25s)"]
