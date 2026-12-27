"""Conditional simulation summaries, independent of the predictor implementation."""

from math import ceil, sqrt
from statistics import fmean, stdev

from pydantic import NonNegativeFloat, NonNegativeInt

from .schemas import Contract, Id, Probability


class Variation(Contract):
    mean: NonNegativeFloat
    sd: NonNegativeFloat | None
    mcse: NonNegativeFloat | None
    p05: NonNegativeFloat
    p50: NonNegativeFloat
    p95: NonNegativeFloat


def describe(values: list[float]) -> Variation | None:
    if not values:
        return None
    ordered = sorted(values)
    n = len(values)
    sd = stdev(values) if n > 1 else None
    return Variation(
        mean=fmean(values),
        sd=sd,
        mcse=sd / sqrt(n) if sd is not None else None,
        p05=ordered[ceil(0.05 * n) - 1],
        p50=ordered[ceil(0.5 * n) - 1],
        p95=ordered[ceil(0.95 * n) - 1],
    )


class Pressure(Contract):
    resource: Id
    utilization: Probability | None
    queue_depth: NonNegativeFloat | None
    busy_ns: NonNegativeInt
    peak: NonNegativeInt


class Realization(Contract):
    index: NonNegativeInt
    seed: NonNegativeInt
    termination: Id
    events: NonNegativeInt
    measurement_ns: NonNegativeInt
    counts: dict[Id, NonNegativeInt]
    peak_agents: NonNegativeInt
    peak_backend: NonNegativeInt | None
    pressure: tuple[Pressure, ...]
    metrics: dict[Id, NonNegativeFloat | None]
    violations: dict[Id, bool | None]


class MonteCarlo(Contract):
    source_workflows: NonNegativeInt
    root_seed: NonNegativeInt
    requested: NonNegativeInt
    completed: NonNegativeInt
    failed: NonNegativeInt
    repetitions: tuple[Realization, ...]
    variation: dict[Id, Variation | None]
    violation_frequency: dict[Id, Probability | None]
    pooled_p95_ms: NonNegativeFloat | None
