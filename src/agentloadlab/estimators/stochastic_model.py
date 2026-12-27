"""Fit B4 from allowlisted features. No artifact or configuration readers."""

from collections import Counter, defaultdict
from typing import Literal, Self

from pydantic import Field, NonNegativeInt, PositiveInt, model_validator

from ..evaluation import EstimatorInput, Regime
from ..schemas import (
    BRANCH_RULES,
    POSITIVE_BRANCH_RULES,
    Contract,
    Id,
    Probability,
    ServiceSpec,
    TaskSpec,
    WorkflowSpec,
)
from ..simulation.workload import Workload
from .replay_templates import ReplayTemplate, templates

type Origin = Literal[
    "observed", "derived", "declared", "estimated", "assumed", "unknown"
]


class Options(Contract):
    seed: NonNegativeInt = 0
    repetitions: int = Field(default=5, ge=1, le=100)
    duration_ns: PositiveInt = 1_000_000_000
    warmup_ns: NonNegativeInt = 0
    drain_ns: NonNegativeInt = 1_000_000_000
    think_ns: NonNegativeInt = 0
    arrivals: Literal["fixed", "poisson"] = "fixed"
    deadline_ns: PositiveInt | None = None
    admission_limit: PositiveInt | None = None
    max_workflows: int = Field(default=10_000, ge=1, le=100_000)
    max_events: int = Field(default=100_000, ge=1, le=1_000_000)
    timing: Literal["auto", "delay", "resource"] = "auto"

    @model_validator(mode="after")
    def budget(self) -> Self:
        if self.repetitions * self.max_events > 10_000_000:
            raise ValueError("total event budget exceeds 10 million")
        return self


class Decision(Contract):
    node: Id
    reached: NonNegativeInt
    taken: NonNegativeInt
    probability: Probability | None
    origin: Origin


class Timing(Contract):
    operation: Id
    service: Id
    visits_per_workflow: float
    response_ns: tuple[NonNegativeInt, ...]
    when_true: tuple[NonNegativeInt, ...]
    when_false: tuple[NonNegativeInt, ...]


class ResourceModel(Contract):
    spec: ServiceSpec
    intrinsic_ns: tuple[PositiveInt, ...] = ()
    pool_capacity: PositiveInt | None = None
    failure_origin: Origin
    queue_origin: Origin
    declaration: str


class Model(Contract):
    regime: Regime
    source_workflows: PositiveInt
    workflow: WorkflowSpec
    graph_origin: Origin
    decisions: tuple[Decision, ...]
    timings: tuple[Timing, ...]
    resources: tuple[ResourceModel, ...]
    request_slots: PositiveInt
    work: Workload
    provenance: dict[Id, Origin]
    limitations: tuple[str, ...]


class Unsupported(ValueError):
    """Stable reason for structural abstention."""


def _graph(source: tuple[ReplayTemplate, ...]) -> WorkflowSpec:
    names = {n for t in source for n, _ in t.branches}
    if len(names) > 1:
        raise Unsupported("declare_correlated_branch_graph")
    services: dict[str, str] = {}
    edges: dict[str, set[str]] = defaultdict(set)
    for t in source:
        if t.ambiguous_roots:
            raise Unsupported("ambiguous_dependencies")
        for a in t.operations:
            if services.setdefault(a.operation, a.service) != a.service:
                raise Unsupported("inconsistent_service_mapping")
            edges[a.operation].update(a.parents)
    if not services or names - services.keys():
        raise Unsupported("unobserved_operation_requires_declaration")
    for t in source:
        present = {a.operation for a in t.operations}
        skipped = {n for n, v in t.branches if not v}
        if present != services.keys() - skipped or names != dict(t.branches).keys():
            raise Unsupported("incomplete_path_requires_declared_graph")
        if any(set(a.parents) != edges[a.operation] - skipped for a in t.operations):
            raise Unsupported("inconsistent_dependency_sets")
    root = "entry"
    while root in services:
        root += "_"
    nodes = [TaskSpec(node_id=root, kind="transform")]
    for op, service in services.items():
        nodes.append(
            TaskSpec(
                node_id=op,
                service=service,
                kind="tool",
                depends_on=tuple(sorted(edges[op])) or (root,),
                branch_rule="missing_receipt" if op in names else None,
            )
        )
    return WorkflowSpec(
        workflow_id="observed", version="1", entry_node=root, nodes=tuple(nodes)
    )


def _resources(inp: EstimatorInput, graph: WorkflowSpec) -> tuple[ResourceModel, ...]:
    f = inp.features
    names = sorted({n.service for n in graph.nodes if n.service})
    pools: dict[str, int] = {}
    rows = []
    if f.model:
        if f.declared or len({s.service_id for s in f.model.services}) != len(
            f.model.services
        ):
            raise Unsupported("ambiguous_white_resources")
        for s in f.model.services:
            if (
                s.shared_pool
                and pools.setdefault(s.shared_pool, s.worker_count) != s.worker_count
            ):
                raise Unsupported("ambiguous_pool_capacity")
            if s.latency_distribution == "exponential" and not s.service_time_ms:
                raise Unsupported("invalid_exponential_mean")
            rows.append(
                ResourceModel(
                    spec=s,
                    pool_capacity=pools.get(s.shared_pool or ""),
                    failure_origin="declared",
                    queue_origin="declared",
                    declaration=f.model.source,
                )
            )
        if set(names) - {s.service_id for s in f.model.services}:
            raise Unsupported("missing_white_service")
        return tuple(rows)
    limits = {d.service: d for d in f.declared}
    for member in f.declared:
        if member.shared_pool and member.shared_capacity:
            pools[member.shared_pool] = member.shared_capacity
    for name in names:
        d = limits.get(name)
        if not d or not d.workers:
            raise Unsupported("declare_workers_for_all_services")
        if not d.holding_time_ns and not d.intrinsic_samples_ns:
            raise Unsupported("declare_intrinsic_demand")
        if d.shared_pool and d.shared_pool not in pools:
            raise Unsupported("declare_shared_capacity")
        spec = ServiceSpec(
            service_id=name,
            worker_count=d.workers,
            shared_pool=d.shared_pool,
            rate_limit_per_s=d.rate_per_s,
            queue_limit=d.queue_limit,
            service_time_ms=(d.holding_time_ns or 0) / 1e6,
            failure_probability=d.failure_probability or 0.0,
        )
        rows.append(
            ResourceModel(
                spec=spec,
                intrinsic_ns=d.intrinsic_samples_ns,
                pool_capacity=pools.get(d.shared_pool or ""),
                declaration=d.source,
                failure_origin="declared"
                if d.failure_probability is not None
                else "assumed",
                queue_origin="declared" if d.queue_limit is not None else "assumed",
            )
        )
    return tuple(rows)


DEFAULT = Options()


def fit(inp: EstimatorInput, options: Options = DEFAULT) -> Model:
    f = inp.features
    source = templates(inp)
    if any(t.censored for t in source):
        raise Unsupported("censored_sources_require_followup")
    if (
        len(source) < inp.criteria.min_completed
        or min(f.dataset.cutoff_ns, f.dataset.measurement_duration_ns)
        < inp.criteria.min_window_ns
    ):
        raise Unsupported("insufficient_calibration_exposure")
    declared = f.model.workflow if f.model else f.declared_workflow
    try:
        graph = declared or _graph(source)
    except Unsupported:
        raise
    except ValueError as exc:
        raise Unsupported("incompatible_observed_graph") from exc
    if len(graph.nodes) > 256:
        raise Unsupported("graph_too_large")
    concurrent = min(
        options.max_workflows,
        options.admission_limit or options.max_workflows,
        inp.target.concurrency or options.max_workflows,
    )
    if len(graph.nodes) * concurrent > 500_000:
        raise Unsupported("reduce_admission_or_graph_size")
    nodes = {n.node_id: n for n in graph.nodes}
    if any(
        n.branch_rule is not None and n.branch_rule not in BRANCH_RULES
        for n in graph.nodes
    ):
        raise Unsupported("unsupported_branch_rule")
    limits = [
        "Only the supplied graph and observed decision support are modeled. No calibrated risk or absolute capacity.",
        "Conditional independence within route. Unobserved common causes and parameter uncertainty remain unknown.",
        "Fixed target workload. Local coordination delays and undeclared background traffic are omitted.",
    ]
    decisions = []
    probability = (
        f.model.workload.missing_probability
        if f.model
        else f.declared_missing_probability
    )
    branches = {n.node_id: n.branch_rule for n in graph.nodes if n.branch_rule}
    classes = []
    for t in source:
        if set(dict(t.branches)) - branches.keys():
            raise Unsupported("undeclared_branch")
        flags = {
            value == (branches[node] in POSITIVE_BRANCH_RULES)
            for node, value in t.branches
        }
        if len(flags) > 1:
            raise Unsupported("contradictory_route")
        classes.append(next(iter(flags), None))
    observations = [x for x in classes if x is not None]
    origin: Origin = "declared"
    if probability is None and branches:
        if len(branches) > 1 and set(branches.values()) != {"selected"}:
            raise Unsupported("declare_joint_route_probability")
        if not observations:
            raise Unsupported("supply_branch_probability")
        probability = sum(observations) / len(observations)
        origin = "estimated"
    for node, rule in branches.items():
        values = [v for t in source for n, v in t.branches if n == node]
        assert probability is not None
        p = probability if rule in POSITIVE_BRANCH_RULES else 1 - probability
        decisions.append(
            Decision(
                node=node,
                reached=len(values),
                taken=sum(values),
                probability=p,
                origin=origin,
            )
        )
        if not values or all(values) or not any(values):
            limits.append(
                f"{node} has an unobserved route. Zero frequency does not establish impossibility."
            )
    samples: dict[str, list[int]] = defaultdict(list)
    by_class: dict[tuple[str, bool], list[int]] = defaultdict(list)
    visits: Counter[str] = Counter()
    retries = False
    adverse = False
    for t, flag in zip(source, classes, strict=True):
        adverse |= t.outcome != "successful"
        for a in t.operations:
            node_spec = nodes.get(a.operation)
            if not node_spec or node_spec.service != a.service:
                raise Unsupported("inconsistent_operation_mapping")
            if declared and (
                set(a.parents) - set(node_spec.depends_on)
                or a.number > node_spec.retry.max_retries + 1
            ):
                raise Unsupported("conflicting_declared_dependencies_or_retries")
            retries |= a.number > 1
            adverse |= a.outcome != "completed"
            if a.number == 1:
                visits[a.operation] += 1
            if a.outcome == "completed" and a.end_ns is not None:
                duration = a.end_ns - a.offered_ns
                samples[a.operation].append(duration)
                if flag is not None:
                    by_class[a.operation, flag].append(duration)
    if retries and not declared:
        raise Unsupported("declare_retry_policy")
    if not declared:
        limits.append(
            "Retry policy unknown. Assume no retries and exact recorded parent sets."
        )
    timings = tuple(
        Timing(
            operation=n.node_id,
            service=n.service,
            visits_per_workflow=visits[n.node_id] / len(source),
            response_ns=tuple(samples[n.node_id]),
            when_true=tuple(by_class[n.node_id, True]),
            when_false=tuple(by_class[n.node_id, False]),
        )
        for n in graph.nodes
        if n.service
    )
    if not timings:
        raise Unsupported("missing_service_operations")
    if adverse:
        limits.append(
            "Client failures, rejection and timeouts do not estimate intrinsic failure or abandoned work. Only explicitly modeled mechanisms can recur."
        )
    resources: tuple[ResourceModel, ...] = ()
    if options.timing != "delay" and (
        options.timing == "resource" or f.declared or f.model
    ):
        resources = _resources(inp, graph)
        if any(r.failure_origin == "assumed" for r in resources):
            limits.append(
                "Unknown intrinsic failures are held at zero by assumption, never inferred from client errors."
            )
        if adverse and any(
            r.failure_origin == "assumed"
            and r.spec.service_id
            in {
                a.service for t in source for a in t.operations if a.outcome == "failed"
            }
            for r in resources
        ):
            raise Unsupported("classify_failures_or_declare_probability")
        limits.append(
            "Undeclared queues and request slots are assumed nonbinding within the event guard. Unknown shared resources are omitted."
        )
    else:
        if adverse or retries:
            raise Unsupported("delay_only_requires_complete_successful_attempts")
        if any(not t.response_ns for t in timings):
            raise Unsupported("missing_observed_duration")
        if any(n.retry.max_retries for n in graph.nodes):
            raise Unsupported("retry_generation_requires_intrinsic_demand")
        if any(
            max(t.response_ns) >= 1_000_000_000
            and nodes[t.operation].timeout_ms is None
            for t in timings
        ):
            raise Unsupported("supply_attempt_deadline_for_long_delays")
        limits.append(
            "Unconstrained client delays only. Workers, queues, intrinsic failures and post-timeout execution are unidentified."
        )
    if (
        inp.target.arrival_rate_per_s
        and (options.think_ns or inp.target.arrival_rate_per_s > 1e9)
        or inp.target.concurrency
        and options.arrivals != "fixed"
    ):
        raise Unsupported("unsupported_target_arrivals")
    work = Workload(
        duration_ns=options.duration_ns,
        warmup_ns=options.warmup_ns,
        drain_ns=options.drain_ns,
        concurrency=inp.target.concurrency,
        arrival_rate=inp.target.arrival_rate_per_s,
        arrivals=options.arrivals,
        think_ns=options.think_ns,
        deadline_ns=options.deadline_ns,
        admission_limit=options.admission_limit,
        max_workflows=options.max_workflows,
        max_events=options.max_events,
        missing_probability=probability if probability is not None else 0.0,
    )
    return Model(
        regime=f.regime,
        source_workflows=len(source),
        workflow=graph,
        graph_origin="declared" if declared else "derived",
        decisions=tuple(decisions),
        timings=timings,
        resources=resources,
        work=work,
        request_slots=f.model.limits.max_requests
        if f.model and resources
        else options.max_events,
        provenance={
            "visits": "derived",
            "response_ns": "observed",
            "retry_policy": "declared" if declared else "assumed",
            "target": "declared",
            "demand": "declared" if resources else "unknown",
            "request_slots": "declared" if f.model and resources else "assumed",
            "default_timeout": "assumed",
            "independence": "assumed",
        },
        limitations=tuple(limits),
    )
