"""Bounded 4C.2 timing check on the three unchanged pilot configurations."""

import csv
import sys
from pathlib import Path

from agentloadlab.config import load_config
from agentloadlab.simulation.workload import Workload
from agentloadlab.simulation_artifacts import execute, inspect


def main() -> None:
    writer = csv.writer(sys.stdout)
    writer.writerow(
        (
            "topology",
            "agents",
            "measurement_s",
            "admitted",
            "successful",
            "failed",
            "attempts",
            "events",
            "seconds",
            "events_per_s",
        )
    )
    for topology in ("erp", "inference", "shared"):
        config = load_config(Path(f"configs/invoice-{topology}.json"))
        for population in (1, 10, 20, 32):
            work = Workload(
                concurrency=population, duration_ns=2_000_000_000, max_events=100_000
            )
            directory = execute(config, work, Path("runs/simulation-sanity"), False)
            _, summary = inspect(directory)
            m = summary.measurements
            if m.termination != "horizon":
                raise RuntimeError(f"incomplete case: {directory}")
            writer.writerow(
                (
                    topology,
                    population,
                    2,
                    m.counts["admitted"],
                    m.counts["successful"],
                    m.counts["failed"],
                    m.attempts,
                    m.events,
                    f"{summary.computation_s:.5f}",
                    round(m.events / summary.computation_s),
                )
            )


if __name__ == "__main__":
    main()
