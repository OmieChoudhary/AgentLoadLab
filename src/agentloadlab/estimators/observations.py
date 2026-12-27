"""Deterministic extraction from the approved workflow-level projection."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from ..evaluation import Attempt, EstimatorInput


@dataclass(frozen=True, slots=True)
class ServiceObservation:
    service: str
    visits_per_workflow: float | None
    attempts_per_workflow: float | None
    response_mean_s: float | None
    response_samples: int
    intrinsic_demand_s: float | None
    observed_failures: int
    observed_timeouts: int
    retry_amplification: float | None
    censored_attempts: int


@dataclass(frozen=True, slots=True)
class Summary:
    workflows: int
    reference_concurrency: float | None
    completed: int
    failed: int
    timed_out: int
    incomplete: int
    observation_duration_s: float
    throughput_per_s: float | None
    response_mean_s: float | None
    workflow_samples: int
    observed_concurrency_mean: float | None
    observed_concurrency_max: int | None
    services: tuple[ServiceObservation, ...]
    branch_frequencies: tuple[tuple[str, float], ...]
    think_time_mean_s: float | None
    missing: tuple[str, ...]


def extract(inp: EstimatorInput) -> Summary:
    cases = inp.features.dataset.workflows
    completed = sum(w.outcome == "successful" for w in cases)
    failed = sum(w.outcome == "failed" for w in cases)
    timed_out = sum(w.outcome == "timed_out" for w in cases)
    incomplete = sum(w.outcome in (None, "incomplete") for w in cases)
    duration = inp.features.dataset.measurement_duration_ns / 1e9
    response = [
        w.end_ns - w.start_ns
        for w in cases
        if w.outcome is not None and w.end_ns is not None
    ]
    active = [
        w.trace_active_at_start for w in cases if w.trace_active_at_start is not None
    ]
    grouped: dict[str, list[Attempt]] = defaultdict(list)
    visits: Counter[str] = Counter()
    branches: Counter[str] = Counter()
    for w in cases:
        visits.update({a.operation for a in w.attempts if a.number == 1})
        for a in w.attempts:
            grouped[a.service].append(a)
        branches.update(
            f"{n.node}:{str(n.value).lower()}" for n in w.nodes if n.kind == "branch"
        )
    n = len(cases)
    services = []
    for service in sorted(grouped):
        calls = grouped[service]
        first = sum(a.number == 1 for a in calls)
        durations = [
            a.end_ns - a.sent_ns
            for a in calls
            if a.end_ns is not None
            and a.sent_ns is not None
            and a.outcome == "completed"
        ]
        services.append(
            ServiceObservation(
                service,
                first / n if n else None,
                len(calls) / n if n else None,
                (sum(durations) / len(durations) / 1e9) if durations else None,
                len(durations),
                None,
                sum(a.outcome == "failed" for a in calls),
                sum(a.outcome == "timed_out" for a in calls),
                len(calls) / first if first else None,
                sum(a.outcome is None for a in calls),
            )
        )
    missing = []
    if not any(x.intrinsic_demand_s is not None for x in services):
        missing.append("intrinsic_service_demand_unobserved")
    if inp.features.regime == "black":
        missing.append("worker_capacity_unobserved")
    if not active:
        missing.append("workflow_concurrency_unobserved")
    think = None
    if (
        len(cases) > 1
        and all(w.agent == cases[0].agent for w in cases)
        and all(w.end_ns is not None for w in cases[:-1])
    ):
        think = max(0, cases[1].start_ns - (cases[0].end_ns or 0)) / 1e9
    return Summary(
        n,
        inp.features.dataset.reference_concurrency,
        completed,
        failed,
        timed_out,
        incomplete,
        duration,
        completed / duration if duration else None,
        (sum(response) / len(response) / 1e9) if response else None,
        len(response),
        sum(active) / len(active) if active else None,
        max(active) if active else None,
        tuple(services),
        tuple((k, v / sum(branches.values())) for k, v in sorted(branches.items()))
        if branches
        else (),
        think,
        tuple(missing),
    )
