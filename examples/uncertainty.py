"""Small synthetic development examples with no evaluation outcomes."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from stochastic_prediction import example

from agentloadlab.config import config_hash
from agentloadlab.prediction_cli import _request, register
from agentloadlab.prediction_runs import execute
from agentloadlab.uncertainty import GroupMap


def main():
    parser = argparse.ArgumentParser()
    register(parser)
    print(
        "Conditional 90% sensitivity, workflows/s. B1 is a proxy bound. B=20, N=2, seed=42."
    )
    print("method n case point median sd lower upper valid abstain R elapsed_ms")
    with TemporaryDirectory() as tmp:
        for n in (5, 10, 25):
            for m, name in (
                ("B1", "variable"),
                ("B2", "variable"),
                ("B4", "variable"),
                ("B1", "hidden"),
                ("B1", "cluster"),
            ):
                f = example("variable" if name == "cluster" else name, n).features
                args = [
                    "uncertainty",
                    tmp,
                    "--estimator",
                    m,
                    "--concurrency",
                    "2",
                    "--seed",
                    "42",
                ]
                if m == "B4":
                    args += ["--duration", "0.1", "--inner-repetitions", "3"]
                if name == "cluster":
                    # Synthetic independent batches. Each batch has two or three records.
                    path = Path(tmp) / "groups.json"
                    path.write_text(
                        GroupMap(
                            partition="calibration",
                            dataset_digest=config_hash(f.dataset),
                            labels=tuple(
                                str(min(i // 2, n // 2 - 1)) for i in range(n)
                            ),
                        ).model_dump_json()
                    )
                    args += ["--method", "cluster", "--groups", str(path)]
                req = _request(parser.parse_args(args), f)
                start = perf_counter()
                report, _ = execute(req, f, Path(tmp))
                elapsed = (perf_counter() - start) * 1000
                u = report.entries[0].sensitivity
                metric = u.metrics["bound_per_s" if m == "B1" else "throughput_per_s"]
                values = [
                    metric.point,
                    metric.median,
                    metric.sd,
                    metric.lower,
                    metric.upper,
                ]
                print(
                    m,
                    n,
                    name,
                    *["-" if v is None else f"{v:.3f}" for v in values],
                    f"{metric.valid}/{u.requested}",
                    f"{u.abstention_rate:.0%}",
                    req.simulation.repetitions if req.simulation else "-",
                    f"{elapsed:.1f}",
                )
    print(
        "B4 uses a fixed declared distribution with shared streams. Hidden workers prevent B1 identification. Sparse samples cannot establish coverage."
    )


if __name__ == "__main__":
    main()
