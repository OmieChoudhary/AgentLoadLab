# Virtual-time service simulation (4C.1)

The internal `agentloadlab.simulation` package simulates service attempts in one
Python process. `Kernel` owns the calendar, `Simulation` owns live requests,
`Resources` owns worker and queue state, and `metrics` integrates occupancy.
Inputs are validated `SimulationConfig` values and explicit attempt offers.
All outputs carry simulated provenance. See [the independence boundary](VALIDATION_INDEPENDENCE.md).

## Minimal run

Run with the project's Python 3.12 environment after `uv sync`.

```python
from agentloadlab.schemas import ResourceLimits, ServiceSpec, SimulationConfig
from agentloadlab.simulation import Simulation, milliseconds_to_ns

config = SimulationConfig(
    backend_id="example",
    limits=ResourceLimits(max_agents=3, max_requests=3),
    services=(
        ServiceSpec(
            service_id="store", worker_count=1, queue_limit=2, service_time_ms=10
        ),
    ),
)
sim = Simulation(config, seed=41)
jobs = [sim.submit(str(i), "store") for i in range(3)]
result = sim.run()
assert [j.wait_ns for j in jobs] == [0, 10_000_000, 20_000_000]
assert result.measured.queue_wait.mean_ns == milliseconds_to_ns(10)
assert result.services["store"].utilization == 1
```

## Clock and causality

The clock starts at zero. Times, delays and durations are nonnegative integer
nanoseconds. Convert finite milliseconds using the decimal spelling of the
input, rounding to nearest nanosecond with ties up. Sub-tick work can round
to zero. Rate spacing rounds **up** to preserve the minimum interval.

`schedule_at(time_ns, kind, action)` and `schedule_after(delay_ns, kind, action)`
return a single-use `Event` handle. Its `cancel()` drops the callback. The heap
orders entries by (time, causal round, kind, insertion sequence). Payloads and
object addresses never break ties. Each timestamp starts at round zero.

| Phase within a round | Effect |
|---|---|
| 0. Service completion | Finish success or failure and release both permits atomically. |
| 1. Client cancellation | Withdraw or abandon, optionally abort and release. |
| 2. Client deadline | Time out a still-pending client, optionally abort and release. |
| 3. Queue dispatch | Start eligible waiters before new arrivals. |
| 4. Retry eligibility | Callback slot for a future workload driver. |
| 5. Request arrival | Admit and start, enqueue, or reject in insertion order. |

An event scheduled for an earlier phase of the current tick enters the next
round. Same or later phases stay in this round, including across pauses.
An already scheduled completion wins a tie with its deadline. Cancellation
wins a tie with a pending deadline. A zero-duration start creates a completion
in the next round. A waiter whose deadline ran before dispatch can thus finish
causally late at the same tick. Acquisition and service start are atomic.

`sim.kernel.step()`, `run(max_events=n)` and `run(until_ns=t)` allow inspection.
The time bound is inclusive and advances through idle time. A batch limit
pauses processing. Unbounded-by-batch `run()` drains live events. Cancelled
entries consume no virtual time or event budget. Inspect `now_ns`, `pending`,
`processed`, request handles, `sim.service_stats(id)` and `sim.pool_stats(id)`.

## Admission and ownership

- Each route has `worker_count` parallel workers and one FIFO. `queue_limit`
  counts **waiting only**, defaults to `limits.max_requests`, and may be zero.
  A blocked arrival with no waiting slot is rejected immediately. Rate-limited
  starts are separated by at least `ceil(1e9 / rate_limit_per_s)` ticks.
- A route may name one `shared_pool`. Equal member worker counts imply that
  common capacity. Pass `pool_capacities={"p": 1}` to override it, required
  for heterogeneous members. Acquire local and shared slots together or
  hold neither. This prevents circular wait. The oldest submitted **eligible**
  route head wins. A rate-blocked or locally full route cannot hold up its
  peers. One dispatch timer per group suffices. Pool meters count permits,
  and route meters count local workers and waiting requests.
- The shared invoice configuration already routes two potential calls to
  one API service. Cross-service sharing requires explicit pool membership.
  No topology or service name has special scheduling behavior.

Backend transitions are `created → submitted → rejected | queued | executing`,
`queued → executing` and `executing → completed` (success or injected failure).
Created, queued and executing attempts can also be cancelled or cut short
as incomplete. A pre-offer withdrawal or hard stop before submission counts
as `unsubmitted`. Live IDs must be unique. A stale handle cannot cancel a
later attempt with the same ID. Treat returned handles as read-only.

The client gets at most one `Outcome` and one optional `on_outcome(request)`
notification. A relative `timeout_ns` starts at submission. By default a
timeout or `sim.cancel(job, at_ns=t)` leaves accepted backend work queued or
running. Set `cancel_on_timeout=True` or `cancel_backend=True` respectively to
remove the waiter or abort execution and return both permits immediately.
The first client result invalidates outstanding client timers. Later backend
completion can release permits and record failure without changing that result.

## Observation and accounting

For `Window(admission_end_ns=H, warmup_ns=W, drain_ns=D)`, submit on [0,H),
measure occupancy on [W,H), and process prior work through H+D inclusive.
Defaults are W=D=0. Offers outside admission raise an error. At H, clients
and accepted backend visits still unfinished after that tick count separately
as censored, even if they finish during drain. At hard stop, remaining work is
marked incomplete, leases returned once and waiters removed. Existing terminal
client outcomes stand. Without a window, measure from zero through the last
live event. Always call `sim.run()` to finalize after stepping.

Final reasons are `empty`, `horizon`, explicit `stopped`, `max_time`,
`max_events` or `same_time_limit`. Optional `max_time_ns` clips the run.
The defaults of 10,000,000 total and 100,000 same-tick events span batches.
The same-tick diagnostic identifies the tick and next kind. Guard stops
censor at the actual cutoff. Preserve the reason when interpreting a run.

`all_requests` counts every submission. `measured` and `measured_by_service`
follow submissions after warm-up through drain. These are cohort counts.
For each finalized cohort the conservation identities are

```text
submitted = admitted + rejected
submitted = completed + failed + rejected + timed_out + cancelled + incomplete
admitted  = backend_completed + backend_cancelled + backend_incomplete
active    = acquisitions - releases    (zero after finalization)
```

`completed` means client success. `backend_failed` is a subset of backend
completions. `late_completions` overlaps both timed-out clients and backend
completions. Censoring indicators also overlap final outcomes.

Each duration reports count, total ns and arithmetic mean. Queue wait is
start minus submission for all starts. Execution is backend end minus start
for backend completions. End-to-end is client end minus submission for all
observed outcomes including timeouts and immediate rejects. Incomplete clients
are excluded from that mean. Handles preserve observed partial durations.

For each interval of length Δ clipped to the observed window, accumulate
`busy_ns += active × Δ` and `queue_ns += queued × Δ` **before** a state change.
Include trailing idle time and work crossing warm-up. Over measured duration
T, utilization is `busy_ns / (capacity × T)` and average depth is
`queue_ns / T`. Peaks cover states seen inside the window. Acquisitions
and releases cover the full run. Empty means and zero-time ratios return
`None`. Event count and elapsed virtual time cover the full run including drain.

## Finite-window checks

With one worker, arrivals at 0, 2, 6 and demands of 10, 5, 5 ns finish at
10, 15, 20. On [0,25) the system starts empty and fully drains. All three
offers succeed. Each visit contributes one unit of occupancy throughout
its sojourn, and one unit of queue depth until service starts. Integrating
these indicators gives the same areas as summing their individual durations.

| Quantity | Area from occupancy snapshots | Mean number using 3 completions per 25 ns |
|---|---|---|
| In service or waiting | 1×2 + 2×4 + 3×4 + 2×5 + 1×5 = 37 request-ns | L = (3/25)(37/3) = 1.48 |
| Waiting | 1×4 + 2×4 + 1×5 = 17 request-ns | Lq = (3/25)(17/3) = 0.68 |

These equalities use matched arrivals, departures and complete durations.
They require no steady-state assumption and establish no long-run rate.
With carry-in, censoring or drain, clip every visit to the measured window.
Backend occupancy continues after client abandonment until actual release.
Completed-client means alone can omit part of that area.

## Reproducibility and bounds

Constant service uses the configured milliseconds. Exponential service
requires a positive finite mean. Address independent `latency` and `failure`
streams by root seed, service ID and logical attempt ID. A failed attempt
consumes its full sampled demand. Use a distinct stable ID per retry. ID
reuse repeats the draw. Custom `demands` map service IDs to pure functions
from attempt ID to integer ns, evaluated when scheduling the offer.

Pin Python and the lockfile. Preserve configuration, seed, window, overrides,
limits and ordered event inputs. Hooks must be deterministic. Optional
`trace(time_ns, round, kind, sequence)` observes dispatch. Fresh-process tests
compare canonical results, request histories and event keys across hash seeds.
Runtime measurements and machine metadata stay outside replay.

For E pending events heap operations cost O(log E). Cancellation uses lazy
invalidation with amortized compaction. FIFO insertion, removal by ID and head
removal are O(1) expected. Dispatch examines at most one head per route in a
sharing group per selection. Memory scales with live offers, queued work,
pending events and topology. Callers opt into retaining handles or traces.
For a fixed topology, dispatch cost per selection is independent of queue
length. If many routes share a pool, profile the route scan before considering
an index of eligible heads.

## Hand checks and scope

| Case | Expected result in ns |
|---|---|
| A. One worker, three jobs of 10 | Starts 0/10/20, ends 10/20/30, mean wait 10, utilization 1. |
| B. Two workers, four jobs of 10 | Ends 10/10/20/20, waits 0/0/10/10, mean 5. |
| C. One waiting slot | Three simultaneous offers give one running, one queued, one rejected. |
| D. Deadline 5, demand 20 | One timeout, release and next start at 20. |
| E. One shared slot, A/B/A/B, demands 10/4 | Waits 0/10/14/24, ends 10/14/24/28. |
| F. Window 12, busy [1,10) | Utilization 9/12, depth (2 + 4 + 2)/12. |
| G. Start 2, demand 10, cutoff 7 | Incomplete, utilization 5/7. |
| H. Tick 10 ties | Completion, cancellation, deadline, dispatch, retry eligibility, arrival. |

Run `uv run pytest tests/simulation` and `uv run python examples/simulation_sanity.py`.
The bounded check times local scheduling and dispatch only. No prediction
accuracy or production capacity follows from it.

The [workflow layer](WORKFLOW_SIMULATION.md) passes `continuation=True` only
for calls from admitted workflows. Those offers can run through the inclusive
hard cutoff. Ordinary offers retain the original admission boundary.
An optional retirement observer receives final backend timing before any
same-event client resolution. A global occupancy meter records simultaneous
executions across services.
