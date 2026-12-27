"""Reproduce the bounded 5A simulation audit. Writes private summaries under runs."""

import json
from pathlib import Path

from agentloadlab.config import load_config
from agentloadlab.schemas import ExperimentConfig
from agentloadlab.simulation.workflows import WorkflowSimulation
from agentloadlab.simulation.workload import Workload


def run() -> None:
    out = Path("runs/5a-diagnostics")
    out.mkdir(parents=True, exist_ok=True)
    for topology in ("erp", "inference", "shared"):
        base = load_config(Path(f"configs/invoice-{topology}.json"))
        variants = {
            "erp": ["erp", "db", "slots"],
            "inference": ["llm", "slots"],
            "shared": ["api"],
        }[topology]
        for variant in ["base", *variants]:
            for agents in (1, 10, 20, 32) if variant == "base" else (32,):
                for seed in (41, 42, 43) if variant == "base" else (41,):
                    data = base.model_dump()
                    data["seed"] = seed
                    if variant == "slots":
                        data["simulation"]["limits"]["max_requests"] *= 2
                        # Preserve original implicit local queue capacities.
                        for service in data["simulation"]["services"]:
                            service["queue_limit"] = base.simulation.limits.max_requests
                    else:
                        for service in data["simulation"]["services"]:
                            if service["service_id"] == variant:
                                service["worker_count"] *= 2
                    cfg = ExperimentConfig.model_validate(data)
                    work = Workload(concurrency=agents, duration_ns=5_000_000_000)
                    result = WorkflowSimulation(cfg, work).run()
                    assert result["termination"] == "horizon"
                    (out / f"{topology}-{variant}-{agents}-{seed}.json").write_text(
                        json.dumps(
                            {
                                "config": data,
                                "workload": work.model_dump(),
                                "measurements": result,
                            }
                        )
                    )


if __name__ == "__main__":
    run()
