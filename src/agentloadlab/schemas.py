"""Version 1 contracts. Durations use field-suffix units, rates are per second."""

from graphlib import CycleError, TopologicalSorter
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    model_validator,
)

Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")]
Probability = Annotated[float, Field(ge=0, le=1)]


class Contract(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, frozen=True, allow_inf_nan=False
    )
    schema_version: Literal["1.0"] = "1.0"


def check_graph(rows: list[tuple[str, tuple[str, ...]]]) -> None:
    graph = dict(rows)
    if len(graph) != len(rows):
        raise ValueError("duplicate identifier")
    for key, deps in rows:
        if len(set(deps)) != len(deps) or set(deps) - graph.keys():
            raise ValueError(f"{key}: duplicate or missing dependency")
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        raise ValueError("dependency cycle") from exc


class RetryPolicy(Contract):
    max_retries: NonNegativeInt = 0
    backoff_ms: NonNegativeFloat = 0


POSITIVE_BRANCH_RULES = frozenset({"missing_receipt", "selected"})
BRANCH_RULES = POSITIVE_BRANCH_RULES | {"price_mismatch"}


class TaskSpec(Contract):
    node_id: Id
    kind: Literal["llm", "tool", "transform", "join", "decision", "delegate", "verify"]
    depends_on: tuple[Id, ...] = ()
    service: Id | None = None
    branch_rule: Id | None = None
    parallel_group: Id | None = None
    retry: RetryPolicy = RetryPolicy()
    timeout_ms: PositiveFloat | None = None


class WorkflowSpec(Contract):
    workflow_id: Id
    version: Id
    entry_node: Id
    nodes: tuple[TaskSpec, ...]
    quality_checks: tuple[Id, ...] = ()

    @model_validator(mode="after")
    def graph(self) -> Self:
        check_graph([(n.node_id, n.depends_on) for n in self.nodes])
        if [n.node_id for n in self.nodes if not n.depends_on] != [self.entry_node]:
            raise ValueError("expected one root matching entry_node")
        return self


class ServiceSpec(Contract):
    shared_pool: Id | None = None
    latency_distribution: Literal["constant", "exponential"] = "constant"
    service_id: Id
    worker_count: PositiveInt
    service_time_ms: NonNegativeFloat
    failure_probability: Probability = 0
    queue_limit: NonNegativeInt | None = None
    rate_limit_per_s: PositiveFloat | None = None
    dependencies: tuple[Id, ...] = ()


class ResourceLimits(Contract):
    min_agents: NonNegativeInt = 1
    max_agents: PositiveInt
    max_requests: PositiveInt

    @model_validator(mode="after")
    def bounds(self) -> Self:
        if self.min_agents > self.max_agents:
            raise ValueError("min_agents exceeds max_agents")
        return self


class AgentSpec(Contract):
    population: PositiveInt = 1


class ArrivalProcess(Contract):
    mode: Literal["open", "closed"] = "closed"
    workflows_per_s: PositiveFloat | None = None

    @model_validator(mode="after")
    def rate(self) -> Self:
        if (self.mode == "open") != (self.workflows_per_s is not None):
            raise ValueError("only open arrivals require workflows_per_s")
        return self


class SimulationConfig(Contract):
    backend_id: Id
    services: tuple[ServiceSpec, ...]
    limits: ResourceLimits
    agent: AgentSpec = AgentSpec()
    arrival: ArrivalProcess = ArrivalProcess()

    @model_validator(mode="after")
    def topology(self) -> Self:
        check_graph([(s.service_id, s.dependencies) for s in self.services])
        if (
            not self.limits.min_agents
            <= self.agent.population
            <= self.limits.max_agents
        ):
            raise ValueError("population outside admission bounds")
        return self


class SLODefinition(Contract):
    latency_percentile: Probability = 0.99
    latency_limit_ms: PositiveFloat
    error_rate_limit: Probability
    quality_floor: Probability

    @model_validator(mode="after")
    def supported_percentile(self) -> Self:
        if self.latency_percentile not in (0.95, 0.99):
            raise ValueError("expected p95 or p99 latency threshold")
        return self


class ExperimentConfig(Contract):
    schema_version: Literal["1.0"]
    seed: NonNegativeInt
    workflow: WorkflowSpec
    simulation: SimulationConfig
    slo: SLODefinition

    @model_validator(mode="after")
    def references(self) -> Self:
        known = {s.service_id for s in self.simulation.services}
        if any(n.service and n.service not in known for n in self.workflow.nodes):
            raise ValueError("unknown task service")
        return self


class ExecutionEvent(Contract):
    event_id: Id
    run_id: Id
    workflow_id: Id
    logical_agent_id: Id
    task_id: Id
    timestamp_ns: NonNegativeInt
    event_type: Literal[
        "agent_start",
        "task_ready",
        "request_start",
        "request_end",
        "retry",
        "branch",
        "join",
        "agent_end",
        "quality_result",
        "error",
    ]
    provenance: Literal["simulated", "measured_local", "replayed"]
    parent_event_id: Id | None = None
    status: Id
    attempt: PositiveInt = 1


class ToolCallEvent(ExecutionEvent):
    event_type: Literal["request_start", "request_end"]
    tool_name: Id
    service_id: Id
    service_time_ms: NonNegativeFloat | None = None
    queue_delay_ms: NonNegativeFloat | None = None
    request_bytes: NonNegativeInt | None = None
    response_bytes: NonNegativeInt | None = None


class ExecutionTrace(Contract):
    run_id: Id
    workflow_id: Id
    events: tuple[ToolCallEvent | ExecutionEvent, ...]

    @model_validator(mode="after")
    def chronology(self) -> Self:
        seen: set[str] = set()
        last = 0
        for e in self.events:
            if e.workflow_id != self.workflow_id or e.run_id != self.run_id:
                raise ValueError("trace identity mismatch")
            if (
                e.event_id in seen
                or e.timestamp_ns < last
                or (e.parent_event_id and e.parent_event_id not in seen)
            ):
                raise ValueError("duplicate, unordered or orphan event")
            seen.add(e.event_id)
            last = e.timestamp_ns
        return self


class ExecutionResult(Contract):
    trace: ExecutionTrace
    verified: bool
    latency_ms: NonNegativeFloat


class CapacityEstimate(Contract):
    estimator_id: Id
    target: Literal["max_concurrency", "max_arrival_rate", "service_latency"]
    # Units respectively agents, workflows/s, ms.
    interval: tuple[NonNegativeFloat, NonNegativeFloat] | None = None
    confidence_level: Probability
    assumptions: tuple[str, ...] = ()
    abstention_reason: Id | None = None

    @model_validator(mode="after")
    def estimate(self) -> Self:
        if (self.interval is None) != (self.abstention_reason is not None) or (
            self.interval and self.interval[0] > self.interval[1]
        ):
            raise ValueError("supply ordered interval or abstention reason")
        return self


class ScalingDecision(Contract):
    timestamp_ns: NonNegativeInt
    action: Literal["SCALE_UP", "SCALE_DOWN", "HOLD"]
    delta: int
    target_population: NonNegativeInt
    rationale: tuple[str, ...]

    @model_validator(mode="after")
    def direction(self) -> Self:
        if (
            self.action
            != (
                "HOLD"
                if self.delta == 0
                else "SCALE_UP"
                if self.delta > 0
                else "SCALE_DOWN"
            )
            or self.target_population < self.delta
        ):
            raise ValueError("inconsistent population delta")
        return self
