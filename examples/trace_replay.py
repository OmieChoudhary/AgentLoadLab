"""Small synthetic B0–B3 comparison and bounded B3 timing check."""

from time import perf_counter

from agentloadlab.estimators import run
from agentloadlab.estimators.replay import estimate
from agentloadlab.evaluation import (
    Attempt,
    Case,
    Criteria,
    Dataset,
    DeclaredLimit,
    EstimatorInput,
    Features,
    Load,
    Size,
)
from agentloadlab.schemas import SLODefinition

MS = 1_000_000
SEED = 41
# Example-only criteria. These are not pre-registration decisions.
CRITERIA = Criteria(
    slo=SLODefinition(latency_limit_ms=100, error_rate_limit=0.01, quality_floor=0.95),
    violation_probability=0.05,
    timeout_limit=0.01,
    admission_rejection_limit=0.01,
    min_window_ns=1,
    min_completed=1,
    min_repetitions=1,
    max_backlog_growth_per_s=None,
)


def development_data(
    size: Size, *, parallel: bool = False, vary: bool = False
) -> Dataset:
    """An exhaustive one-agent reference window, with no idle gaps."""
    cases = []
    start = 0
    for i in range(size):
        first = 8 + i % 5 if vary else 10
        spans: list[tuple[str, int, int, tuple[str, ...]]] = [("a", 0, first, ())]
        if parallel:
            spans.extend([("b", 0, 20, ()), ("join", 20, 25, ("a", "b"))])
        end = start + spans[-1][2] * MS
        cases.append(
            Case(
                workflow=i,
                agent=0,
                start_ns=start,
                end_ns=end,
                outcome="successful",
                attempts=tuple(
                    Attempt(
                        operation=op,
                        service=op,
                        number=1,
                        parents=deps,
                        offered_ns=start + left * MS,
                        sent_ns=start + left * MS,
                        end_ns=start + right * MS,
                        outcome="completed",
                    )
                    for op, left, right, deps in spans
                ),
                nodes=(),
            )
        )
        start = end
    return Dataset(
        origin="simulated",
        size=size,
        workflows=tuple(cases),
        reference_concurrency=1,
        measurement_duration_ns=start,
        cutoff_ns=start,
    )


def compare() -> None:
    print("Synthetic closed population 2. Each cell is workflows/s and mean ms.")
    print("B1 reports a bound and observed mean. B2 sums service means for the fork.")
    for parallel in (False, True):
        data = development_data(5, parallel=parallel)
        holds = {"a": 10, "b": 20, "join": 5} if parallel else {"a": 10}
        # These are the fixed design inputs of the synthetic example. They
        # are supplied independently of the observed client response fields.
        declarations = tuple(
            DeclaredLimit(
                service=s,
                workers=1,
                holding_time_ns=ms * MS,
                source="deployment_specification",
            )
            for s, ms in holds.items()
        )
        for features in (
            Features(regime="black", dataset=data),
            Features(regime="gray", dataset=data, declared=declarations),
        ):
            inp = EstimatorInput(
                features=features, target=Load(concurrency=2), criteria=CRITERIA
            )
            results = [run(name, inp) for name in ("B0", "B1", "B2")]
            results.append(
                estimate(
                    inp,
                    seed=SEED,
                    timing="declared" if features.regime == "gray" else "observed",
                    duration_ns=1000 * MS,
                    drain_ns=100 * MS,
                )
            )
            label = "fork" if parallel else "single"
            print(
                label,
                features.regime,
                *(
                    f"{p.estimator} {fmt(p.throughput_per_s)}/{fmt(p.mean_ms)}"
                    for p in results
                ),
            )


def fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def sanity() -> None:
    print("Black, observed, whole workflows with replacement, seed 41, four agents.")
    print("sources instances events virtual_ms elapsed_ms")
    for size in (5, 10, 25):
        inp = EstimatorInput(
            features=Features(
                regime="black", dataset=development_data(size, vary=True)
            ),
            target=Load(concurrency=4),
            criteria=CRITERIA,
        )
        start = perf_counter()
        p = estimate(inp, seed=SEED, duration_ns=250 * MS, drain_ns=20 * MS)
        elapsed = perf_counter() - start
        r = p.replay
        assert p.status == "predicted" and r is not None and not r.incomplete
        print(
            r.source_workflows,
            r.admitted,
            r.events,
            r.measurement_ns // MS,
            f"{elapsed * 1000:.3f}",
        )


if __name__ == "__main__":
    compare()
    sanity()
