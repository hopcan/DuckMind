"""CLI entrypoint for DuckMind (`python -m duckmind`)."""

from __future__ import annotations

import argparse
import logging
import sys

import uvicorn

from .config import load_config
from .web.server import create_app


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="duckmind",
        description="DuckMind: Dual-model agent and dashboard for Microduck 0.25.0",
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--duck-ip", help="Physical Microduck IPv4 address (e.g. 192.168.9.5)")
    target.add_argument("--mock", action="store_true", help="Run with built-in simulated MockRobot")
    parser.add_argument("--serial", default=None, help="Override pinned Microduck serial")
    parser.add_argument("--ssh-user", default=None, help="Override SSH username on duck (default: microduck)")
    parser.add_argument("--config", default=None, help="Path to duckmind.json config file")
    parser.add_argument("--host", default="127.0.0.1", help="Dashboard bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Dashboard bind port (default: 8765)")
    parser.add_argument("--no-models", action="store_true", help="Do not auto-start local LLM/VLM servers")
    parser.add_argument("--log-level", default="info", choices=("debug", "info", "warning", "error"))
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper()),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    cfg = load_config(args.config)
    if args.serial:
        cfg.robot.serial = args.serial
    if args.ssh_user:
        cfg.robot.ssh_user = args.ssh_user
    if args.no_models:
        cfg.llm.auto_start = False
        cfg.vlm.auto_start = False

    app = create_app(
        config=cfg,
        mock=args.mock,
        duck_ip=args.duck_ip,
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)
    return 0


if __name__ == "__main__":
    sys.exit(main())
