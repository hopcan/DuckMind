"""Tests for SafetyController: duration limits, ToF brake, heartbeat watchdog, and mode mutex."""

import time
import pytest

from duckmind.config import MotionConfig
from duckmind.control.safety import SafetyController
from duckmind.robot.mock_robot import MockRobot


async def test_duration_limit_enforced():
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, MotionConfig(max_motion_seconds=5.0))
    with pytest.raises(ValueError, match="exceeds safety limit"):
        await safety.run_timed_motion("forward", 8.0)


async def test_tof_forward_brake_stops_early():
    robot = MockRobot()
    await robot.connect()
    robot.set_obstacle_distance(0.12)  # Closer than 0.20 m brake threshold
    safety = SafetyController(robot, MotionConfig(tof_brake_m=0.20))

    res = await safety.run_timed_motion("forward", 1.0)
    assert res["ok"] is False
    assert "ToF obstacle brake" in (res["stopped_early"] or "")


async def test_mode_mutex_disables_theremin_before_motion():
    robot = MockRobot()
    await robot.connect()
    await robot.set_mode("theremin", True)
    assert robot.active_modes["theremin"] is True

    safety = SafetyController(robot, MotionConfig())
    res = await safety.run_timed_motion("turn_left", 0.25)
    assert res["ok"] is True
    assert "theremin" in res["disabled_modes"]
    assert robot.active_modes["theremin"] is False


async def test_heartbeat_expiry_aborts_motion():
    robot = MockRobot()
    await robot.connect()
    safety = SafetyController(robot, MotionConfig(heartbeat_timeout_s=1.0))
    safety.record_heartbeat()
    safety.last_heartbeat = time.monotonic() - 5.0  # Simulate expired browser heartbeat

    res = await safety.run_timed_motion("forward", 1.0)
    assert res["ok"] is False
    assert "heartbeat" in (res["stopped_early"] or "").lower()


async def test_emergency_stop_disables_laser_track():
    robot = MockRobot()
    await robot.connect()
    await robot.set_mode("laser_track", True)
    safety = SafetyController(robot, MotionConfig())

    res = await safety.emergency_stop("Test stop")
    assert res["stopped"] is True
    assert "laser_track" in res["disabled_modes"]
    assert robot.active_modes["laser_track"] is False
