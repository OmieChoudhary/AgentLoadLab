"""Shared typed prediction construction."""

from typing import Literal

from ..evaluation import EstimatorInput, Prediction


def unavailable(
    inp: EstimatorInput,
    estimator: str,
    reason: str,
    status: Literal[
        "insufficient_data",
        "non_identifiable",
        "outside_validated_domain",
        "abstained",
        "failed",
    ] = "insufficient_data",
    assumptions: tuple[str, ...] = (),
    limits: tuple[str, ...] = (),
) -> Prediction:
    return Prediction(
        estimator=estimator,
        version="1.0",
        regime=inp.features.regime,
        target=inp.target,
        status=status,
        reasons=(reason,),
        assumptions=assumptions,
        validity_limits=limits,
    )


def predicted(
    inp: EstimatorInput,
    estimator: str,
    *,
    assumptions: tuple[str, ...],
    limits: tuple[str, ...],
    throughput_per_s: float | None = None,
    mean_ms: float | None = None,
    candidates: tuple[str, ...] = (),
) -> Prediction:
    return Prediction(
        estimator=estimator,
        version="1.0",
        regime=inp.features.regime,
        target=inp.target,
        status="predicted",
        assumptions=assumptions,
        validity_limits=limits,
        throughput_per_s=throughput_per_s,
        mean_ms=mean_ms,
        candidates=candidates,
    )
