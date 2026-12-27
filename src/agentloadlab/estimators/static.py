"""B0: transparent linear scaling of measured low-load workflow throughput."""

from ..evaluation import EstimatorInput, Prediction
from .common import predicted, unavailable
from .observations import extract


def linear_throughput(rate: float, reference_concurrency: float, target: int) -> float:
    """Scale a successful-workflow rate from a known closed population."""
    return rate * target / reference_concurrency


def estimate(inp: EstimatorInput) -> Prediction:
    o = extract(inp)
    if (
        o.throughput_per_s is None
        or o.completed < inp.criteria.min_completed
        or o.observation_duration_s < inp.criteria.min_window_ns / 1e9
    ):
        return unavailable(inp, "B0", "insufficient_completed_workflows_or_window")
    assert o.throughput_per_s is not None
    if inp.target.concurrency is not None:
        if o.reference_concurrency is None or o.reference_concurrency <= 0:
            return unavailable(inp, "B0", "reference_concurrency_unobserved")
        rate = linear_throughput(
            o.throughput_per_s, o.reference_concurrency, inp.target.concurrency
        )
        assumption = f"throughput scales linearly from observed declared reference logical concurrency {o.reference_concurrency:g}"
    else:
        assert inp.target.arrival_rate_per_s is not None
        rate = inp.target.arrival_rate_per_s
        assumption = "offered open-loop rate is used as throughput and assumes no loss or saturation"
    return predicted(
        inp,
        "B0",
        assumptions=(assumption, "heuristic, not identified capacity"),
        limits=("does not model queues, retries or SLO crossings",),
        throughput_per_s=rate,
    )
