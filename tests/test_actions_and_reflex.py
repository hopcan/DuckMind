"""Tests for ActionExecutor composite gestures, native modes, and ReflexEngine."""

import pytest

from duckmind.config import MotionConfig, ReflexConfig
from duckmind.control.actions import ActionExecutor
from duckmind.control.reflex import ReflexEngine
from duckmind.control.safety import SafetyController
from duckmind.robot.mock_robot import MockRobot


async def test_composite_shake_head_and_greet():
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, MotionConfig())
    actions = ActionExecutor(robot, safety)

    res = await actions.execute_sequence([{"action": "shake_head"}, {"action": "greet"}])
    assert res["ok"] is True
    logged = [entry["action"] for entry in robot.action_log]
    assert logged[:4] == ["look_left", "look_right", "look_left", "look_center"]
    assert "quack" in logged


async def test_stand_enters_walk_policy_and_wake_enables_only():
    robot = MockRobot()
    await robot.connect()
    robot.homed = False
    robot.enabled = False
    robot.posture = "sitting"
    robot.policy = "sit"

    safety = SafetyController(robot, MotionConfig())
    actions = ActionExecutor(robot, safety)

    res_wake = await actions.execute_sequence([{"action": "wake"}])
    assert res_wake["ok"] is True
    assert robot.homed is True
    assert robot.policy == "held"

    res_stand = await actions.execute_sequence([{"action": "stand"}])
    assert res_stand["ok"] is True
    assert robot.enabled is True
    assert robot.posture == "standing"
    assert robot.policy == "walk"

    res_hold = await actions.execute_sequence([{"action": "hold"}])
    assert res_hold["ok"] is True
    assert robot.homed is True
    assert robot.enabled is False
    assert robot.policy == "held"

    res_relax = await actions.execute_sequence([{"action": "relax"}])
    assert res_relax["ok"] is True
    assert robot.homed is False
    assert robot.enabled is False
    assert robot.policy == "limp"


async def test_tof_reflex_triggers_debounces_and_rearms():
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, MotionConfig())
    reflex = ReflexEngine(robot, safety, ReflexConfig(enabled=True, trigger_m=0.22, release_m=0.30, cooldown_s=0.2))

    # Far away -> no trigger
    robot.set_hand_near(False)
    assert await reflex.poll_once() is False
    assert reflex.trigger_count == 0

    # Hand approaches (14 cm) -> fires immediately
    robot.set_hand_near(True)
    assert await reflex.poll_once() is True
    assert reflex.trigger_count == 1

    # Hand stays near -> disarmed, should not spam
    assert await reflex.poll_once() is False
    assert reflex.trigger_count == 1

    # Hand moves away (> 30 cm) -> re-arms
    robot.set_hand_near(False)
    assert await reflex.poll_once() is False
    assert reflex._armed is True


async def test_stand_auto_wakes_disabled_robot_and_relax_disables():
    robot = MockRobot()
    await robot.connect()
    robot.homed = False
    robot.enabled = False
    robot.posture = "sitting"

    safety = SafetyController(robot, MotionConfig())
    actions = ActionExecutor(robot, safety)

    res = await actions.execute_sequence([{"action": "stand"}])
    assert res["ok"] is True
    assert robot.homed is True
    assert robot.enabled is True
    assert robot.posture == "standing"

    res_relax = await actions.execute_sequence([{"action": "relax"}])
    assert res_relax["ok"] is True
    assert robot.enabled is False

