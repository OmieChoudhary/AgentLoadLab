"""B3 deterministic whole-workflow template replay without invented resources."""

from typing import Literal

from ..evaluation import Criteria, EstimatorInput, Prediction, ReplayComparison
from ..schemas import ResourceLimits, ServiceSpec, SimulationConfig
from ..simulation import Simulation, milliseconds_to_ns
from ..simulation.kernel import check_ticks
from ..simulation.workload import Workload, latency
from .common import unavailable
from .replay_engine import Replay, ReplayEvent, Timing, Trace
from .replay_templates import ReplayTemplate, templates

__all__ = ["ReplayEvent", "ReplayTemplate", "estimate", "templates"]


def _resources(
    inp: EstimatorInput, source: tuple[ReplayTemplate, ...]
) -> tuple[tuple[ServiceSpec, ...], dict[str, int]] | str:
    """Only explicitly supported constant holds can replace whole round trips."""
    f = inp.features
    if f.regime == "black":
        return "declared_timing_requires_gray_or_white"
    if any(t.ambiguous_roots for t in source):
        return "missing_or_ambiguous_dependencies"
    calls = [call.attempt for t in source for call in t.calls]
    if not calls:
        return "no_observed_service_calls"
    if any(
        a.sent_ns is None or a.outcome not in ("completed", "failed") for a in calls
    ):
        return "backend_work_after_client_outcome_unknown"
    if any(t.outcome in ("timed_out", "cancelled") for t in source):
        return "abandoned_workflow_timing_unknown"
    services = sorted({a.service for a in calls})
    specs: list[ServiceSpec] = []
    pools: dict[str, int] = {}
    if f.regime == "white":
        if not f.model or f.declared:
            return "supply_one_unambiguous_white_model"
        model = {s.service_id: s for s in f.model.services}
        if len(model) != len(f.model.services):
            return "duplicate_white_service"
        for name in services:
            s = model.get(name)
            if not s or s.latency_distribution != "constant" or s.dependencies:
                return "constant_leaf_service_required"
            # Match the kernel's declared equal-member pool convention.
            if (
                s.shared_pool
                and pools.setdefault(s.shared_pool, s.worker_count) != s.worker_count
            ):
                return "ambiguous_shared_capacity"
            # The sampled history already includes the outcomes of all attempts.
            specs.append(s.model_copy(update={"failure_probability": 0.0}))
    else:
        declared = {d.service: d for d in f.declared}
        for d in f.declared:
            if d.shared_pool and d.shared_capacity:
                pools[d.shared_pool] = d.shared_capacity
        for name in services:
            limit = declared.get(name)
            if limit is None or limit.workers is None:
                return "supply_worker_count_for_each_visited_service"
            if limit.holding_time_ns is None:
                return "supply_intrinsic_holding_time_for_each_visited_service"
            if limit.shared_pool and limit.shared_pool not in pools:
                return "supply_shared_pool_capacity"
            ms = limit.holding_time_ns / 1_000_000
            if milliseconds_to_ns(ms) != limit.holding_time_ns:
                return "holding_time_exceeds_clock_precision"
            specs.append(
                ServiceSpec(
                    service_id=name,
                    worker_count=limit.workers,
                    service_time_ms=ms,
                    shared_pool=limit.shared_pool,
                    queue_limit=limit.queue_limit,
                    rate_limit_per_s=limit.rate_per_s,
                )
            )
    return tuple(specs), {
        s.shared_pool: pools[s.shared_pool] for s in specs if s.shared_pool
    }


def _comparisons(
    criteria: Criteria, point: Prediction, replay: Replay
) -> tuple[tuple[ReplayComparison, ...], tuple[str, ...]]:
    """Flag observed threshold crossings for an explicitly queried curve."""
    stats = point.replay
    assert stats is not None
    eligible = (
        not stats.incomplete
        and stats.measurement_ns >= criteria.min_window_ns
        and stats.latency_samples >= criteria.min_completed
    )
    checks: list[ReplayComparison] = []
    candidates: set[str] = set()

    def check(metric: str, value: float | None, limit: float) -> ReplayComparison:
        result = ReplayComparison(
            metric=metric, observed=value if eligible else None, limit=limit
        )
        checks.append(result)
        return result

    q = criteria.slo.latency_percentile
    quantiles = {0.5: point.p50_ms, 0.95: point.p95_ms, 0.99: point.p99_ms}
    check("workflow.latency_ms", quantiles.get(q), criteria.slo.latency_limit_ms)
    check("workflow.failure_rate", point.failure_rate, criteria.slo.error_rate_limit)
    check("workflow.timeout_rate", point.timeout_rate, criteria.timeout_limit)
    check(
        "admission.rejection_rate",
        point.rejection_rate,
        criteria.admission_rejection_limit,
    )
    service_latency = {s: latency(hist) for s, hist in replay.responses.items()}
    for slo in criteria.service_slos:
        name = slo.service
        value = service_latency[name][f"p{slo.percentile}_ns"]
        ms = (
            value / 1e6
            if value is not None and name not in replay.censored_services
            else None
        )
        if check(
            f"service.{name}.p{slo.percentile}_ms", ms, slo.response_limit_ms
        ).exceeded:
            candidates.add(f"service.{name}")
    return tuple(checks), tuple(sorted(candidates))


def estimate(
    inp: EstimatorInput,
    *,
    seed: int = 0,
    max_instances: int = 100_000,
    timing: Timing = "observed",
    duration_ns: int | None = None,
    warmup_ns: int = 0,
    drain_ns: int = 1_000_000_000,
    think_ns: int = 0,
    admission_limit: int | None = None,
    deadline_ns: int | None = None,
    arrivals: Literal["fixed", "poisson"] = "fixed",
    max_workflows: int | None = None,
    max_events: int = 1_000_000,
    trace: Trace | None = None,
) -> Prediction:
    """Estimate one counterfactual point. No files, reference data or global RNG."""
    check_ticks(seed, "seed")
    check_ticks(max_instances, "max_instances")
    if not max_instances:
        raise ValueError("max_instances must be positive")
    if timing not in ("observed", "declared"):
        raise ValueError("timing must be observed or declared")
    data = inp.features.dataset
    rate = inp.target.arrival_rate_per_s
    if (rate and (rate > 1e9 or think_ns)) or (not rate and arrivals != "fixed"):
        return unavailable(
            inp, "B3", "incompatible_arrival_or_think_time", "outside_validated_domain"
        )
    work = Workload(
        concurrency=inp.target.concurrency,
        arrival_rate=rate,
        arrivals=arrivals,
        duration_ns=data.measurement_duration_ns
        if duration_ns is None
        else duration_ns,
        warmup_ns=warmup_ns,
        drain_ns=drain_ns,
        think_ns=think_ns,
        admission_limit=admission_limit,
        deadline_ns=deadline_ns,
        max_workflows=max_workflows,
        max_events=max_events,
    )
    source = templates(inp)
    limits: tuple[str, ...] = (
        "Replay instances add no independent observations. Quantiles describe only replayed terminals.",
        "Unseen branches, hidden resources and changes in failure or retry behavior are unidentified.",
        "No SLO-safe capacity, first bottleneck or calibrated tail confidence follows from this point.",
    )
    assumptions: tuple[str, ...] = (
        "Whole workflow templates sampled uniformly with replacement on the independent B3-template-v1 stream.",
        "Observed branch choices, client outcomes and retry gaps are fixed within each template.",
        f"{arrivals} open arrivals"
        if rate
        else f"Closed population with {think_ns} ns fixed think time.",
        f"Admission limit {admission_limit}, offer limit {max_workflows}, workflow deadline {deadline_ns} ns.",
    )
    reason = None
    status: Literal["insufficient_data", "non_identifiable"] = "insufficient_data"
    specs: tuple[ServiceSpec, ...] = ()
    pools: dict[str, int] = {}
    if any(t.censored for t in source):
        reason = "censored_source_requires_complete_followup"
    elif len(source) < inp.criteria.min_completed or not source:
        reason = "insufficient_distinct_workflow_templates"
    elif min(data.measurement_duration_ns, data.cutoff_ns) < inp.criteria.min_window_ns:
        reason = "insufficient_reference_exposure"
    elif timing == "declared":
        network = _resources(inp, source)
        if isinstance(network, str):
            reason = network
            status = "non_identifiable"
            limits += (
                "Supply complete dependencies, declared workers and fixed intrinsic holds or use observed timing.",
            )
        else:
            specs, pools = network
            assumptions += (
                "Declared constant worker and pool holds replace the entire observed offer-to-end interval.",
                "Recorded parent sets are exhaustive. No extra client request gate or undeclared binding queues.",
            )
    else:
        assumptions += (
            "Observed client timings are invariant. No added queue or hidden backend work.",
        )
        if any(t.ambiguous_roots for t in source):
            limits += (
                "Delayed parentless calls retain observed offsets. Causality is ambiguous.",
            )

    # An unspecified queue cannot bind before the event guard. Never import
    # pilot population limits, backend diagnostics or original execution seeds.
    config = SimulationConfig(
        backend_id="replay",
        services=specs,
        limits=ResourceLimits(max_agents=max_instances, max_requests=max_events),
    )
    sim = Simulation(
        config,
        seed=seed,
        window=work.window,
        pool_capacities=pools,
        max_events=max_events,
    )
    replay = Replay(
        source,
        work,
        sim,
        timing,
        seed,
        max_instances,
        trace,
        {slo.service for slo in inp.criteria.service_slos},
    )
    if reason:
        return unavailable(
            inp, "B3", reason, status, assumptions=assumptions, limits=limits
        ).model_copy(update={"replay": replay.stats(reason)})
    stats = replay.run()
    if replay.stopped:
        return unavailable(
            inp, "B3", replay.stopped, "abstained", assumptions, limits
        ).model_copy(update={"replay": stats})
    if stats.incomplete:
        limits += (
            "Incomplete clients remain in outcome denominators. Mean covers terminals only and tails are withheld.",
        )
    if not stats.offered:
        limits += ("No arrivals occurred in this window. Outcome rates are undefined.",)
    hist = latency(replay.durations)

    def ms(key: str) -> float | None:
        value = hist[key]
        return value / 1e6 if value is not None else None

    point = Prediction(
        estimator="B3",
        version="1.0",
        regime=inp.features.regime,
        target=inp.target,
        status="predicted",
        assumptions=assumptions,
        validity_limits=limits,
        replay=stats,
        throughput_per_s=stats.measurement_successes * 1_000_000_000 / work.duration_ns,
        mean_ms=ms("mean_ns"),
        p50_ms=None if stats.incomplete else ms("p50_ns"),
        p95_ms=None if stats.incomplete else ms("p95_ns"),
        p99_ms=None if stats.incomplete else ms("p99_ns"),
        failure_rate=stats.failed / stats.admitted if stats.admitted else None,
        timeout_rate=stats.timed_out / stats.admitted if stats.admitted else None,
        rejection_rate=stats.rejected / stats.offered if stats.offered else None,
        retry_amplification=stats.attempts / stats.operations
        if stats.operations
        else None,
    )
    comparisons, candidates = _comparisons(inp.criteria, point, replay)
    return point.model_copy(
        update={
            "replay": stats.model_copy(update={"comparisons": comparisons}),
            "candidates": candidates,
        }
    )
