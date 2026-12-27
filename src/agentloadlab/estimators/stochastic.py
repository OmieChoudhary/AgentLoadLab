"""B4 repeated virtual executions of one fixed fitted model."""

from collections import Counter
from functools import partial
from statistics import fmean
from typing import Any

from ..evaluation import Criteria, EstimatorInput, Prediction
from ..monte_carlo import MonteCarlo, Pressure, Realization, describe
from ..randomness import derive_seed, random_stream
from ..schemas import ExperimentConfig, ResourceLimits, ServiceSpec, SimulationConfig
from ..simulation import Demand, StopReason
from ..simulation.workflows import Sink, WorkflowSimulation
from ..simulation.workload import latency
from .common import unavailable
from .stochastic_model import DEFAULT, Model, Options, Timing, Unsupported, fit

__all__ = ["Model", "Options", "estimate", "fit"]


def empirical(values: tuple[int, ...], seed: int, request: str) -> int:
    if not values or min(values) < 0:
        raise ValueError("need nonnegative observations")
    return random_stream(seed, "latency", request).choice(values)


def _delay(timings: dict[str, Timing], seed: int, p: float, request: str) -> int:
    wid, op, _ = request.split("/")
    t = timings[op]
    # Same addressed latent decision as WorkflowSimulation.missing.
    route = random_stream(seed, "workflow", wid, "receipt").random() < p
    conditional = t.when_true if route else t.when_false
    return empirical(
        conditional if len(conditional) >= 2 else t.response_ns, seed, request
    )


def _scenario(
    model: Model, criteria: Criteria, seed: int, sink: Sink | None
) -> WorkflowSimulation:
    demands: dict[str, Demand] = {}
    pools: dict[str, int] = {}
    work = model.work
    if model.resources:
        specs = tuple(r.spec for r in model.resources)
        for r in model.resources:
            if r.intrinsic_ns:
                demands[r.spec.service_id] = partial(empirical, r.intrinsic_ns, seed)
            if r.spec.shared_pool and r.pool_capacity:
                pools[r.spec.shared_pool] = r.pool_capacity
    else:
        # Delay stations have enough permits for every possible processed offer.
        timings = {t.operation: t for t in model.timings}
        names = sorted({t.service for t in model.timings})
        specs = tuple(
            ServiceSpec(service_id=s, worker_count=work.max_events, service_time_ms=0)
            for s in names
        )
        for name in names:
            demands[name] = partial(_delay, timings, seed, work.missing_probability)
    cap = max(work.concurrency or 1, work.admission_limit or work.max_workflows or 1)
    network = SimulationConfig(
        backend_id="conditional",
        services=specs,
        limits=ResourceLimits(max_agents=cap, max_requests=model.request_slots),
    )
    config = ExperimentConfig(
        schema_version="1.0",
        seed=seed,
        workflow=model.workflow,
        simulation=network,
        slo=criteria.slo,
    )
    return WorkflowSimulation(
        config, work, sink, demands=demands, pool_capacities=pools
    )


def _record(
    model: Model, criteria: Criteria, seed: int, index: int, row: dict[str, Any]
) -> Realization:
    counts = row["counts"]
    admitted = counts["admitted"]
    ok = row["termination"] == StopReason.HORIZON
    metrics: dict[str, float | None] = {}
    checks: dict[str, bool | None] = {}
    pressure = []
    if model.resources:
        for kind in ("services", "pools"):
            for name, s in sorted(row[kind].items()):
                pressure.append(
                    Pressure(
                        resource=f"{kind}.{name}",
                        utilization=s["utilization"],
                        queue_depth=s["mean_queue_depth"]
                        if kind == "services"
                        else None,
                        busy_ns=s["busy_ns"],
                        peak=s["peak_active"],
                    )
                )
    if ok:
        metrics.update(
            throughput_per_s=row["throughput_per_s"],
            success_rate=row["success_rate"],
            failure_rate=counts["failed"] / admitted if admitted else None,
            timeout_rate=counts["timed_out"] / admitted if admitted else None,
            rejection_rate=counts["rejected"] / counts["offered"]
            if counts["offered"]
            else None,
            retry_amplification=row["retry_amplification"],
        )
        for key in ("mean", "p50", "p95", "p99"):
            ns = row["latency"][key + "_ns"]
            metrics[key + "_ms"] = (
                ns / 1e6
                if ns is not None and (key == "mean" or not counts["incomplete"])
                else None
            )
        for usage in pressure:
            metrics[usage.resource + ".utilization"] = usage.utilization
            if usage.queue_depth is not None:
                metrics[usage.resource + ".queue"] = usage.queue_depth
        eligible = (
            not counts["incomplete"]
            and row["measurement_ns"] >= criteria.min_window_ns
            and row["latency"]["count"] >= criteria.min_completed
        )
        for metric, threshold in (
            (
                "p95_ms" if criteria.slo.latency_percentile == 0.95 else "p99_ms",
                criteria.slo.latency_limit_ms,
            ),
            ("failure_rate", criteria.slo.error_rate_limit),
            ("timeout_rate", criteria.timeout_limit),
            ("rejection_rate", criteria.admission_rejection_limit),
        ):
            value = metrics[metric]
            checks[metric] = (
                value > threshold if eligible and value is not None else None
            )
        for slo in criteria.service_slos:
            service = row["services"].get(slo.service)
            ns = (
                service["attempt_latency"][f"p{slo.percentile}_ns"] if service else None
            )
            checks[f"service.{slo.service}.p{slo.percentile}"] = (
                ns / 1e6 > slo.response_limit_ms
                if eligible and ns is not None and not counts["attempt_cancelled"]
                else None
            )
    return Realization(
        index=index,
        seed=seed,
        termination=row["termination"].value,
        events=row["events"],
        measurement_ns=row["measurement_ns"],
        counts=counts,
        peak_agents=row["peak_agents"],
        peak_backend=row["peak_backend_execution"] if model.resources else None,
        pressure=tuple(pressure),
        metrics=metrics,
        violations=checks,
    )


def aggregate(
    source: int, seed: int, rows: tuple[Realization, ...], pooled: Counter[int]
) -> MonteCarlo:
    if not rows:
        raise ValueError("at least one repetition required")
    failed = sum(r.termination != StopReason.HORIZON for r in rows)
    variation = {}
    frequencies: dict[str, float | None] = {}
    if not failed:
        for key in rows[0].metrics:
            values = [x for r in rows if (x := r.metrics.get(key)) is not None]
            variation[key] = describe(values) if len(values) == len(rows) else None
        for key in rows[0].violations:
            flags = [x for r in rows if (x := r.violations.get(key)) is not None]
            frequencies[key] = fmean(flags) if len(flags) == len(rows) else None
    tail = (
        latency(pooled)["p95_ns"]
        if not failed and not any(r.counts["incomplete"] for r in rows)
        else None
    )
    return MonteCarlo(
        source_workflows=source,
        root_seed=seed,
        requested=len(rows),
        completed=len(rows) - failed,
        failed=failed,
        repetitions=rows,
        variation=variation,
        violation_frequency=frequencies,
        pooled_p95_ms=tail / 1e6 if tail is not None else None,
    )


def _emit(
    trace: Sink, index: int, resources: bool, channel: str, row: dict[str, Any]
) -> None:
    if resources or channel != "backend":
        trace(channel, {**row, "repetition": index})


def estimate(
    inp: EstimatorInput, *, options: Options = DEFAULT, trace: Sink | None = None
) -> Prediction:
    try:
        model = fit(inp, options)
    except Unsupported as exc:
        return unavailable(
            inp,
            "B4",
            str(exc),
            "insufficient_data"
            if str(exc).startswith(("censored", "insufficient"))
            else "non_identifiable",
        )
    rows = []
    pooled: Counter[int] = Counter()
    for i in range(options.repetitions):
        seed = derive_seed(options.seed, "monte_carlo", "B4-v1", str(i))
        try:
            sink = partial(_emit, trace, i, bool(model.resources)) if trace else None
            sim = _scenario(model, inp.criteria, seed, sink)
        except ValueError as exc:
            return unavailable(
                inp,
                "B4",
                "unsupported_scenario",
                "outside_validated_domain",
                limits=(str(exc),),
            )
        result = sim.run()
        rows.append(_record(model, inp.criteria, seed, i, result))
        pooled.update(sim.workflow_latency)
    report = aggregate(model.source_workflows, options.seed, tuple(rows), pooled)
    assumptions = (
        "Fixed model across independent seeded realizations. Arithmetic means of repetition metrics.",
        "Declared resource contention"
        if model.resources
        else "Unconstrained empirical response delays",
    )
    if report.failed:
        return unavailable(
            inp,
            "B4",
            "simulation_guard_termination",
            "failed",
            assumptions,
            model.limitations,
        ).model_copy(update={"monte_carlo": report})

    def mean(name: str) -> float | None:
        value = report.variation.get(name)
        return value.mean if value else None

    candidates = tuple(
        sorted(
            {
                k.rsplit(".", 1)[0]
                for k, v in report.violation_frequency.items()
                if k.startswith("service.")
                and report.completed >= inp.criteria.min_repetitions
                and v is not None
                and v > inp.criteria.violation_probability
            }
        )
    )
    return Prediction(
        estimator="B4",
        version="1.0",
        regime=model.regime,
        target=inp.target,
        status="predicted",
        assumptions=assumptions,
        validity_limits=model.limitations
        + (
            ("Below requested repetition minimum. No resource classification.",)
            if report.completed < inp.criteria.min_repetitions
            else ()
        ),
        throughput_per_s=mean("throughput_per_s"),
        mean_ms=mean("mean_ms"),
        p50_ms=mean("p50_ms"),
        p95_ms=mean("p95_ms"),
        p99_ms=mean("p99_ms"),
        failure_rate=mean("failure_rate"),
        timeout_rate=mean("timeout_rate"),
        rejection_rate=mean("rejection_rate"),
        retry_amplification=mean("retry_amplification"),
        candidates=candidates,
        monte_carlo=report,
    )
