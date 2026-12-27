"""Run explainable, synthetic scaling advice over the existing workflow families."""

import argparse
import json
from pathlib import Path

from agentloadlab.advisor import Advisor, Calibration, Epoch, Observation, Policy
from agentloadlab.advisor_cli import Sequence
from agentloadlab.advisor_evaluation import Step, evaluate
from agentloadlab.calibration import sample, simulated
from agentloadlab.config import config_hash, load_config
from agentloadlab.controller_study import NS, settings
from agentloadlab.estimators.stochastic import Options
from agentloadlab.evaluation import Features
from agentloadlab.manifests import write_record
from agentloadlab.pilot_adapters import controlled
from agentloadlab.simulation.workload import Workload
from agentloadlab.simulation_artifacts import STREAMS, execute


def calibration(output: Path, topology: str) -> Calibration:
    cfg = load_config(Path("configs") / f"{topology}.json")
    work = Workload(concurrency=1, duration_ns=3 * NS, max_workflows=50)
    root = execute(cfg, work, output / "simulation", detailed=True)
    data, _ = sample(
        simulated(root / STREAMS["workflows"], root / STREAMS["requests"]),
        25,
        80391,
        0,
        work.duration_ns,
        work.duration_ns + work.drain_ns,
    )
    return Calibration(
        dataset_id=config_hash(data),
        available_ns=0,
        features=Features(
            regime="gray",
            dataset=data,
            declared=controlled(cfg).limits,
            declared_workflow=cfg.workflow,
        ),
        options=Options(
            duration_ns=NS, repetitions=3, max_workflows=500, max_events=20_000
        ),
    )


def epochs() -> tuple[Epoch, ...]:
    rows = []
    for i, (population, p95) in enumerate(
        ((8, 110), (8, 115), (12, 225), (8, None), (8, 114))
    ):
        begin = i * 2 * NS
        end = begin + NS
        rows.append(
            Epoch(
                time_ns=end + 1,
                current=population,
                observation=Observation(
                    cohort=f"synthetic-{i}",
                    origin="synthetic",
                    start_ns=begin,
                    end_ns=end,
                    available_ns=end,
                    concurrency=population,
                    successful=44,
                    completed=47,
                    failures=0,
                    offered=48,
                    rejections=0,
                    attempts=300,
                    timeouts=0,
                    workflow_timeouts=0,
                    mean_ms=75,
                    p95_ms=p95,
                ),
            )
        )
    return tuple(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path("runs/scaling-advisor-example")
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    observations = epochs()
    print(
        "Experimental advice | Simulated calibration and scripted synthetic runtime windows"
    )
    for topology in ("invoice-inference", "support-api", "engineering-inference"):
        cal = calibration(args.output, topology)
        for policy in ("C0", "C1", "C3", "C4", "C5"):
            run_demo(args.output, topology, policy, cal, observations)


def run_demo(
    output: Path,
    topology: str,
    policy: Policy,
    cal: Calibration,
    observations: tuple[Epoch, ...],
) -> None:
    spec = Sequence(
        settings=settings(policy, 1.0), calibration=cal, epochs=observations
    )
    write_record(output / f"{topology}-{policy}.json", spec)
    advisor = Advisor(spec.settings, spec.calibration)
    steps = []
    for index, epoch in enumerate(spec.epochs):
        decision, timing = advisor.decide(epoch)
        steps.append(
            Step(
                condition="scripted",
                observation=epoch.observation,
                decision=decision,
                timing=timing,
            )
        )
        if index == 0 and policy == "C3":
            for row in decision.candidates:
                if p := row.prediction:
                    print(
                        f"  N={row.concurrency} {row.state} | throughput {p.throughput_per_s} workflows/s | P95 {p.p95_ms} ms"
                    )
    details = " | ".join(
        f"{r.decision.action} {r.decision.proposed} ({', '.join(r.decision.reasons)})"
        for r in steps
    )
    metrics = evaluate(tuple(steps), spec.settings)
    print(
        f"{topology} {policy} | {details} | forecast compute {metrics.forecast_seconds:.3f} s"
    )
    (output / f"{topology}-{policy}-metrics.json").write_text(
        json.dumps(metrics.model_dump(mode="json"), indent=2)
    )


if __name__ == "__main__":
    main()
