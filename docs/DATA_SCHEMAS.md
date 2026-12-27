# Data Schemas and Interfaces

Schemas are versioned, JSON-serializable and typed. Field names below are
normative; implementations may use frozen dataclasses or Pydantic models.

## Core identifiers and configuration

```text
RunConfig:
  run_id: str
  schema_version: str
  seed: int
  workload_id: str
  backend_id: str
  mode: {simulation, measured_local, replay}
  calibration_trace_count: int
  split: {calibration, validation, test}
  created_at_utc: str
  git_revision: str|unknown

SLOConfig:
  latency_percentile: {0.95, 0.99}
  latency_limit_ms: float
  error_rate_limit: float
  quality_floor: float
  budget_limit: float|None
  confidence_target: float
```

## Workflow and workload

```text
WorkflowSpec:
  workflow_id: str
  version: str
  entry_node: str
  nodes: list[TaskNode]
  edges: list[Edge]
  quality_checks: list[QualityCheck]

TaskNode:
  node_id: str
  kind: {llm, tool, transform, join, decision, delegate, verify}
  service: str|None
  depends_on: list[str]
  branch_rule: str|None
  parallel_group: str|None
  max_retries: int
  timeout_ms: float|None

WorkloadSpec:
  workload_id: str
  workflow_versions: list[str]
  population_mode: {open, closed}
  arrival_process: object
  population: int
  task_mix: dict[str, float]
  background_profile: str
```

## Canonical event and trace

```text
TraceEvent:
  event_id: str
  run_id: str
  timestamp_ns: int
  event_type: {agent_start, task_ready, request_start, request_end,
               retry, branch, join, agent_end, quality_result, error}
  logical_agent_id: str
  workflow_id: str
  task_id: str
  parent_event_id: str|None
  service_id: str|None
  tool_name: str|None
  attempt: int
  status: str
  request_bytes: int|None
  response_bytes: int|None
  queue_delay_ms: float|None
  service_time_ms: float|None
  attributes: dict[str, scalar]
  provenance: {simulated, measured_local, replayed}

TraceSummary:
  run_id: str
  workflow_count: int
  agent_count: int
  service_stats: dict[str, ServiceStats]
  quality_rate: float
  latency_quantiles_ms: dict[str, float]
  retry_amplification: dict[str, float]
```

## Backend and prediction outputs

```text
ServiceSpec:
  service_id: str
  worker_count: int
  service_time_model: object
  queue_limit: int|None
  rate_limit_per_s: float|None
  failure_model: object
  dependencies: list[str]

CapacityPrediction:
  estimator_id: str
  target: {max_concurrency, max_arrival_rate, service_latency, bottleneck}
  point: float|str
  interval_low: float|str
  interval_high: float|str
  confidence_level: float
  assumptions: list[str]
  observed_range: dict[str, float]
  abstained: bool
  abstention_reason: str|None

ScalingDecision:
  timestamp_ns: int
  action: {SCALE_UP, SCALE_DOWN, HOLD}
  delta: int
  target_population: int
  rationale: list[str]
  observation_window: tuple[int, int]
  estimator_id: str
  confidence: float|None
```

## Interface sketches

```python
class WorkloadGenerator(Protocol):
    def events(self, spec: WorkloadSpec, seed: int) -> Iterator[WorkloadEvent]: ...

class Backend(Protocol):
    def submit(self, request: ServiceRequest, now_ns: int) -> None: ...
    def next_event(self) -> BackendEvent | None: ...

class CapacityEstimator(Protocol):
    def predict(self, traces: Sequence[TraceSummary], query: CapacityQuery)
        -> CapacityPrediction: ...

class Controller(Protocol):
    def decide(self, observation: ControllerObservation) -> ScalingDecision: ...
```

Compatibility rules: additive fields are minor schema changes; semantic changes
require a new version; raw traces are immutable; normalized traces retain
source IDs and provenance; missing telemetry is represented as null plus a
reason, never as zero.


## Simulated workflow artifacts

The 4C.2 settings and summary contracts and streamed JSONL record fields are
described in [Workflow simulation](WORKFLOW_SIMULATION.md#artifacts-and-replay).
Only the observable streams are client-facing. The summary contains privileged
resource measurements.
