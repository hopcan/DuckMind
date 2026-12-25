"""Lightweight OpenAI-compatible tool-calling agent for DuckMind."""

from .planner import DuckAgent
from .tools import build_tool_schemas

__all__ = ["DuckAgent", "build_tool_schemas"]
