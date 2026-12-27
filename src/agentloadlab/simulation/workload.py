"""Simulation-only workload inputs, case evidence and execution contracts."""

from collections import Counter
from collections.abc import Callable
from typing import Literal

from pydantic import Field, NonNegativeInt, PositiveFloat, PositiveInt, model_validator

from ..schemas import BRANCH_RULES, Contract, ExperimentConfig, Probability
from .metrics import Window


class Workload(Contract):
    duration_ns: PositiveInt
    warmup_ns: NonNegativeInt = 0
    drain_ns: NonNegativeInt = 1_000_000_000
    concurrency: PositiveInt | None = None
    arrival_rate: PositiveFloat | None = None
    arrivals: Literal["fixed", "poisson"] = "fixed"
    admission_limit: PositiveInt | None = None
    max_workflows: PositiveInt | None = None
    max_events: PositiveInt = 10_000_000
    deadline_ns: PositiveInt | None = None
    think_ns: NonNegativeInt = 0
    exponential_think: bool = False
    missing_probability: Probability = 0.5
    background_per_s: dict[str, PositiveFloat] = Field(default_factory=dict)

    @model_validator(mode="after")
    def mode(self) -> "Workload":
        if self.arrival_rate is None:
            if self.concurrency is None or self.arrivals == "poisson":
                raise ValueError("closed mode requires concurrency")
        elif self.concurrency is not None or self.think_ns or self.exponential_think:
            raise ValueError("open arrivals conflict with concurrency or think time")
        if (
            self.arrival_rate
            and self.arrival_rate > 1e9
            or any(rate > 1e9 for rate in self.background_per_s.values())
        ):
            raise ValueError("arrival rates exceed the nanosecond clock resolution")
        return self

    @property
    def window(self) -> Window:
        return Window(self.warmup_ns + self.duration_ns, self.warmup_ns, self.drain_ns)


def validate(config: ExperimentConfig, work: Workload) -> int:
    spec = config.workflow
    limits = config.simulation.limits
    cap = work.admission_limit or limits.max_agents
    if cap > limits.max_agents or (
        work.concurrency
        and not limits.min_agents <= work.concurrency <= limits.max_agents
    ):
        raise ValueError(
            f"population or admission limit outside configuration bounds (maximum {limits.max_agents})"
        )
    if work.background_per_s.keys() - {
        s.service_id for s in config.simulation.services
    }:
        raise ValueError("unknown background service")
    if any(s.dependencies for s in config.simulation.services):
        raise ValueError("nested backend service dependencies are unsupported")
    if set(spec.quality_checks) - {"invoice-source-match"}:
        raise ValueError("unknown quality check")
    if spec.quality_checks and (
        not any(n.kind == "verify" for n in spec.nodes)
        or not {"docs", "erp", "db", "llm"} <= {n.service for n in spec.nodes}
    ):
        raise ValueError("invoice-source-match requires evidence services and verifier")
    for n in spec.nodes:
        if n.kind == "delegate" or (
            n.branch_rule is not None and n.branch_rule not in BRANCH_RULES
        ):
            raise ValueError(f"unsupported behavior at {n.node_id}")
        if n.retry.max_retries > 5 or (
            not n.service and (n.retry.max_retries or n.timeout_ms)
        ):
            raise ValueError(f"invalid attempt policy at {n.node_id}")
        if n.kind in ("llm", "tool") and not n.service:
            raise ValueError(f"missing service at {n.node_id}")
        if n.kind == "verify" and spec.quality_checks and n.branch_rule:
            raise ValueError("required verification must be unconditional")
        if n.kind == "verify" and n.service:
            raise ValueError("verification is a local operation")
    return min(cap, work.concurrency or cap)


class Evidence:
    """Synthetic invoice response values and source IDs observed so far."""

    def __init__(self) -> None:
        self.rows: dict[str, tuple[str, str]] = {}

    def record(self, wid: str, service: str, missing: Callable[[], bool]) -> None:
        if service == "docs":
            value = "absent" if missing() else "present"
        elif service == "llm":
            value = "missing_receipt" if missing() else "price_mismatch"
        elif service in ("erp", "db"):
            value = "110" if service == "erp" else "100"
        else:
            return
        self.rows[service] = (wid, value)

    def matches(self, wid: str) -> bool:
        if any(
            key not in self.rows or self.rows[key][0] != wid
            for key in ("docs", "erp", "db", "llm")
        ):
            return False
        expected = (
            "missing_receipt" if self.rows["docs"][1] == "absent" else "price_mismatch"
        )
        return (
            self.rows["llm"][1] == expected
            and self.rows["erp"][1] != self.rows["db"][1]
        )


def latency(hist: Counter[int]) -> dict[str, int | float | None]:
    count = hist.total()
    result: dict[str, int | float | None] = {
        "count": count,
        "mean_ns": sum(k * v for k, v in hist.items()) / count if count else None,
    }
    ordered = sorted(hist.items())
    for q in (50, 95, 99):
        rank = (count * q + 99) // 100
        value = None
        for duration, frequency in ordered:
            rank -= frequency
            if rank <= 0:
                value = duration
                break
        result[f"p{q}_ns"] = value
    return result
