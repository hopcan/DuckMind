"""OpenAI tool schemas for DuckMind planner (Nemotron-3.5-Bolt-E4B)."""

from __future__ import annotations

from typing import Any


def build_tool_schemas(*, vision_enabled: bool, max_motion_seconds: float = 5.0) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "robot_status",
                "description": "Read the duck's current battery, CPU temperature, posture, head gaze, nearest ToF obstacle distance, and active 0.25.0 firmware modes.",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "robot_sequence",
                "description": (
                    "Execute 1 to 4 ordered physical actions on the duck. "
                    "Use `wake` to init/home motors, `hold` to pause walking while holding the pose, `relax` to cut motor power, "
                    "`shake_head`, `nod`, `greet` for expressive gestures; `chirp` or `quack` for sounds; "
                    "`stand`/`sit` for posture; `look_*` for head direction; and `forward`/`back`/`turn_left`/`turn_right` "
                    f"with optional `duration_seconds` (0 < s <= {max_motion_seconds:g}) for movement. "
                    "Use `stop` alone to immediately halt movement."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "actions": {
                            "type": "array",
                            "minItems": 1,
                            "maxItems": 4,
                            "items": {
                                "type": "object",
                                "properties": {
                                    "action": {
                                        "type": "string",
                                        "enum": [
                                            "wake",
                                            "hold",
                                            "relax",
                                            "stand",
                                            "sit",
                                            "forward",
                                            "back",
                                            "turn_left",
                                            "turn_right",
                                            "look_up",
                                            "look_down",
                                            "look_left",
                                            "look_right",
                                            "look_center",
                                            "shake_head",
                                            "nod",
                                            "greet",
                                            "chirp",
                                            "quack",
                                            "stop",
                                        ],
                                    },
                                    "duration_seconds": {
                                        "type": "number",
                                        "minimum": 0.2,
                                        "maximum": max_motion_seconds,
                                        "description": "Only for forward, back, turn_left, or turn_right. Omit for posture, look, sound, or gestures.",
                                    },
                                },
                                "required": ["action"],
                                "additionalProperties": False,
                            },
                        }
                    },
                    "required": ["actions"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "robot_mode",
                "description": (
                    "Turn a native Microduck 0.25.0 firmware mode on or off: "
                    "`theremin` (hand distance in front of beak plays notes and opens beak), "
                    "`flashlight` (face RGB LED light)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "mode": {"type": "string", "enum": ["theremin", "flashlight"]},
                        "enabled": {"type": "boolean"},
                    },
                    "required": ["mode", "enabled"],
                    "additionalProperties": False,
                },
            },
        },
    ]

    if vision_enabled:
        tools.extend(
            [
                {
                    "type": "function",
                    "function": {
                        "name": "inspect_scene",
                        "description": "Capture a fresh frame from the duck's head camera and ask the vision model a question about what is currently visible.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "question": {"type": "string", "minLength": 1, "maxLength": 300}
                            },
                            "required": ["question"],
                            "additionalProperties": False,
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "look_around",
                        "description": "Sweep the head left, center, and right to capture three camera views and describe the surroundings.",
                        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "search_scene",
                        "description": "Sweep the duck's head across views to search for a specific named object.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "target": {
                                    "type": "string",
                                    "minLength": 1,
                                    "maxLength": 100,
                                    "description": "Visual description of the object to find (e.g. 'blue ball', 'water bottle', 'person').",
                                }
                            },
                            "required": ["target"],
                            "additionalProperties": False,
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "approach_target",
                        "description": (
                            "Visually walk over to a named target object using a closed-loop camera + ToF cycle: "
                            "captures a frame, checks if the target is left/center/right, turns to align, walks a short step, "
                            "and repeats until close or max_steps is reached. Always prefer this over blind `forward` "
                            "when the user asks to walk over to / go to / approach a visible object."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "target": {
                                    "type": "string",
                                    "minLength": 1,
                                    "maxLength": 100,
                                    "description": "Visual description of the object to walk toward (e.g. 'ball', 'blue ball', 'water bottle', 'person').",
                                },
                                "max_steps": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "maximum": 15,
                                    "description": "Maximum look-align-walk iterations (default 10).",
                                },
                            },
                            "required": ["target"],
                            "additionalProperties": False,
                        },
                    },
                },
            ]
        )
    return tools
