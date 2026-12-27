"""Normalize public fixture evidence and dispatch registered prediction queries."""

from collections import Counter
from pathlib import Path
from statistics import fmean
from time import perf_counter
from typing import Literal

from pydantic import Field, NonNegativeInt, PositiveInt, model_validator

from .calibration import InsufficientData, Selection, fixture_cases, measured, sample
from .config import config_hash
from .estimators import METHODS
from .estimators.static import linear_throughput
from .estimators.stochastic import Options
from .evaluation import (
    Criteria,
    Dataset,
    DeclaredLimit,
    Features,
    Load,
    NodeEvent,
    Prediction,
    Size,
)
from .fixture_observations import PublicTrace
from .pilot import Protocol, RunSlot, TopologyID, pilot_seed
from .pilot_scoring import Decision, Joint, criteria_flags, joint_slo
from .prediction_runs import Entry, Request, compute
from .schemas import Contract, ExperimentConfig, SLODefinition, WorkflowSpec


class Exposure(Contract):
    concurrency: PositiveInt
    measurement_ns: PositiveInt
    successes: NonNegativeInt

    def predict(self, target: int) -> float:
        return linear_throughput(
            self.successes * 1e9 / self.measurement_ns, self.concurrency, target
        )


class ObservationWindow(Contract):
    """The allowlisted, client-facing portion of a fixture summary."""

    run_id: str
    start_ns: NonNegativeInt
    stop_ns: PositiveInt
    drain_end_ns: PositiveInt
    offered: NonNegativeInt
    dropped: NonNegativeInt
    max_loop_lag_ms: float
    request_counts: dict[str, NonNegativeInt]
    workflow_counts: dict[str, NonNegativeInt]


class MeasurementResult(Contract):
    exposure: Exposure
    offered: NonNegativeInt
    rejected: NonNegativeInt
    admitted: NonNegativeInt
    failures: NonNegativeInt
    terminals: NonNegativeInt
    unresolved: NonNegativeInt
    drain_successes: NonNegativeInt
    spill_workflows: NonNegativeInt
    spill_attempts: NonNegativeInt
    attempts: NonNegativeInt
    initial_attempts: NonNegativeInt
    attempt_timeouts: NonNegativeInt
    mean_ms: float | None
    p95_ms: float | None
    max_loop_lag_ms: float

    @model_validator(mode="after")
    def reconcile(self) -> "MeasurementResult":
        if not (
            self.offered == self.admitted + self.rejected
            and self.admitted == self.terminals + self.unresolved
            and self.exposure.successes + self.drain_successes + self.failures
            == self.terminals
            and self.attempt_timeouts <= self.attempts
            and self.initial_attempts <= self.attempts
            and self.spill_workflows <= self.unresolved
            and (self.mean_ms is None) == (self.terminals == 0)
            and (self.p95_ms is None) == (self.terminals == 0)
        ):
            raise ValueError("inconsistent pilot measurement counts")
        return self

    @property
    def throughput(self) -> float:
        return self.exposure.successes * 1e9 / self.exposure.measurement_ns

    def verdict(self, protocol: Protocol) -> Decision:
        s = protocol.slo
        if (
            s is None
            or self.exposure.measurement_ns != duration_ns(protocol)
            or not self.offered
            or not self.admitted
            or self.unresolved
            or self.terminals < s.min_terminals
            or self.p95_ms is None
        ):
            return "unknown"
        if (
            self.failures / self.admitted > s.workflow_failure
            or self.rejected / self.offered > s.admission_rejection
        ):
            return "fail"
        return "fail" if self.p95_ms > s.latency_ms else "pass"


def duration_ns(protocol: Protocol) -> int:
    return int(protocol.measurement.duration_s * 1e9)


def cutoff_ns(protocol: Protocol, window: ObservationWindow) -> int:
    return window.stop_ns + protocol.measurement.drain_s * 10**9


def normalize(
    trace: PublicTrace, window: ObservationWindow, slot: RunSlot, protocol: Protocol
) -> MeasurementResult:
    cutoff = cutoff_ns(protocol, window)
    family = protocol.workflow_families.get(slot.topology)
    if family is not None:
        if trace.workflow_family != family or trace.instrumentation != "client_dag_v1":
            raise ValueError("unexpected observable workflow family or instrumentation")
        fixture_cases(trace)
    workflows = {w.workflow_id: w for w in trace.workflows}
    if (
        trace.run_id != window.run_id
        or window.stop_ns - window.start_ns != duration_ns(protocol)
        or window.drain_end_ns < window.stop_ns
        or len(workflows) != len(trace.workflows)
        or len({r.request_id for r in trace.requests}) != len(trace.requests)
        or window.offered != len(workflows) + window.dropped
        or dict(Counter(w.outcome for w in trace.workflows)) != window.workflow_counts
        or dict(Counter(r.outcome for r in trace.requests)) != window.request_counts
        or any(
            not window.start_ns <= w.start_ns < window.stop_ns
            or not w.start_ns <= w.end_ns <= window.drain_end_ns
            or not 0 <= w.agent_id < slot.concurrency
            for w in workflows.values()
        )
    ):
        raise ValueError(
            "incompatible cohort, identity or accounting in fixture observations"
        )
    by_agent: dict[int, int] = {}
    for w in sorted(trace.workflows, key=lambda item: item.start_ns):
        if by_agent.get(w.agent_id, 0) > w.start_ns:
            raise ValueError("overlapping workflows for one closed agent")
        by_agent[w.agent_id] = w.end_ns
    for r in trace.requests:
        owner = workflows.get(r.workflow_id)
        if (
            owner is None
            or r.agent_id != owner.agent_id
            or not owner.start_ns <= r.offered_ns <= r.terminal_ns <= owner.end_ns
            or r.sent_ns is not None
            and not r.offered_ns <= r.sent_ns <= r.terminal_ns
        ):
            raise ValueError("attempt outside its fixture workflow")
    terminals = [
        w for w in trace.workflows if w.end_ns <= cutoff and w.outcome != "incomplete"
    ]
    attempts = [r for r in trace.requests if r.offered_ns <= cutoff]
    latencies = sorted((w.end_ns - w.start_ns) / 1e6 for w in terminals)
    rank = (95 * len(latencies) + 99) // 100
    return MeasurementResult(
        exposure=Exposure(
            concurrency=slot.concurrency,
            measurement_ns=duration_ns(protocol),
            successes=sum(
                w.outcome == "ok" and w.end_ns <= window.stop_ns for w in terminals
            ),
        ),
        offered=window.offered,
        rejected=window.dropped,
        admitted=len(workflows),
        failures=sum(w.outcome == "failed" for w in terminals),
        terminals=len(terminals),
        unresolved=len(workflows) - len(terminals),
        drain_successes=sum(
            w.outcome == "ok" and w.end_ns > window.stop_ns for w in terminals
        ),
        spill_workflows=sum(w.end_ns > cutoff for w in workflows.values()),
        spill_attempts=sum(r.terminal_ns > cutoff for r in trace.requests),
        attempts=len(attempts),
        initial_attempts=sum(r.attempt == 1 for r in attempts),
        attempt_timeouts=sum(
            r.outcome == "timeout" and r.terminal_ns <= cutoff for r in attempts
        ),
        mean_ms=fmean(latencies) if latencies else None,
        p95_ms=latencies[rank - 1] if latencies else None,
        max_loop_lag_ms=window.max_loop_lag_ms,
    )


def calibration(
    observations: Path,
    window: ObservationWindow,
    protocol: Protocol,
    slot: RunSlot,
    *,
    sparse: bool = False,
) -> dict[Size, tuple[Dataset, Selection]]:
    obs = measured(observations, sparse=sparse)
    if (
        slot.phase != "calibration"
        or slot.concurrency != 1
        or obs.run_id != window.run_id
    ):
        raise ValueError("calibration adapter requires registered public N=1 source")
    seed = pilot_seed(protocol, "calibration_sample", str(slot.seed))
    choices: dict[Size, tuple[Dataset, Selection]] = {}
    for size in protocol.design.calibration_sizes:
        if len(obs.cases) < size:
            break
        try:
            choices[size] = sample(
                obs,
                size,
                seed,
                window.start_ns,
                window.stop_ns,
                cutoff_ns(protocol, window),
            )
        except InsufficientData:
            if not protocol.workflow_families:
                raise
            break
    return choices


class Declarations(Contract):
    provenance: Literal["controlled_generator_declaration"] = (
        "controlled_generator_declaration"
    )
    limits: tuple[DeclaredLimit, ...]
    workflow: WorkflowSpec


def controlled(cfg: ExperimentConfig) -> Declarations:
    # Public fixture IDs encode node position. Align the registered graph with
    # that encoding without adding future outcome or branch probabilities.
    graph = cfg.workflow
    invoice = graph.workflow_id == "invoice"
    aliases = {
        node.node_id: f"n{i}" if invoice else node.node_id
        for i, node in enumerate(graph.nodes)
    }
    nodes = tuple(
        node.model_copy(
            update={
                "node_id": aliases[node.node_id],
                "depends_on": tuple(aliases[p] for p in node.depends_on),
            }
        )
        for node in graph.nodes
    )
    workflow = WorkflowSpec.model_validate(
        {
            **graph.model_dump(),
            "entry_node": aliases[graph.entry_node],
            "nodes": tuple(n.model_dump() for n in nodes),
        }
    )
    limits = tuple(
        DeclaredLimit(
            service=s.service_id,
            workers=s.worker_count,
            holding_time_ns=int(s.service_time_ms * 1e6),
            source="deployment_specification",
            shared_pool=s.shared_pool if not invoice else None,
            shared_capacity=s.worker_count if s.shared_pool and not invoice else None,
            queue_limit=s.queue_limit if not invoice else None,
            rate_per_s=s.rate_limit_per_s if not invoice else None,
        )
        for s in cfg.simulation.services
    )
    return Declarations(limits=limits, workflow=workflow)


def gray_features(dataset: Dataset, declarations: Declarations) -> Features:
    """Infer one branch decision from completed observable paths and the declared DAG."""
    if declarations.workflow.workflow_id != "invoice":
        return Features(
            regime="gray",
            dataset=dataset,
            declared=declarations.limits,
            declared_workflow=declarations.workflow,
        )
    (branch,) = (node for node in declarations.workflow.nodes if node.branch_rule)
    (dependency,) = branch.depends_on
    rows = []
    for w in dataset.workflows:
        doc = next(
            (
                a
                for a in w.attempts
                if a.operation == dependency and a.outcome == "completed"
            ),
            None,
        )
        taken = any(a.operation == branch.node_id for a in w.attempts)
        nodes = w.nodes
        if doc and doc.end_ns is not None and (taken or w.outcome == "successful"):
            nodes = (
                *nodes,
                NodeEvent(
                    node=branch.node_id, time_ns=doc.end_ns, kind="branch", value=taken
                ),
            )
        rows.append(w.model_copy(update={"nodes": nodes}))
    view = Dataset.model_validate(
        {**dataset.model_dump(), "workflows": tuple(w.model_dump() for w in rows)}
    )
    return Features(
        regime="gray",
        dataset=view,
        declared=declarations.limits,
        declared_workflow=declarations.workflow,
    )


type Method = Literal["B0", "B1", "B2", "B3", "B4"]
type Arm = Literal["black", "gray"]


class Query(Contract):
    topology: TopologyID
    batch: PositiveInt
    concurrency: PositiveInt
    size: Size | None
    method: Method
    regime: Arm
    trace_arm: Literal["rich", "sparse"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @property
    def projection(self) -> str:
        return f"features-{self.size}-{self.regime}" + (
            "-sparse" if self.trace_arm == "sparse" else ""
        )

    @property
    def key(self) -> str:
        return (
            f"{self.topology}.{self.batch}.{self.concurrency}.{self.size or 'exposure'}.{self.method}.{self.regime}"
            + (f".{self.trace_arm}" if self.trace_arm else "")
        )


def queries(
    slot: RunSlot,
    points: tuple[int, ...],
    sizes: tuple[Size, ...],
    *,
    operational_only: bool = False,
    broader: bool = False,
) -> tuple[Query, ...]:
    sampled: tuple[Method, ...] = ("B1", "B2", "B3", "B4")
    arms: tuple[Arm, ...] = ("black", "gray")
    modes: list[tuple[Size | None, Method, Arm]] = [(None, "B0", "black")]
    if operational_only:
        modes.extend(((25, "B3", "gray"), (25, "B4", "gray")))
    else:
        modes.extend(
            (size, method, arm) for size in sizes for method in sampled for arm in arms
        )
    result = tuple(
        Query(
            topology=slot.topology,
            batch=slot.block,
            concurrency=n,
            size=size,
            method=method,
            regime=regime,
        )
        for n in points
        for size, method, regime in modes
    )
    if broader:
        result += tuple(
            Query(
                topology=slot.topology,
                batch=slot.block,
                concurrency=n,
                size=25,
                method="B4",
                regime="black",
                trace_arm=arm,
            )
            for n in points
            if n == (32 if len(points) == 1 else 8)
            for arm in ("rich", "sparse")
        )
    return result


def forecast(
    protocol: Protocol,
    query: Query,
    exposure: Exposure | None,
    features: Features | None,
    seed: int,
) -> Entry:
    started = perf_counter()
    target = Load(concurrency=query.concurrency)
    if query.method == "B0" or features is None:
        value = (
            exposure.predict(query.concurrency)
            if query.method == "B0" and exposure
            else None
        )
        return Entry(
            throughput_kind="bound" if query.method == "B1" else "forecast",
            seconds=perf_counter() - started,
            prediction=Prediction(
                estimator=query.method,
                version=METHODS[query.method].version,
                regime=query.regime,
                target=target,
                status="predicted" if value is not None else "insufficient_data",
                reasons=() if value is not None else ("calibration_unavailable",),
                throughput_per_s=value,
                assumptions=("Exhaustive in-window public successes at N=1",)
                if value is not None
                else (),
                validity_limits=("Linear scaling assumes no saturation",)
                if value is not None
                else (),
            ),
        )
    if (
        features.dataset.origin != "measured_local"
        or features.regime != query.regime
        or features.dataset.size != query.size
    ):
        raise ValueError("incompatible measured calibration projection")
    simulation = (
        Options(
            seed=seed,
            repetitions=protocol.monte_carlo_repetitions if query.method == "B4" else 1,
            duration_ns=duration_ns(protocol),
            drain_ns=protocol.measurement.drain_s * 10**9,
            max_events=protocol.budget.max_events_per_realization,
            max_workflows=protocol.budget.max_offers_per_realization,
        )
        if query.method in ("B3", "B4")
        else None
    )
    slo = protocol.slo
    # Existing estimators use this minimum for source size as well. Apply the
    # registered terminal minimum independently to output windows in decision().
    criteria = (
        Criteria(
            slo=SLODefinition(
                latency_percentile=0.95,
                latency_limit_ms=slo.latency_ms,
                error_rate_limit=slo.workflow_failure,
                quality_floor=0,
            ),
            violation_probability=slo.max_simulated_violation_fraction,
            timeout_limit=1,
            admission_rejection_limit=slo.admission_rejection,
            min_window_ns=duration_ns(protocol),
            min_completed=1,
            min_repetitions=slo.min_b4_repetitions if query.method == "B4" else 1,
            max_backlog_growth_per_s=None,
        )
        if slo
        else None
    )
    req = Request(
        action="run",
        methods=(query.method,),
        targets=(target,),
        features_digest=config_hash(features),
        origin=features.dataset.origin,
        regime=features.regime,
        sources=features.dataset.size,
        censored=sum(
            w.outcome in (None, "incomplete") for w in features.dataset.workflows
        ),
        reference_concurrency=None,
        window_ns=features.dataset.measurement_duration_ns,
        cutoff_ns=features.dataset.cutoff_ns,
        declarations=tuple(f"{d.service}/{d.source}" for d in features.declared),
        criteria=criteria,
        simulation=simulation,
        replay_timing="declared" if query.regime == "gray" else "observed",
    )
    return compute(req, features).entries[0]


def decision(entry: Entry, protocol: Protocol) -> Joint:
    p = entry.prediction
    slo = protocol.slo
    if slo is None or p.status != "predicted":
        return Joint(eligible=0)
    if p.replay:
        r = p.replay
        flags = criteria_flags(
            slo,
            eligible=r.measurement_ns == duration_ns(protocol)
            and not r.incomplete
            and not r.cancelled
            and not r.timed_out
            and r.latency_samples >= slo.min_terminals
            and r.offered < protocol.budget.max_offers_per_realization,
            p95=p.p95_ms,
            failures=r.failed,
            admitted=r.admitted,
            rejected=r.rejected,
            offered=r.offered,
        )
        return joint_slo([flags], 1, 0)
    if p.monte_carlo:
        return joint_slo(
            (
                criteria_flags(
                    slo,
                    eligible=r.termination == "horizon"
                    and r.measurement_ns == duration_ns(protocol)
                    and not any(
                        r.counts[k] for k in ("incomplete", "cancelled", "timed_out")
                    )
                    and r.counts["successful"] + r.counts["failed"] >= slo.min_terminals
                    and r.counts["offered"]
                    < protocol.budget.max_offers_per_realization,
                    p95=r.metrics.get("p95_ms"),
                    failures=r.counts["failed"],
                    admitted=r.counts["admitted"],
                    rejected=r.counts["rejected"],
                    offered=r.counts["offered"],
                )
                for r in p.monte_carlo.repetitions
            ),
            slo.min_b4_repetitions,
            slo.max_simulated_violation_fraction,
        )
    return Joint(eligible=0)
