"""Bounded development checks. All inputs are synthetic."""

from collections import Counter
from statistics import fmean

from stochastic_prediction import MS, example

from agentloadlab.calibration import Observations, RawCase, sample
from agentloadlab.estimators import run
from agentloadlab.estimators.replay import estimate as replay
from agentloadlab.estimators.stochastic import Options, estimate, fit
from agentloadlab.evaluation import Attempt, NodeEvent


def convergence():
    inp = example("variable")
    print("B0-B2", *[run(m, inp).throughput_per_s for m in ("B0", "B1", "B2")])
    direct = replay(inp, duration_ns=200 * MS, seed=41)
    print(
        "B3",
        direct.throughput_per_s,
        direct.replay.measurement_successes,
        direct.replay.drain_successes,
    )
    print(
        "seconds mean sd mcse delta mean_completed_ms support_counts outstanding per-run_X"
    )
    for ms in (100, 200, 1000, 10000):
        holds = Counter()

        def record(channel, row, ms=ms, holds=holds):
            if channel == "backend" and row["timestamp_ns"] <= ms * MS:
                holds[row["execution_ns"] // MS] += 1

        report = estimate(
            inp,
            options=Options(seed=41, repetitions=5, duration_ns=ms * MS),
            trace=record,
        ).monte_carlo
        x = report.variation["throughput_per_s"]
        counts = [r.counts for r in report.repetitions]
        assert sum(c["measurement_successes"] for c in counts) == holds.total()
        assert all(c["incomplete"] == 0 for c in counts)
        print(
            ms / 1000,
            x.mean,
            x.sd,
            x.mcse,
            x.mean - 100,
            sum(k * v for k, v in holds.items()) / holds.total(),
            [holds[k] for k in range(8, 13)],
            fmean(c["admitted"] - c["measurement_completions"] for c in counts),
            [r.metrics["throughput_per_s"] for r in report.repetitions],
        )


def sensitivity():
    source = Observations("simulated", "development", {})
    for i in range(25):
        t = i * 20 * MS
        take = i % 3 == 0
        end = t + (15 if take else 10) * MS
        calls = {
            "a": Attempt(
                operation="a",
                number=1,
                parents=(),
                service="a",
                offered_ns=t,
                sent_ns=t,
                end_ns=t + 10 * MS,
                outcome="completed",
            )
        }
        if take:
            calls["extra"] = Attempt(
                operation="extra",
                number=1,
                parents=("a",),
                service="extra",
                offered_ns=t + 10 * MS,
                sent_ns=t + 10 * MS,
                end_ns=end,
                outcome="completed",
            )
        source.cases[f"w{i}"] = RawCase(
            "agent",
            t,
            end,
            "successful",
            [NodeEvent(node="extra", kind="branch", value=take, time_ns=t + 10 * MS)],
            calls,
        )
    previous = ()
    base = example("sparse")
    opts = Options(seed=41, duration_ns=200 * MS)
    print("size taken fitted_p estimated_X fixed_p fixed_X")
    for size in (5, 10, 25):
        dataset, selection = sample(source, size, 7, 0, 500 * MS, 500 * MS)
        assert selection.selected[: len(previous)] == previous
        previous = selection.selected
        dynamic = base.model_copy(
            update={"features": base.features.model_copy(update={"dataset": dataset})}
        )
        fixed = base.model_copy(
            update={
                "features": dynamic.features.model_copy(
                    update={"declared_missing_probability": 1 / 3}
                )
            }
        )
        d = fit(dynamic, opts).decisions[0]
        print(
            size,
            d.taken,
            d.probability,
            estimate(dynamic, options=opts).throughput_per_s,
            fit(fixed, opts).decisions[0].probability,
            estimate(fixed, options=opts).throughput_per_s,
        )


if __name__ == "__main__":
    convergence()
    sensitivity()
