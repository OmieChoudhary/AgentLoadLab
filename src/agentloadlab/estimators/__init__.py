"""Predictive baselines over approved typed inputs."""

from collections.abc import Callable
from dataclasses import dataclass

from ..evaluation import EstimatorInput, Prediction
from .demand import estimate as b1
from .queueing import estimate as b2
from .replay import estimate as b3
from .static import estimate as b0
from .stochastic import estimate as b4


@dataclass(frozen=True)
class Method:
    predict: Callable[[EstimatorInput], Prediction]
    name: str
    inputs: str
    outputs: str
    assumptions: str
    options: tuple[str, ...] = ()
    version: str = "1.0"
    regimes: tuple[str, ...] = ("black", "gray", "white")
    modes: tuple[str, ...] = ("open", "closed")


SIM = (
    "seed",
    "duration",
    "warm-up",
    "drain",
    "think-time",
    "arrival-mode",
    "admission-limit",
    "deadline",
    "max-events",
    "max-workflows",
)
METHODS = {
    "B0": Method(
        b0,
        "Static extrapolation",
        "exhaustive exposure and reference population for closed load",
        "forecast",
        "linear scaling or lossless offered rate",
    ),
    "B1": Method(
        b1,
        "Service demand",
        "visits and declared limits",
        "theoretical bound and observed mean",
        "bottleneck law, client response proxy outside white",
    ),
    "B2": Method(
        b2,
        "Analytical queues",
        "workers and positive demands",
        "forecast and approximate mean",
        "independent M/M/c and closed fixed point, response proxy outside white",
    ),
    "B3": Method(
        b3,
        "Whole workflow replay",
        "complete paths",
        "forecast, quantiles and outcome rates",
        "resample complete histories including retries",
        (*SIM, "replay-timing"),
    ),
    "B4": Method(
        b4,
        "Stochastic simulation",
        "supported graph and timing evidence",
        "forecast, quantiles, pressure and MCSE",
        "generated attempts under a fixed fitted model",
        (*SIM, "repetitions", "model-timing"),
    ),
}


def run(name: str, request: EstimatorInput) -> Prediction:
    try:
        estimator = METHODS[name].predict
    except KeyError as exc:
        raise ValueError(f"unknown estimator {name}") from exc
    return estimator(request)
