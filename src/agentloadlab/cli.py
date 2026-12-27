"""Inspect and validate local experiment files."""

import argparse
import asyncio
import sys
from pathlib import Path

from . import __version__, advisor_cli, calibration_cli, prediction_cli, simulation_cli
from .config import ConfigurationError, config_hash, load_config


def main() -> int:
    parser = argparse.ArgumentParser(prog="agentloadlab")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    prediction_cli.register(
        commands.add_parser("predict", help="run and compare conditional predictions")
    )
    advisor_cli.register(
        commands.add_parser(
            "advise", help="evaluate experimental scaling advice offline"
        )
    )
    dashboard = commands.add_parser(
        "dashboard", help="launch the local interactive dashboard"
    )
    dashboard.add_argument("--host", default="127.0.0.1")
    dashboard.add_argument(
        "--port", type=int, default=0, help="0 selects an available port"
    )
    dashboard.add_argument("--no-browser", action="store_true")
    for name in ("inspect", "validate"):
        commands.add_parser(name).add_argument("configuration", type=Path)
    calibration_cli.register(
        commands.add_parser(
            "calibrate", help="build and validate workflow-level calibration inputs"
        )
    )
    simulation_cli.register(
        commands.add_parser("simulate", help="execute virtual workflow workloads")
    )
    fixture = commands.add_parser("fixture", help="measure synthetic loopback services")
    actions = fixture.add_subparsers(dest="action", required=True)
    for action in ("smoke", "run"):
        sub = actions.add_parser(action)
        sub.add_argument("configuration", type=Path)
        sub.add_argument(
            "--duration",
            type=float,
            default=0.25 if action == "smoke" else 1,
            help="measurement seconds",
        )
        sub.add_argument("--concurrency", type=int)
        sub.add_argument(
            "--extended-closed-loop",
            action="store_true",
            help="opt in to the bounded closed-loop fixture cap of 32",
        )
        sub.add_argument(
            "--arrival-rate", type=float, help="open-loop workflows per second"
        )
        sub.add_argument("--seed", type=int)
        sub.add_argument("--output", type=Path, default=Path("runs"))
    actions.add_parser("inspect").add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "predict":
        return prediction_cli.command(args)
    try:
        if args.command == "dashboard":
            from .dashboard import serve

            return serve(args)
        if args.command == "advise":
            return advisor_cli.command(args)
        if args.command == "calibrate":
            return calibration_cli.command(args)
        if args.command == "simulate":
            return simulation_cli.command(args)
        if args.command == "fixture":
            from .fixture import Summary, measure
        if args.command == "fixture" and args.action == "inspect":
            print(
                Summary.model_validate_json(
                    (args.directory / "summary.json").read_bytes()
                ).model_dump_json(indent=2)
            )
            return 0
        cfg = load_config(args.configuration)
        if args.command == "fixture":
            if args.seed is not None:
                cfg = type(cfg).model_validate({**cfg.model_dump(), "seed": args.seed})
            sim = cfg.simulation
            directory = asyncio.run(
                measure(
                    cfg,
                    args.output,
                    args.duration,
                    args.concurrency
                    if args.concurrency is not None
                    else sim.agent.population,
                    args.arrival_rate
                    if args.arrival_rate is not None
                    else sim.arrival.workflows_per_s,
                    extended_closed_loop=args.extended_closed_loop,
                )
            )
            print(directory)
            return 0
    except (ConfigurationError, ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"valid {config_hash(cfg)}")
    if args.command == "inspect":
        print(
            f"{cfg.workflow.workflow_id}: {len(cfg.workflow.nodes)} tasks, {cfg.simulation.backend_id}, {len(cfg.simulation.services)} services, seed {cfg.seed}"
        )
    return 0
