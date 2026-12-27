"""Versioned feature, query, prediction and independent reference contracts."""

from typing import Literal, Self

from pydantic import (
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    model_validator,
)

from .monte_carlo import MonteCarlo
from .schemas import (
    Contract,
    Id,
    Probability,
    ResourceLimits,
    ServiceSpec,
    SLODefinition,
    WorkflowSpec,
)
from .simulation.workload import Workload

type Origin = Literal["measured_local", "simulated"]
type Regime = Literal["black", "gray", "white"]
type Size = Literal[5, 10, 25]


class Attempt(Contract):
    operation: Id
    number: PositiveInt
    service: Id
    parents: tuple[Id, ...]
    offered_ns: NonNegativeInt
    sent_ns: NonNegativeInt | None
    end_ns: NonNegativeInt | None
    outcome: (
        Literal[
            "completed",
            "failed",
            "timed_out",
            "rejected",
            "cancelled",
            "connection_error",
            "incomplete",
        ]
        | None
    )

    @model_validator(mode="after")
    def times(self) -> Self:
        if (
            (self.outcome is None) != (self.end_ns is None)
            or (self.sent_ns is not None and self.sent_ns < self.offered_ns)
            or (
                self.end_ns is not None
                and self.end_ns
                < (self.sent_ns if self.sent_ns is not None else self.offered_ns)
            )
        ):
            raise ValueError("inconsistent attempt times/outcome")
        return self


class NodeEvent(Contract):
    node: Id
    time_ns: NonNegativeInt
    kind: Literal["ready", "branch", "resolved"]
    value: Literal["successful", "failed"] | bool | None = None

    @model_validator(mode="after")
    def payload(self) -> Self:
        if (
            self.kind == "ready"
            and self.value is not None
            or self.kind == "branch"
            and type(self.value) is not bool
            or self.kind == "resolved"
            and self.value not in ("successful", "failed")
        ):
            raise ValueError("invalid node observation")
        return self


class Case(Contract):
    workflow: NonNegativeInt
    agent: NonNegativeInt
    start_ns: NonNegativeInt
    end_ns: NonNegativeInt | None
    outcome: (
        Literal["successful", "failed", "timed_out", "incomplete", "cancelled"] | None
    )
    trace_active_at_start: NonNegativeInt | None = None
    attempts: tuple[Attempt, ...]
    nodes: tuple[NodeEvent, ...]

    @model_validator(mode="after")
    def chronology(self) -> Self:
        if (
            (self.end_ns is None) != (self.outcome is None)
            or self.end_ns is not None
            and self.start_ns > self.end_ns
        ):
            raise ValueError("invalid workflow terminal")
        previous: dict[str, Attempt] = {}
        for a in self.attempts:
            last = previous.get(a.operation)
            if (
                a.number != (last.number + 1 if last else 1)
                or last
                and (
                    last.service != a.service
                    or last.end_ns is None
                    or last.end_ns > a.offered_ns
                    or last.outcome == "completed"
                )
            ):
                raise ValueError("invalid retry family")
            if len(set(a.parents)) != len(a.parents) or any(
                p == a.operation
                or p not in previous
                or previous[p].outcome != "completed"
                or (previous[p].end_ns or 0) > a.offered_ns
                for p in a.parents
            ):
                raise ValueError("missing or unresolved parent operation")
            if a.offered_ns < self.start_ns or (
                self.end_ns is not None and (a.end_ns is None or a.end_ns > self.end_ns)
            ):
                raise ValueError("attempt outside workflow")
            previous[a.operation] = a
        if any(
            n.time_ns < self.start_ns
            or self.end_ns is not None
            and n.time_ns > self.end_ns
            for n in self.nodes
        ):
            raise ValueError("node outside workflow")
        return self


class Dataset(Contract):
    origin: Origin
    size: Size
    measurement_duration_ns: PositiveInt
    cutoff_ns: NonNegativeInt
    reference_concurrency: NonNegativeFloat | None = None
    workflows: tuple[Case, ...]

    @model_validator(mode="after")
    def membership(self) -> Self:
        if len(self.workflows) != self.size or [
            w.workflow for w in self.workflows
        ] != list(range(self.size)):
            raise ValueError("expected distinct locally numbered workflows")
        for w in self.workflows:
            times = [w.start_ns, w.end_ns, *[n.time_ns for n in w.nodes]]
            for a in w.attempts:
                times.extend((a.offered_ns, a.sent_ns, a.end_ns))
            if w.start_ns >= self.measurement_duration_ns or any(
                t is not None and t > self.cutoff_ns for t in times
            ):
                raise ValueError("observation outside window/cutoff")
        return self


class DeclaredLimit(Contract):
    service: Id
    workers: PositiveInt | None = None
    # An explicitly justified, fixed holding demand for one visit. Never a
    # projection of the observed round trip or a fitted distribution.
    holding_time_ns: PositiveInt | None = None
    intrinsic_samples_ns: tuple[PositiveInt, ...] = ()
    failure_probability: Probability | None = None
    queue_limit: NonNegativeInt | None = None
    rate_per_s: PositiveFloat | None = None
    shared_pool: Id | None = None
    shared_capacity: PositiveInt | None = None
    source: Literal["operator_declaration", "deployment_specification"]

    @model_validator(mode="after")
    def supplied(self) -> Self:
        if self.intrinsic_samples_ns and self.holding_time_ns:
            raise ValueError("choose one intrinsic demand model")
        if all(
            v is None
            for v in (
                self.workers,
                self.holding_time_ns,
                self.intrinsic_samples_ns or None,
                self.failure_probability,
                self.queue_limit,
                self.rate_per_s,
                self.shared_pool,
                self.shared_capacity,
            )
        ):
            raise ValueError("empty declaration")
        if self.shared_capacity is not None and self.shared_pool is None:
            raise ValueError("shared capacity requires a pool identity")
        return self


class WhiteModel(Contract):
    source: Literal["declared_simulation_model"]
    workflow: WorkflowSpec
    services: tuple[ServiceSpec, ...]
    limits: ResourceLimits
    workload: Workload


class Features(Contract):
    regime: Regime
    dataset: Dataset
    declared: tuple[DeclaredLimit, ...] = ()
    model: WhiteModel | None = None
    declared_workflow: WorkflowSpec | None = None
    declared_missing_probability: Probability | None = None

    @model_validator(mode="after")
    def access(self) -> Self:
        if self.regime != "gray" and (
            self.declared_workflow or self.declared_missing_probability is not None
        ):
            raise ValueError("workflow declarations require gray regime")
        if (
            self.regime == "black"
            and self.declared
            or (self.regime == "white") != (self.model is not None)
        ):
            raise ValueError("metadata forbidden or missing for information regime")
        if self.model and self.dataset.origin != "simulated":
            raise ValueError("white model requires simulated origin")
        if len({d.service for d in self.declared}) != len(self.declared):
            raise ValueError("duplicate service declaration")
        pools: dict[str, int] = {}
        for d in self.declared:
            if (
                d.shared_pool is not None
                and d.shared_capacity is not None
                and pools.setdefault(d.shared_pool, d.shared_capacity)
                != d.shared_capacity
            ):
                raise ValueError("conflicting shared pool capacities")
        return self


class Load(Contract):
    workload_family: Literal["invoice"] = "invoice"
    concurrency: PositiveInt | None = None
    arrival_rate_per_s: PositiveFloat | None = None

    @model_validator(mode="after")
    def mode(self) -> Self:
        if (self.concurrency is None) == (self.arrival_rate_per_s is None):
            raise ValueError("supply exactly one workload axis")
        return self


class ServiceSLO(Contract):
    service: Id
    percentile: Literal[95, 99]
    response_limit_ms: PositiveFloat


class Criteria(Contract):
    service_slos: tuple[ServiceSLO, ...] = ()
    slo: SLODefinition
    violation_probability: Probability
    timeout_limit: Probability
    admission_rejection_limit: Probability
    min_window_ns: PositiveInt
    min_completed: PositiveInt
    min_repetitions: PositiveInt
    # Explicit null records that a separate backlog criterion was disabled.
    max_backlog_growth_per_s: NonNegativeFloat | None


class EstimatorInput(Contract):
    features: Features
    target: Load
    criteria: Criteria


class Bounds(Contract):
    lower: NonNegativeFloat | None
    upper: NonNegativeFloat | None

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.lower is self.upper is None or (
            self.lower is not None
            and self.upper is not None
            and self.lower > self.upper
        ):
            raise ValueError("invalid bounds")
        return self


class ReplayComparison(Contract):
    """A supported single-window comparison, never an SLO pass certificate."""

    metric: Id
    observed: NonNegativeFloat | None
    limit: NonNegativeFloat

    @property
    def exceeded(self) -> bool | None:
        return None if self.observed is None else self.observed > self.limit


class ReplayStats(Contract):
    """B3 accounting, kept separate from estimates and confidence metadata."""

    timing: Literal["observed", "declared"]
    replay_seed: NonNegativeInt
    source_workflows: NonNegativeInt
    censored_sources: NonNegativeInt
    distinct_drawn: NonNegativeInt
    warmup_ns: NonNegativeInt
    measurement_ns: PositiveInt
    drain_ns: NonNegativeInt
    offered: NonNegativeInt
    admitted: NonNegativeInt
    rejected: NonNegativeInt
    successful: NonNegativeInt
    failed: NonNegativeInt
    timed_out: NonNegativeInt
    cancelled: NonNegativeInt
    incomplete: NonNegativeInt
    measurement_completions: NonNegativeInt
    measurement_successes: NonNegativeInt
    drain_completions: NonNegativeInt
    drain_successes: NonNegativeInt
    latency_samples: NonNegativeInt
    operations: NonNegativeInt
    attempts: NonNegativeInt
    peak_active: NonNegativeInt
    peak_backend: NonNegativeInt | None
    events: NonNegativeInt
    termination: Id
    comparisons: tuple[ReplayComparison, ...] = ()

    @model_validator(mode="after")
    def reconcile(self) -> Self:
        terminal = self.successful + self.failed + self.timed_out + self.cancelled
        if (
            self.offered != self.admitted + self.rejected
            or self.admitted != terminal + self.incomplete
            or self.censored_sources > self.source_workflows
            or self.distinct_drawn > min(self.source_workflows, self.admitted)
            or self.operations > self.attempts
            or self.peak_active > self.admitted
            or self.latency_samples > terminal
            or self.measurement_successes > self.measurement_completions
            or self.drain_successes > self.drain_completions
            or self.measurement_completions + self.drain_completions > terminal
            or self.measurement_successes + self.drain_successes > self.successful
            or self.timing == "observed"
            and self.peak_backend is not None
        ):
            raise ValueError("inconsistent replay accounting")
        return self


class Prediction(Contract):
    estimator: Id
    version: Id
    regime: Regime
    target: Load
    status: Literal[
        "predicted",
        "insufficient_data",
        "non_identifiable",
        "outside_validated_domain",
        "abstained",
        "failed",
    ]
    reasons: tuple[Id, ...] = ()
    assumptions: tuple[str, ...]
    validity_limits: tuple[str, ...]
    capacity: NonNegativeFloat | None = None
    capacity_interval: Bounds | None = None
    nominal_coverage: Probability | None = None
    throughput_per_s: NonNegativeFloat | None = None
    mean_ms: NonNegativeFloat | None = None
    p50_ms: NonNegativeFloat | None = None
    p95_ms: NonNegativeFloat | None = None
    p99_ms: NonNegativeFloat | None = None
    failure_rate: Probability | None = None
    timeout_rate: Probability | None = None
    rejection_rate: Probability | None = None
    retry_amplification: NonNegativeFloat | None = None
    candidates: tuple[Id, ...] = ()
    replay: ReplayStats | None = None
    monte_carlo: MonteCarlo | None = None

    @model_validator(mode="after")
    def available(self) -> Self:
        values = (
            self.capacity,
            self.capacity_interval,
            self.throughput_per_s,
            self.mean_ms,
            self.p50_ms,
            self.p95_ms,
            self.p99_ms,
            self.failure_rate,
            self.timeout_rate,
            self.rejection_rate,
            self.retry_amplification,
        )
        has = any(x is not None for x in values) or bool(self.candidates)
        if (
            has != (self.status == "predicted")
            or (not has and not self.reasons)
            or self.nominal_coverage is not None
            and not self.capacity_interval
        ):
            raise ValueError("prediction status conflicts with supplied estimates")
        return self


class Resource(Contract):
    kind: Literal["service", "shared_pool", "admission", "generator", "event_loop"]
    identity: Id


class ReferenceLabel(Contract):
    status: Literal[
        "correlated",
        "suspected",
        "intervention_supported",
        "ambiguous",
        "multiple",
        "unidentified",
    ]
    resources: tuple[Resource, ...]
    evidence: tuple[str, ...]
    intervention_id: Id | None = None

    @model_validator(mode="after")
    def support(self) -> Self:
        if (
            not self.evidence
            or (self.status == "unidentified") != (not self.resources)
            or self.status == "multiple"
            and len(set(self.resources)) < 2
            or self.status == "intervention_supported"
            and not self.intervention_id
        ):
            raise ValueError("label lacks supporting evidence")
        return self


class ReferencePoint(Contract):
    load: Load
    repetition: Id
    throughput_per_s: NonNegativeFloat | None
    p95_ms: NonNegativeFloat | None
    p99_ms: NonNegativeFloat | None
    measurement_ns: NonNegativeInt
    observed_terminals: NonNegativeInt
    admitted: NonNegativeInt
    failed: NonNegativeInt
    timed_out: NonNegativeInt
    rejected_offers: NonNegativeInt
    incomplete: NonNegativeInt
    verdict: Literal["pass", "fail", "indeterminate"]
    violated_slos: tuple[Id, ...]

    @model_validator(mode="after")
    def observations(self) -> Self:
        if (
            self.observed_terminals + self.incomplete != self.admitted
            or self.failed + self.timed_out + self.incomplete > self.admitted
            or (self.verdict == "fail") != bool(self.violated_slos)
        ):
            raise ValueError("inconsistent reference counts or verdict")
        return self


class EmpiricalReference(Contract):
    origin: Literal["measured_local"]
    criteria: Criteria
    points: tuple[ReferencePoint, ...]
    status: Literal["bracketed", "right_censored", "left_censored", "indeterminate"]
    capacity_bounds: Bounds | None
    label: ReferenceLabel
    limitations: tuple[str, ...]

    @model_validator(mode="after")
    def crossing(self) -> Self:
        points = self.points
        if (
            not points
            or len({(p.load, p.repetition) for p in points}) != len(points)
            or len({p.load.concurrency is None for p in points}) != 1
        ):
            raise ValueError("empty, duplicate or mixed-axis reference")
        b = self.capacity_bounds
        if (self.status == "indeterminate") != (b is None):
            raise ValueError("unresolved references require unavailable bounds")
        if b:
            levels: dict[float, list[ReferencePoint]] = {}
            for point in points:
                axis = (
                    point.load.concurrency
                    if point.load.concurrency is not None
                    else point.load.arrival_rate_per_s
                )
                assert axis is not None
                levels.setdefault(axis, []).append(point)
            safe: list[float] = []
            unsafe: list[float] = []
            for level, repeats in sorted(levels.items()):
                if len(repeats) < self.criteria.min_repetitions or any(
                    p.measurement_ns < self.criteria.min_window_ns
                    or p.observed_terminals < self.criteria.min_completed
                    or p.verdict == "indeterminate"
                    for p in repeats
                ):
                    raise ValueError("insufficient evidence for a resolved crossing")
                fraction = sum(p.verdict == "fail" for p in repeats) / len(repeats)
                (
                    unsafe if fraction > self.criteria.violation_probability else safe
                ).append(level)
            if (
                safe
                and unsafe
                and max(safe) >= min(unsafe)
                or b.lower != max(safe, default=None)
                or b.upper != min(unsafe, default=None)
                or (self.status == "left_censored") != (not safe)
                or (self.status == "right_censored") != (not unsafe)
            ):
                raise ValueError("capacity bounds conflict with observed crossing")
        return self
