"""Configuration models and loader for DuckMind."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = ROOT_DIR / "config" / "duckmind.json"


class LlmConfig(BaseModel):
    base_url: str = "http://127.0.0.1:18080/v1"
    model: str = "nemotron-e4b"
    api_key_env: str | None = None
    context: int = Field(default=65536, ge=2048)
    max_tokens: int = Field(default=512, ge=32, le=4096)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    top_p: float = Field(default=0.95, ge=0.0, le=1.0)
    thinking: bool = False
    timeout_s: float = Field(default=90.0, gt=0)
    auto_start: bool = True
    command: list[str] = Field(default_factory=list)
    model_dir: str = "data/runtime/models"
    startup_timeout_s: int = Field(default=180, ge=10)

    def resolved_command(self) -> list[str]:
        raw_dir = Path(os.environ.get("DUCKMIND_MODEL_DIR", self.model_dir)).expanduser()
        model_dir = str(raw_dir if raw_dir.is_absolute() else (ROOT_DIR / raw_dir))
        return [
            part.format(
                model_dir=model_dir,
                model=self.model,
                context=self.context,
                root=str(ROOT_DIR),
            )
            for part in self.command
        ]

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.api_key_env) if self.api_key_env else None


class VlmConfig(BaseModel):
    enabled: bool = True
    base_url: str = "http://127.0.0.1:11434/v1"
    model: str = "qwen2.5vl:32b"
    api_key_env: str | None = None
    max_tokens: int = Field(default=256, ge=32, le=2048)
    max_image_side: int = Field(default=768, ge=128, le=2048)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    timeout_s: float = Field(default=120.0, gt=0)
    auto_start: bool = False

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.api_key_env) if self.api_key_env else None


class MotionConfig(BaseModel):
    forward_speed_mps: float = Field(default=0.4, gt=0, le=0.6)
    reverse_speed_mps: float = Field(default=0.3, gt=0, le=0.6)
    turn_speed_radps: float = Field(default=1.0, gt=0, le=1.5)
    head_pitch_max_rad: float = Field(default=2.5, gt=0, le=3.15)
    head_yaw_max_rad: float = Field(default=2.5, gt=0, le=3.15)
    head_expo: float = Field(default=0.6, ge=0.0, le=1.0)
    joystick_deadzone: float = Field(default=0.1, ge=0.0, lt=0.5)
    default_motion_seconds: float = Field(default=1.5, gt=0)
    max_motion_seconds: float = Field(default=5.0, gt=0, le=15.0)
    tof_brake_m: float = Field(default=0.20, ge=0.05, le=1.0)
    heartbeat_timeout_s: float = Field(default=3.5, ge=1.0, le=30.0)

    @model_validator(mode="after")
    def check_default_le_max(self) -> "MotionConfig":
        if self.default_motion_seconds > self.max_motion_seconds:
            raise ValueError("default_motion_seconds cannot exceed max_motion_seconds")
        return self


class ReflexConfig(BaseModel):
    enabled: bool = False
    trigger_m: float = Field(default=0.22, gt=0.03, le=1.0)
    release_m: float = Field(default=0.30, gt=0.05, le=1.5)
    cooldown_s: float = Field(default=1.5, ge=0.2, le=30.0)
    poll_interval_s: float = Field(default=0.15, ge=0.05, le=2.0)
    action: Literal["chirp", "quack"] = "chirp"


class RobotConfig(BaseModel):
    name: str = "duck-86c4"
    serial: str = "0eb8f53ce2224176"
    ssh_user: str = "microduck"
    remote_web_port: int = Field(default=8080, ge=1, le=65535)
    remote_signal_port: int = Field(default=8443, ge=1, le=65535)
    state_hz: int = Field(default=10, ge=1, le=50)
    hotspot_ssid: str = "ThorDuck"
    hotspot_pass: str = "12345678"
    hotspot_ip: str = "10.42.0.1"


class AgentConfig(BaseModel):
    max_iterations: int = Field(default=6, ge=1, le=12)
    history_max_turns: int = Field(default=8, ge=1, le=30)


class DuckMindConfig(BaseModel):
    llm: LlmConfig = Field(default_factory=LlmConfig)
    vlm: VlmConfig = Field(default_factory=VlmConfig)
    motion: MotionConfig = Field(default_factory=MotionConfig)
    reflex: ReflexConfig = Field(default_factory=ReflexConfig)
    robot: RobotConfig = Field(default_factory=RobotConfig)
    agent: AgentConfig = Field(default_factory=AgentConfig)


def load_config(path: str | Path | None = None) -> DuckMindConfig:
    cfg_path = Path(path or os.environ.get("DUCKMIND_CONFIG", DEFAULT_CONFIG_PATH))
    data = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}
    cfg = DuckMindConfig.model_validate(data)

    # Lightweight env overrides
    if os.environ.get("DUCKMIND_LLM_URL"):
        cfg.llm.base_url = os.environ["DUCKMIND_LLM_URL"]
    if os.environ.get("DUCKMIND_LLM_MODEL"):
        cfg.llm.model = os.environ["DUCKMIND_LLM_MODEL"]
    if os.environ.get("DUCKMIND_VLM_URL"):
        cfg.vlm.base_url = os.environ["DUCKMIND_VLM_URL"]
    if os.environ.get("DUCKMIND_VLM_MODEL"):
        cfg.vlm.model = os.environ["DUCKMIND_VLM_MODEL"]
    if os.environ.get("DUCKMIND_SERIAL"):
        cfg.robot.serial = os.environ["DUCKMIND_SERIAL"]
    if os.environ.get("DUCKMIND_NAME"):
        cfg.robot.name = os.environ["DUCKMIND_NAME"]
    return cfg
