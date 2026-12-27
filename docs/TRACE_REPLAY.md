# B3 whole-workflow replay

B3 estimates one operating point from a complete sample of client traces.
Call it again at predeclared target loads to build a curve. All outputs are
conditional on the observed paths and the chosen timing assumptions. There is
no held-out accuracy result or sustainable-concurrency recommendation.

Run the synthetic B0–B3 comparison and bounded timing check locally.

```sh
uv run --offline python examples/trace_replay.py
uv run --offline pytest tests/test_trace_replay.py
```

Each estimator receives the same [approved input](PREDICTION_CONTRACTS.md)
within a regime. The default `run("B3", inp)` uses observed timing. For
explicit controls, pass an `EstimatorInput` to the programmatic interface.

```python
from agentloadlab.estimators.replay import estimate, templates

source = templates(inp)
point = estimate(
    inp,
    seed=41,
    timing="observed",
    duration_ns=1_000_000_000,
    warmup_ns=0,
    drain_ns=100_000_000,
    admission_limit=10,
    max_instances=100_000,
    max_events=1_000_000,
)
print(point.model_dump_json())
```

## Reconstruction and sampling

1. Compile each locally numbered case from the [calibration dataset](CALIBRATION_DATASETS.md).
   Shift node, offer, send and terminal times to the workflow start. Retain
   source agent, recorded branches, service, operation, attempt number, outcome
   and observed follow-up. The immutable `ReplayTemplate` keeps active edges
   and the original client timings. A retry depends on its preceding attempt.
   Initial calls depend only on explicitly recorded successful parents.
2. For call j, store the gap from the latest predecessor end to its offer.
   For roots use the offset from admission. For retries this gap includes
   backoff. Also store the final client delay from the last attempt end to
   workflow termination. A case without calls uses its entire client duration.
3. For each admission, draw **one whole workflow uniformly with replacement**
   in dataset order using `random_stream(seed, "replay", "B3-template-v1")`.
   Calibration itself samples distinct cases without replacement. B3 never
   resamples individual calls, branches, failure flags or retry decisions.
   The experiment defines complete-trace resampling. The implementation fixes
   replacement and stream addressing to allow more admissions than sources.
4. Each replay has a fresh workflow number, agent and attempt IDs of the form
   `r<workflow>/<operation>/<attempt>`. The kernel schedules an offer at
   `max(replayed predecessor ends) + gap`, using admission as the root anchor.
   It releases each join once, then finishes at the last replayed attempt end
   plus the terminal delay. Overlapping intervals remain parallel. Temporal
   order alone adds no causal edge. The same workflow can have many resource
   visits and outstanding requests.

Optional `trace=events.append` receives immutable `ReplayEvent` records. Use
a streaming callback for larger runs. Only a natural workflow terminal carries
the sampled local source ID and branch list. An earlier deadline or cutoff
cannot reveal a later branch. Source node offsets remain available on the
template. B3 does not infer new branch decision times under contention.

## One sampling rule, two timing assumptions

| Timing | Permitted inputs | Execution |
|---|---|---|
| `observed` (default) | Black, gray or white case records | Replay each client offer-to-end duration unchanged. The replayed workflow length equals the recorded length unless externally interrupted. No extra backend queue is added. |
| `declared` | Gray declarations with provenance, or a controlled white model | Replace the complete offer-to-end interval with the existing FIFO scheduler's wait and an independently declared constant hold. Apply local workers, explicit queue and rate limits, and atomic shared permits. |

Observed round trips can include admission, network, queues and execution.
A 30 ms round trip containing 20 ms of old waiting remains 30 ms in observed
timing. With a justified 10 ms hold, two simultaneous requests on one declared
worker finish at 10 and 20 ms. B3 neither estimates the old wait nor adds it
to the new queue. Replacing the entire interval also removes client overhead.
Holding-time invariance, complete recorded dependencies and negligible omitted
overhead are substantive assumptions.

Gray timing requires `DeclaredLimit.workers` and `holding_time_ns` for every
visited service, plus one consistent positive `shared_capacity` per named pool.
Pool members hold one permit for the full service duration. A documented
operator or deployment declaration must justify the hold. White timing accepts
constant leaf services from the supplied simulation model alone and follows the
kernel's equal-member pool convention. It ignores failure probabilities and
original population settings. No distribution is fitted or sampled. An absent
queue bound is assumed nonbinding up to the event budget. An additional
client-side request gate, hidden resources and changing background traffic
are outside this model.

The measured adapter can expose just one parent, and simulator local nodes can
hide indirect edges. Unknown ancestry stays unknown. Staggered parentless roots
keep their offsets in observed timing and block declared timing. Even otherwise
consistent links cannot prove the whole graph was observed.

## Workload and measurement

Use `Load(concurrency=N)` or `Load(arrival_rate_per_s=x)`. The source count
and reference concurrency never supply either axis. Workload defaults follow
[virtual workflow conventions](WORKFLOW_SIMULATION.md) with no implicit pilot
cap. Duration defaults to the calibration window, with zero warm-up and one
second of drain. All time inputs use integer nanoseconds.

- Closed mode initially admits up to N agents subject to `admission_limit`.
  Replacement follows the client terminal plus fixed `think_ns` (default zero).
  An instantaneous cycle consumes at least one tick. Gaps between sampled
  workflows can contain unsampled cases and cannot identify think time.
- Open fixed-rate offers occur at `ceil(i * 1e9 / x)`, starting at zero.
  `arrivals="poisson"` uses an independent workload stream and exponential gaps.
  A full admission cap rejects the offer. Neither completion nor rejection
  controls the next arrival. `max_workflows` deliberately limits total offers.
- An optional `deadline_ns` withdraws a workflow and cancels pending calls and
  retries. Already scheduled completions have priority at the same tick.
  Declared backends keep accepted work until retirement or hard stop. An
  observed client timeout reveals no backend completion. No extra retry or
  failure generator runs. A new backend rejection invalidates the sampled path.
- Admit on [0,H) with H = warm-up W + duration T. Throughput is successful
  departures on [W,H] divided by T in seconds, including warm-up carry-in.
  Drain (H,H+D] has separate counts. Mean and nearest-rank p50/p95/p99 in ms
  cover post-warm-up admissions reaching any client terminal through drain.
  Incomplete clients suppress quantiles and remain counted separately.
- Failure and timeout rates count their respective outcomes through cutoff
  divided by all admissions. Rejection rate divides admission rejects by offers.
  Amplification divides actual attempt offers by first attempts. Empty
  denominators yield null. The optional replay summary separates source count,
  distinct sources drawn, admissions, outcomes, peak active clients, measured
  peak backend execution (declared only), processed events and termination.

## Crossings and abstention

For a predeclared increasing grid, inspect `point.replay.comparisons` in query
order. The first value strictly exceeding its configured limit is an observed
replay crossing on that grid. Preserve ties and missing earlier points. Compare
workflow latency at p50, p95 or p99 and failure, timeout and admission rejection
rates. Explicit service SLOs use nearest-rank client offer-to-end p95 or p99
across observed attempts, including retries. Candidates list all exceeding
service IDs in stable order. A service can exceed its response limit because of
another resource. These comparisons cannot establish causal bottlenecks.

The comparison's `observed` field describes the replay window. Its `exceeded`
property returns null for missing evidence. Short windows, insufficient
latency observations and incomplete target workflows withhold comparisons.
Cancelled service durations, unseen services and unsupported percentiles
remain unavailable. No quality, backlog, violation-probability or repetition
test is inferred. Passing every supported check leaves absolute capacity
unidentified. Pre-registration and independent validation remain necessary.

- Below the declared source exposure or completion minimum, or with **any**
  incomplete case or attempt, B3 reports insufficient data. It retains source
  censor counts. Filtering for successful or complete templates would change
  the sampling distribution.
- Completed failures and client timeouts replay as observed. Unsent, abandoned,
  rejected or otherwise indeterminate backend work blocks declared timing.
  Missing workers, holds or pool capacity return non-identifiable. Choose
  observed timing explicitly if its invariance assumption is appropriate.
- Inconsistent parent, retry, branch and terminal evidence is invalid input.
  Unexpected rejection under declared timing, instance and event safeguards
  cause abstention with counts. Truncated runs provide no point forecast.
  Defaults bound admissions at 100,000 and processed events at 1,000,000,
  with the kernel's separate same-tick guard.

## Interpretation and cost

B0 scales observed throughput. B1 bounds service flow. B2 approximates queue
means. B3 keeps observed paths and timings paired. Two sequential templates
with 10 + 100 and 100 + 10 ms always take 110 ms in observed replay. A
10 + 20 ms parallel fork followed by a 5 ms join takes 25 ms for 35 ms of
aggregate call time. A 5 ms failure, 3 ms backoff and 5 ms success takes
13 ms with one operation and two attempts.

B3 never generates a new path or estimates a distribution for unobserved
events. That distinguishes it from the proposed B4. Repeating five sources
a thousand times still supplies at most five distinct observations. No tail
confidence, extrapolation envelope or statistical interval follows.

For A source records and E recorded edges, template construction is O(A+E).
For V processed events and peak P pending events, calendar work is O(V log(P+1))
plus traversal of replayed edges and the kernel's shared-route scans. For K
distinct observed duration bins, quantile sorting costs O(K log K). Storage
covers templates, active clients and calls, pending events and histograms.
Detailed events stream to the caller. Reproduction tests cover fresh local
Python processes with differing hash seeds. Cross-platform identity is untested.
