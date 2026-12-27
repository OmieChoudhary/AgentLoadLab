"""B2: independent M/M/c queues and conservative workflow response approximation."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from math import log

from ..evaluation import EstimatorInput, Prediction
from .common import predicted, unavailable
from .demand import bounds
from .observations import extract


@dataclass(frozen=True, slots=True)
class QueueResult:
    utilization: float
    p_wait: float
    wait_s: float
    response_s: float
    p95_s: float | None


def mmc(arrival: float, service_s: float, workers: int) -> QueueResult | None:
    if arrival < 0 or service_s <= 0 or workers <= 0:
        raise ValueError("invalid M/M/c parameters")
    mu = 1 / service_s
    if arrival == 0:
        return QueueResult(0.0, 0.0, 0.0, service_s, None)
    a = arrival / mu
    rho = a / workers
    if rho >= 1:
        return None
    # Erlang-B recursion keeps each intermediate in [0,1], avoiding factorials
    # and large powers for high offered loads/server counts.
    erlang_b = 1.0
    for k in range(1, workers + 1):
        erlang_b = (a * erlang_b) / (k + a * erlang_b)
    p_wait = erlang_b / (1 - rho + rho * erlang_b)
    wait = p_wait / (workers * mu - arrival)
    return QueueResult(rho, p_wait, wait, wait + service_s, None)


def mm1(arrival: float, service_s: float) -> QueueResult | None:
    if arrival < 0 or service_s <= 0:
        raise ValueError("invalid M/M/1 parameters")
    rho = arrival * service_s
    if rho >= 1:
        return None
    response = service_s / (1 - rho)
    wait = response - service_s
    p95 = -log(0.05) / (1 / service_s - arrival) if arrival else None
    return QueueResult(rho, rho, wait, response, p95)


def estimate(
    inp: EstimatorInput,
    *,
    fixed_think_s: float | None = None,
    holds: tuple[str, ...] = (),
) -> Prediction:
    obs = extract(inp)
    if obs.workflow_samples < inp.criteria.min_completed:
        return unavailable(inp, "B2", "insufficient_completed_workflows")
    limits = bounds(inp, holds=holds)
    if not limits:
        return unavailable(
            inp,
            "B2",
            "queue_parameters_unidentified",
            "non_identifiable",
            limits=(
                "requires declared workers and positive service-time proxy per visited service",
            ),
        )
    specs = {}
    declarations = {d.service: d for d in inp.features.declared}
    if inp.features.model:
        specs = {s.service_id: s for s in inp.features.model.services}
    visits = {s.service: s.visits_per_workflow for s in obs.services}
    means = {
        s.service: (
            specs[s.service].service_time_ms / 1000
            if s.service in specs
            else s.response_mean_s
        )
        for s in obs.services
    }
    for name in holds:
        limit = declarations.get(name)
        if limit and limit.holding_time_ns and name in means:
            means[name] = limit.holding_time_ns / 1e9
    workers = {}
    rates = {}
    for s in obs.services:
        declared = declarations.get(s.service)
        spec = specs.get(s.service)
        c = spec.worker_count if spec else declared.workers if declared else None
        if c is not None:
            workers[s.service] = c
        r = spec.rate_limit_per_s if spec else declared.rate_per_s if declared else None
        if r is not None:
            rates[s.service] = r
    response_fn = []
    capacity = min(b.workflows_per_s for b in limits)
    for service in sorted(means):
        d = means[service]
        v = visits.get(service)
        if d is None or not v:
            continue
        c = workers.get(service)
        if c is None:
            return unavailable(
                inp,
                "B2",
                "worker_capacity_unobserved",
                "non_identifiable",
                limits=(f"service.{service} requires declared worker count",),
            )
        response_fn.append((service, v, d, c))

    def network_rate(x: float) -> float | None:
        total = 0.0
        for _, v, d, c in response_fn:
            q = mmc(x * v, d, c)
            if q is None:
                return None
            total += v * q.response_s
        return total

    if inp.target.arrival_rate_per_s is not None:
        throughput = inp.target.arrival_rate_per_s
        response = network_rate(throughput)
        if response is None:
            return unavailable(
                inp,
                "B2",
                "open_loop_queue_unstable",
                "outside_validated_domain",
                limits=(
                    "an infinite-buffer stationary M/M/c queue requires utilization below one",
                ),
            )
        rate_label = "open-loop arrival rate is externally imposed"
    else:
        if not obs.response_mean_s:
            return unavailable(inp, "B2", "closed_loop_delay_unobserved")
        think = (
            (obs.think_time_mean_s or 0.0) if fixed_think_s is None else fixed_think_s
        )
        assert inp.target.concurrency is not None
        solved = closed_fixed_point(
            inp.target.concurrency, think, capacity, network_rate
        )
        if solved is None:
            return unavailable(
                inp,
                "B2",
                "closed_fixed_point_not_bracketed_or_converged",
                "outside_validated_domain",
            )
        throughput, response = solved
        rate_label = "closed finite population approximated by independent open M/M/c queues and interactive response-time law"
    utilization = []
    for service, v, d, c in response_fn:
        utilization.append((service, throughput * v * d / c))
    stable = all(rho < 1 for _, rho in utilization)
    if not stable:
        return unavailable(
            inp, "B2", "open_loop_queue_unstable", "outside_validated_domain"
        )
    has_parallel = any(
        len({a.operation for a in w.attempts if a.number == 1}) > 1
        for w in inp.features.dataset.workflows
    )
    # Workflow graph is not available in black/gray regime, so queue response remains service aggregate.
    return predicted(
        inp,
        "B2",
        assumptions=(
            "independent M/M/c service queues",
            rate_label,
            "observed response duration proxies intrinsic service time where service distribution is absent",
        ),
        limits=(
            (
                "workflow latency is unavailable because dependency critical path and parallel service-time distribution are not identified",
            )
            if has_parallel
            else (
                "service response sum is a queueing approximation; workflow tails are unavailable",
            )
        ),
        throughput_per_s=throughput,
        mean_ms=response * 1000 if response else None,
        candidates=tuple(
            f"service.{s}"
            for s, u in utilization
            if abs(u - max((v for _, v in utilization), default=0)) < 1e-9
        ),
    )


def closed_fixed_point(
    population: int,
    think_s: float,
    capacity: float,
    response: Callable[[float], float | None],
    *,
    tolerance: float = 1e-10,
    max_iterations: int = 200,
) -> tuple[float, float] | None:
    """Solve X(R(X)+Z)=N below the open-network capacity boundary."""
    if (
        population <= 0
        or think_s < 0
        or capacity <= 0
        or tolerance <= 0
        or max_iterations <= 0
    ):
        raise ValueError("invalid closed-loop solver inputs")
    lo = 0.0
    hi = capacity * (1 - 1e-12)

    def residual(x: float) -> tuple[float, float] | None:
        r = response(x)
        if r is None or not math.isfinite(r) or r < 0:
            return None
        return x * (r + think_s) - population, r

    left = residual(lo)
    right = residual(hi)
    if left is None or right is None or left[0] > 0 or right[0] < 0:
        return None
    for _ in range(max_iterations):
        mid = (lo + hi) / 2
        value = residual(mid)
        if value is None:
            return None
        f, r = value
        if abs(f) <= tolerance * max(1, population):
            return mid, r
        if f < 0:
            lo = mid
        else:
            hi = mid
    mid = (lo + hi) / 2
    value = residual(mid)
    return (
        (mid, value[1])
        if value and abs(value[0]) <= tolerance * max(1, population)
        else None
    )
