"""Offline advisor input, artifact readback, and CLI."""

import argparse
import json
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator

from .advisor import POLICIES, Advisor, Calibration, Decision, Epoch, Settings, Timing
from .config import config_hash
from .manifests import write_record
from .schemas import Contract, Id


class Sequence(Contract):
    settings: Settings
    calibration: Calibration | None = None
    epochs: tuple[Epoch, ...] = Field(min_length=1, max_length=128)


class Result(Contract):
    mode: Literal["experimental_offline_advice"] = "experimental_offline_advice"
    input_digest: Id
    decisions_digest: Id
    decisions: tuple[Decision, ...]
    timings: tuple[Timing, ...]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if len(self.decisions) != len(
            self.timings
        ) or self.decisions_digest != config_hash(Decisions(decisions=self.decisions)):
            raise ValueError("inconsistent advisory decision artifact")
        return self


class Decisions(Contract):
    decisions: tuple[Decision, ...]


def run(sequence: Sequence) -> Result:
    advisor = Advisor(sequence.settings, sequence.calibration)
    plans = [advisor.plan(e.current) for e in sequence.epochs]
    if sum(p.maximum_events for p in plans if p.within_budget) > 20_000_000:
        raise ValueError("sequence forecast event budget exceeds 20 million")
    rows = [advisor.decide(e) for e in sequence.epochs]
    decisions = tuple(d for d, _ in rows)
    return Result(
        input_digest=config_hash(sequence),
        decisions_digest=config_hash(Decisions(decisions=decisions)),
        decisions=decisions,
        timings=tuple(t for _, t in rows),
    )


def register(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    for name, help_text in (
        ("list", "list advisory policies"),
        ("plan", "estimate deterministic compute bounds without forecasts"),
        ("run", "evaluate one or more chronological epochs"),
        ("inspect", "validate and display a saved advisory result"),
    ):
        p = actions.add_parser(name, help=help_text)
        p.add_argument("--json", action="store_true")
        if name != "list":
            p.add_argument("file", type=Path)
        if name == "run":
            p.add_argument("--output", type=Path)


def command(args: argparse.Namespace) -> int:
    if args.action == "list":
        if args.json:
            print(json.dumps(POLICIES, indent=2))
        else:
            print("Experimental advisory policies")
            for key, value in POLICIES.items():
                print(f"{key}  {value}")
        return 0
    if args.action == "inspect":
        result = Result.model_validate_json(args.file.read_bytes())
    else:
        sequence = Sequence.model_validate_json(args.file.read_bytes())
        if args.action == "plan":
            advisor = Advisor(sequence.settings, sequence.calibration)
            plans = [advisor.plan(e.current) for e in sequence.epochs]
            print(
                json.dumps(
                    {
                        "mode": "experimental_offline_advice",
                        "plans": [p.model_dump(mode="json") for p in plans],
                        "maximum_executable_events": sum(
                            p.maximum_events for p in plans if p.within_budget
                        ),
                    },
                    indent=2,
                )
            )
            return 0
        result = run(sequence)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_record(args.output, result)
    if args.json:
        print(result.model_dump_json(indent=2))
    else:
        print("Experimental advice | Independent verification required")
        for row in result.decisions:
            print(
                f"{row.policy} [{row.time_ns} ns] {row.action} {row.current} → {row.proposed} | {', '.join(row.reasons)}"
            )
            for c in row.candidates:
                p = c.prediction
                if p:
                    print(
                        f"  N={c.concurrency} {c.state} | throughput {p.throughput_per_s} workflows/s | P95 {p.p95_ms} ms | {', '.join(c.reasons)}"
                    )
    return 0
