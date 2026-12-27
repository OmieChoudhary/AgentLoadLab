"""Command-line entry points for simulated experiments."""

import argparse
import json
from pathlib import Path

from .config import load_config
from .simulation.demand import milliseconds_to_ns
from .simulation.workload import Workload
from .simulation_artifacts import execute, inspect


def register(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    look = actions.add_parser("inspect", help="read a finalized simulated run")
    look.add_argument("directory", type=Path)
    look.add_argument("--json", action="store_true")
    for action in ("run", "smoke"):
        sub = actions.add_parser(action, help="execute in virtual time")
        sub.add_argument("configuration", type=Path)
        mode = sub.add_mutually_exclusive_group()
        mode.add_argument("--concurrency", type=int, help="closed-loop logical agents")
        mode.add_argument(
            "--arrival-rate", type=float, help="open-loop workflows per second"
        )
        sub.add_argument(
            "--arrival-mode", choices=("fixed", "poisson"), help="open arrival process"
        )
        sub.add_argument(
            "--duration",
            type=float,
            default=0.25 if action == "smoke" else 1.0,
            help="virtual measurement seconds",
        )
        sub.add_argument(
            "--warm-up", type=float, default=0.0, help="virtual warm-up seconds"
        )
        sub.add_argument(
            "--drain", type=float, default=1.0, help="virtual drain seconds"
        )
        sub.add_argument("--deadline", type=float, help="workflow deadline in seconds")
        sub.add_argument(
            "--think-time",
            type=float,
            default=0.0,
            help="closed-loop think time in seconds",
        )
        sub.add_argument(
            "--max-workflows",
            type=int,
            help="maximum offers including rejected arrivals",
        )
        sub.add_argument("--admission-limit", type=int)
        sub.add_argument("--max-events", type=int, default=10_000_000)
        sub.add_argument("--seed", type=int)
        sub.add_argument("--output", type=Path, default=Path("runs/simulation"))
        trace = sub.add_mutually_exclusive_group()
        trace.add_argument(
            "--detailed",
            action="store_true",
            help="stream observable and private JSONL",
        )
        trace.add_argument(
            "--summary-only", action="store_true", help="aggregate only (default)"
        )
        sub.add_argument("--json", action="store_true")


def seconds(value: float) -> int:
    return milliseconds_to_ns(value * 1000)


def command(args: argparse.Namespace) -> int:
    if args.action == "inspect":
        directory = args.directory
    else:
        cfg = load_config(args.configuration)
        if args.seed is not None:
            cfg = type(cfg).model_validate({**cfg.model_dump(), "seed": args.seed})
        rate = args.arrival_rate
        population = args.concurrency
        if rate is None and population is None:
            rate = cfg.simulation.arrival.workflows_per_s
            if rate is None:
                population = cfg.simulation.agent.population
        if args.arrival_mode and rate is None:
            raise ValueError("--arrival-mode requires open arrivals")
        work = Workload(
            concurrency=population,
            arrival_rate=rate,
            arrivals=args.arrival_mode or "fixed",
            duration_ns=seconds(args.duration),
            warmup_ns=seconds(args.warm_up),
            drain_ns=seconds(args.drain),
            max_workflows=args.max_workflows,
            deadline_ns=None if args.deadline is None else seconds(args.deadline),
            think_ns=seconds(args.think_time),
            admission_limit=args.admission_limit,
            max_events=args.max_events,
        )
        directory = execute(cfg, work, args.output, args.detailed)
    settings, summary = inspect(directory)
    data = summary.model_dump(mode="json")
    m = data["measurements"]
    if args.json:
        print(
            json.dumps(
                dict(
                    directory=str(directory),
                    workload=settings.workload.model_dump(),
                    **data,
                )
            )
        )
    else:
        c = m["counts"]
        print(
            f"Simulated {m['mode']} workload, {settings.workload.arrival_rate or settings.workload.concurrency} "
            f"{'workflows/s' if settings.workload.arrival_rate else 'agents'}, {m['measurement_ns'] / 1e9:g} measurement seconds"
        )
        print(
            f"Completed {c['admitted'] - c['incomplete']}, success fraction {m['success_rate']}, successful workflows/s {m['throughput_per_s']}"
        )
        print(
            f"Workflow latency (ns) {m['latency']}, retry amplification {m['retry_amplification']}"
        )
        for name, stats in m["services"].items():
            print(
                f"{name} utilization {stats['utilization']}, mean queue {stats['mean_queue_depth']}"
            )
        print(
            f"Unfinished {c['incomplete']}, termination {m['termination']}, artifacts {directory}"
        )
    return 0 if m["termination"] == "horizon" else 2
