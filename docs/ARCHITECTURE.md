# AgentLoadLab Architecture

Status: Milestone 3 design; no implementation is implied. The architecture is
local-first, Python 3.12, typed, and intentionally a modular library plus CLI.
The first vertical slice uses seeded synthetic workflows, a discrete-event
simulator and an independently implemented localhost HTTP fixture. Model APIs,
GPU runtimes, Kubernetes and framework adapters are optional later boundaries.

## Design principles

- Keep workflow semantics, backend behavior, estimators and experiment analysis
  separately testable.
- Treat logical agents, workflow requests, tool calls, service workers and
  infrastructure replicas as different entities.
- Make every stochastic component accept an explicit seed and configuration.
- Never use simulator internals as the sole validation oracle.
- Prefer Python standard library plus small focused dependencies; use Pydantic
  or dataclasses only where schema validation materially helps.

## Components and boundaries

| Component | Responsibility | Owns | Does not own |
|---|---|---|---|
| Workflow specification/task graph | Typed DAG/state-machine definition, dependencies, branches, joins, quality checks | `WorkflowSpec`, `TaskNode`, `BranchRule` | Timing or service capacity |
| Stateful workload generator | Creates logical agents/tasks, arrivals, state and decisions from specs | Seeded workload events | Backend execution truth |
| Trace collection/normalization | Captures event spans and converts external formats into canonical traces | `TraceEvent`, schema/version/redaction | Prediction labels |
| Enterprise backend simulation | Service resources, queues, latency, failures, rate limits and background traffic | Service topology and state | Agent task semantics |
| Discrete-event engine | Deterministic event ordering, clock, scheduling and cancellation | Event queue and simulation clock | Statistical interpretation |
| Independent localhost validator | Separate HTTP services and metrics collector for measured reference runs | Fixture behavior and measurements | Simulator objects and estimator code |
| Analytical estimator | Demand/utilization bounds and capacity envelopes under stated assumptions | Point estimates and assumptions | Hidden ground truth |
| Queueing estimator | M/G/1, M/G/c and network approximations where valid | Queue predictions and diagnostics | Arbitrary nonlinear workflows |
| Trace-driven Monte Carlo | Resamples normalized traces and simulates population/topology what-if cases | Predictive samples and intervals | Measured validation data |
| Uncertainty module | Bootstrap, conformal/calibration diagnostics, abstention | Intervals, coverage, confidence metadata | Causal claims |
| Bottleneck predictor | Determines first service whose SLO fails under a scenario | Ranked bottlenecks and evidence | Scaling action |
| Dynamic scaling controller | Emits `SCALE_UP`, `SCALE_DOWN` or `HOLD` for logical agents | Decision and rationale | Replica provisioning |
| Experiment manager | Materializes configs, seeds, splits, runs and artifacts | Run manifest and result index | Ad-hoc parameter changes |
| Analysis/visualization | Metrics, tables, plots and reports | Derived summaries | Raw event mutation |
| Dashboard | Read-only local exploration of artifacts | Views and filters | Experiment execution by default |
| SDK/CLI | Stable user-facing configuration and orchestration API | Commands and typed entry points | Business logic duplication |
| Future framework adapters | Convert OpenTelemetry/framework traces and launch controlled clients | Adapter-specific translation | Canonical semantics |

## Data flow

```mermaid
flowchart LR
  W[WorkflowSpec + synthetic data] --> G[Stateful workload generator]
  G --> E[Logical agent/task events]
  E --> S[Discrete-event engine]
  S --> B[Backend topology + service queues]
  B --> T[Canonical trace]
  T --> N[Normalization and feature extraction]
  N --> A[Analytical / queueing / replay / Monte Carlo estimators]
  A --> U[Uncertainty and abstention]
  U --> P[Capacity envelope + bottleneck prediction]
  P --> C[Scaling controller]
  C --> G
  T --> X[Independent localhost validation comparison]
  X --> M[Experiment manager and statistical analysis]
  M --> D[Artifacts, reports and dashboard]
```

## Runtime modes

1. **Simulation:** generator and backend execute inside one deterministic
   discrete-event process; output is labelled simulated.
2. **Measured validation:** a separately implemented HTTP fixture is driven by a
   bounded local client; output is labelled measured-local.
3. **Replay:** canonical traces drive a chosen backend, preserving event-time
   dependencies where supported; output is labelled replayed.
4. **Controller evaluation:** a controller receives only time-available
   observations and is compared against fixed-policy runs with identical task
   seeds.

## Dependency direction

`schemas -> workflow -> engine -> backend -> tracing -> estimators -> analysis`.
The controller consumes interfaces from tracing/estimators but must not import
the simulator’s private state. The validator imports only schemas and fixture
protocol definitions. Dashboard and CLI consume artifact files rather than
re-running experiments implicitly.

## Deployment boundary

The first release is one Python process for simulation and a small set of
resource-bounded localhost processes for validation. A future deployment may
add a worker/agent process, OpenTelemetry collector, Kubernetes adapter,
vLLM/Ray/KEDA integration and framework-specific drivers; none is required for
the scientific vertical slice.

## Reference pseudocode

```text
simulate(config):
  rng = Seed(config.seed); clock = 0; queue = PriorityQueue()
  schedule(workload.events(config.workload, rng))
  while queue:
    event = queue.pop(); clock = event.time
    state.apply(event)
    for request in state.ready_requests(): backend.submit(request, clock)
    while backend.has_next_event(): queue.push(backend.next_event())
  return normalize(state.trace)

execute_task_graph(agent, graph, state):
  ready = graph.initial_nodes(state)
  while ready:
    node = scheduler.choose(ready)
    result = invoke(node, state)
    trace.capture(result)
    ready = graph.release_successors(result, state)
  return verifier.check(state)

capture(span):
  require(span.start <= span.end and span.agent_id and span.task_id)
  append(TraceEvent.from_span(span, provenance=current_mode))

estimate(traces, query, method):
  features = normalize(traces); assert no_future_features(features, query.cutoff)
  estimate = method.fit(features, query)
  return uncertainty.wrap(estimate, calibration=features.calibration)

identify_bottleneck(predictions, slos):
  crossings = [(service, first_crossing(p, slo)) for service, p in predictions]
  return stable_sort(crossings, key=(crossing_time, service_id))

monte_carlo(traces, query, draws, seed):
  rng = Seed(seed); samples = []
  for _ in range(draws):
    sampled_trace = resample_within_workflow(traces, rng)
    samples.append(run_counterfactual(sampled_trace, query))
  return summarize_interval(samples, confidence=query.confidence)

scale(observation):
  candidates = safe_actions(observation)
  feasible = [a for a in candidates if upper_risk(a) <= observation.risk_limit]
  best = max(feasible, key=lower_confidence_utility, default=HOLD)
  return best if improvement(best) >= observation.min_delta else HOLD

run_experiment(plan):
  manifest = materialize(plan, seed=plan.seed); split = grouped_split(manifest)
  calibration = run_calibration(split.calibration)
  predictions = fit_and_predict(calibration, split.test)
  reference = run_independent_local_validation(split.test)
  return analyze(predictions, reference, manifest)
```

## CLI and dashboard boundary

Planned commands are `init`, `validate-config`, `simulate`, `validate-local`,
`normalize-trace`, `estimate`, `experiment`, `analyze`, `report` and
`dashboard`. Each command accepts a config path and writes an immutable run
directory; dashboard is read-only unless explicitly given an experiment plan.

The dashboard must display population and topology, service utilization,
predicted/measured capacity with intervals, bottleneck rank, retry
amplification, throughput/latency curves and controller actions. It should
never imply that a confidence interval is a guarantee.

## Testing strategy

Unit tests cover schemas, distributions, queue formulas and state transitions;
integration tests cover one graph through simulation and validator; property
tests check conservation, DAG ordering, retry bounds, population accounting and
monotone event time; deterministic replay compares canonical trace hashes;
reproducibility checks compare summary artifacts for identical seed/config.
Fuzzed malformed traces must fail closed with explicit validation errors.
