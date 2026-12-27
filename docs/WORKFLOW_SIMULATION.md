# Simulated workflow runs

Execute an invoice workflow locally with Python 3.12 and the locked environment.

```sh
uv run --offline agentloadlab simulate smoke configs/invoice-erp.json
uv run --offline agentloadlab simulate run configs/invoice-shared.json --concurrency 10 --duration 2 --seed 42 --detailed
uv run --offline agentloadlab simulate run configs/invoice-inference.json --arrival-rate 20 --arrival-mode poisson --duration 2 --admission-limit 4 --summary-only --json
uv run --offline agentloadlab simulate inspect <run-directory> --json
uv run --offline python examples/workflow_sanity.py
```

CLI durations are seconds. Service demands, task timeouts and retry backoff in
experiment JSON are milliseconds. Simulation records use integer ns. Run and
smoke use the same engine. Smoke defaults to 0.25 measurement seconds and run
to one. Both default to cold start, one second of drain and zero background.

## Ownership and execution

```mermaid
flowchart LR
  Driver[Virtual arrivals or logical agents] --> Cap[Active workflow limit]
  Cap --> DAG[Per-instance DAG and case evidence]
  DAG --> Slots[FIFO client request slots]
  Slots --> Kernel[Kernel service queues and shared pools]
  Kernel -->|one client outcome| DAG
  DAG -->|terminal workflow| Driver
  Kernel -->|backend retirement| Diagnostics
```

A closed agent can run successive instances. An open offer gets a fresh agent
identity. The offer ordinal gives the instance ID, including gaps caused by
rejection. A serviced node has one operation ID under the instance and a new
attempt ID for each try. A service worker can still hold an abandoned attempt
after the client releases its slot. The test with ten agents and three parallel
nodes per agent reaches thirty concurrent backend executions.

WorkflowSpec validates a single-root acyclic graph. A topological pass resolves
pending nodes in stable order and submits eligible operations at the same tick.
A local entry node can fan out into any number of independent roots of backend
work. Dependencies define parallelism. Parallel group names are descriptive.
Local nodes consume zero virtual time. A join requires successful or skipped
predecessors. A failed predecessor cancels its dependent subtree, while independent
siblings run to completion. Failure of any required operation prevents workflow
success. A workflow deadline ends the client immediately and invalidates backoff
and waiting calls. Kernel completions already scheduled at that tick have priority.
An already completed last service may therefore satisfy the deadline.

Each case draws one independent seeded receipt flag (default probability 0.5).
Missing receipt and price mismatch are complementary conditions on that flag.
The receipt state is materialized when needed by a response or decision. Branch
events appear only when eligible. The invoice response model supplies synthetic
source IDs, receipt presence, ERP and database amounts, and a proposed class.
The local verifier checks the case ID for all four records, the discrepancy and
the class derived from the document response. Quality applies only to this
synthetic case model. Other quality checks, delegated calls, nested backend
dependencies and alternative join policies are unsupported.

Clients hold at most `limits.max_requests` request slots. A task's per-attempt
timeout starts at offer and includes FIFO client wait, backend queue and
execution. Its default is one second. Service failure, rejection and timeout
are retryable. A retry starts after the configured fixed backoff and competes
for a slot and service resources again. The limit is one initial attempt plus
up to five configured retries. Successful, cancelled and incomplete attempts
end without retry. The current protocol defines fixed backoff only. Workflow
deadlines are optional and disabled in the pilots. Attempt timeouts and workflow
abandonment preserve accepted backend work until retirement or hard stop.

## Admissions and windows

- Closed mode starts up to the smaller of concurrency and the admission cap.
  Agents replace a terminal workflow after think time, default zero. A zero-time
  workflow with zero think time advances one tick before replacement.
- Open fixed-rate offers start at zero. Offer number i occurs at the ceiling of
  i × 10⁹ / rate ns. Poisson arrivals begin after the first sampled exponential
  gap. Gaps round to the nearest tick. Both use workflows/s and schedule one
  future arrival regardless of capacity. A full cap rejects the offer immediately.
- The cap defaults to the configuration maximum. All three pilots cap agents at
  32. A workflow-count limit counts offers, including rejections.
- Workload's Python interface additionally supports exponential think time with
  configured mean and independent fixed background offers per service in requests/s.
  Background calls have their own ID namespace, consume backend capacity, and
  bypass workflow client slots. Warm-up, Poisson arrivals, think time and
  background are simulator-only extensions to the current comparison protocol.
- With warm-up W, measurement duration T and end H = W + T, admit on [0,H).
  Occupancy integrates over [W,H). Count observed departures from W through H
  inclusive, matching the fixture's inclusive stop tick. Sample outstanding
  workflow clients after processing H. Drain spans (H,H+D] and permits subsequent
  nodes and retries of admitted workflows. At the hard cutoff record unfinished
  clients and backends, including clients still in backoff. Early guard stops use
  actual elapsed measurement time and leave unobserved boundaries undefined.

## Reading the measurements

| Field | Population and denominator |
|---|---|
| Offered, admitted, rejected | All offers across warm-up and measurement. Offered equals admitted plus rejected. |
| Workflow outcomes and success rate | All admitted workflows followed to cutoff. Successful / admitted includes incomplete cases in the denominator. |
| Successful throughput | Successful departures in the measurement interval / observed measurement seconds. Includes carry-in from warm-up. |
| Workflow latency | Terminal minus admission for post-warm-up admissions observed to terminate, including failures and timeouts through drain. Incomplete cases are separately censored. |
| Mean and quantiles | Arithmetic mean and exact nearest-rank p50, p95 and p99 over the stated cohort. Empty cohorts and zero denominators yield null. Tail values can coincide for small samples. |
| Logical concurrency | Integral of active workflow clients / measured time, plus peak active workflows. Backend peak counts simultaneous executing attempts across all services. |
| Amplification and calls | All client attempt offers / initial offers. Attempts per admitted workflow include client-slot timeouts. Backend calls per admitted workflow count actual workflow submissions. Attempt success rate uses all client offers. |
| Service accounts | Kernel service cohorts include actual submissions at or after warm-up, followed through drain. Global backend totals include warm-up and background. Service attempt latency covers workflow client offers across all phases with observed outcomes. |
| Resource occupancy | Integral of active workers / (capacity × measured time). Mean queue depth is waiting-request time / measured time. Pools acquire atomically with workers. Queue wait includes shared-pool contention. Its individual causes are not separately identifiable. |
| Late completions | Workflow summary counts backend completions after client timeout or cancellation. The kernel's narrower late count tracks attempt timeouts. Abandoned backends still unfinished at cutoff are counted separately. |

## Artifacts and replay

The default directory is `runs/simulation/<effective-config-hash>/<run-uuid>/`.
The existing manifest records status, timestamps, platform, package, Python
and Git versions. Settings contain the effective seed, exact configuration,
workload overrides, guard, tracing mode, engine version and clock unit.
The configuration digest covers the effective experiment JSON. Pair it with
the workload settings to identify a scenario.

| File | Contents and permitted use |
|---|---|
| manifest.json, settings.json | Private run provenance and inputs |
| summary.json | Aggregate workflow and service measurements, pool and queue diagnostics, trace digests and elapsed computation seconds |
| observable/workflows.jsonl | Time-ordered admissions, rejections, ready nodes, actual decisions and terminal status |
| observable/requests.jsonl | Offers with parent operations, virtual sends and client results |
| diagnostics/backend.jsonl | Backend retirement with submission, start and end timestamps, wait, execution and prior outcome |

Rows carry schema version, simulated provenance, execution UUID and timestamp.
Detailed mode streams rows. Summary-only mode omits JSONL. Final metadata is
written atomically. Inspection validates schemas, run identity, accounting,
indexed files and trace digests. Guard stops retain a failed manifest and a
readable censored summary with CLI exit 2. An exception or interruption leaves
a non-completed manifest. A process kill can leave a running manifest.

Seed addressing uses the existing agentloadlab.v1 scheme. Case flags use workflow
ordinal and decision name, service demands and failures use service and attempt
ID, and think times use agent and workflow ID. Poisson arrivals consume a private
workload stream. Across counterfactuals a matching ID shares its variate, while
completion order, admission and which agent receives an ordinal can change.
Replay comparisons exclude UUIDs, trace digests containing those UUIDs, elapsed
computation and machine metadata. Readback and tracing consume no model draws.

Live state scales with active workflows, their nodes, client waiters and kernel
events. Exact latency frequency tables retain one entry per distinct duration.
In a high-variance run this can approach the number of attempts. Bound large
runs with duration, offer count and event guards. Detailed output grows on disk.

This milestone measures behavior under supplied model inputs. Estimating those
inputs from traces, predicting capacity and validating held-out predictions
belong to later work.
