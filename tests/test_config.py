"""Tests for DuckMind configuration loading and validation."""

import json
import pytest

from duckmind.config import DuckMindConfig, MotionConfig, load_config


def test_default_config_loads():
    cfg = load_config()
    assert cfg.llm.model == "nemotron-e4b"
    assert cfg.vlm.model == "qwen2.5vl:7b"
    assert cfg.motion.forward_speed_mps == 0.25
    assert cfg.motion.reverse_speed_mps == 0.25
    assert cfg.motion.turn_speed_radps == 0.6


def test_motion_default_cannot_exceed_max():
    with pytest.raises(ValueError, match="default_motion_seconds"):
        MotionConfig(default_motion_seconds=6.0, max_motion_seconds=5.0)


def test_env_overrides(monkeypatch, tmp_path):
    cfg_file = tmp_path / "custom.json"
    cfg_file.write_text(json.dumps(DuckMindConfig().model_dump()), encoding="utf-8")
    monkeypatch.setenv("DUCKMIND_LLM_MODEL", "custom-llm")
    monkeypatch.setenv("DUCKMIND_VLM_MODEL", "custom-vlm")
    monkeypatch.setenv("DUCKMIND_SERIAL", "abc123")
    cfg = load_config(cfg_file)
    assert cfg.llm.model == "custom-llm"
    assert cfg.vlm.model == "custom-vlm"
    assert cfg.robot.serial == "abc123"
