# B4 stochastic workflow prediction

B4 fits one conditional workflow model and executes it repeatedly at a specified
operating point. Each execution gets fresh virtual clients, queues, permits and
random streams. No pilot labels, configuration files or artifact readers enter
the estimator. Run the synthetic comparison and development check with
`uv run --offline python examples/stochastic_prediction.py`.

```python
from agentloadlab.estimators.stochastic import Options, estimate, fit

options = Options(seed=41, repetitions=5, duration_ns=200_000_000)
model = fit(inp, options)
print(model.model_dump_json())
prediction = estimate(inp, options=options)
print(prediction.model_dump_json())
```

Here `inp` is an [EstimatorInput](PREDICTION_CONTRACTS.md).
`run("B4", inp)` uses the development defaults. The optional trace callback
receives channel and event dictionaries with a repetition index. A guard
stop invalidates the aggregate. Inspect the repetition records for the cause.

## Fitting and provenance

The inspectable model retains the source count, graph, decision opportunities,
per-operation visits and response samples, resources, workload, provenance
and limitations. Original observations are immutable. Visits count first
attempts per sampled workflow. Neither the calibration count nor the reference
population determines target load or throughput.

- **Observed and derived.** Use complete case-relative attempts, active parent
  edges and node decisions. Without a declared graph, merge consistent parent
  sets, add a zero-time entry and support one observed optional operation.
  Validate paths after removing skipped parents. Temporal order alone supplies
  no edges. Staggered ambiguous roots, inconsistent paths, missing mappings,
  censored cases and insufficient exposure require additional observations
  or declarations. The measured adapter may expose only one parent.
- **Estimated.** For one binary decision use true evaluations divided by
  observed evaluations. Three selections in eight decisions give 3/8 even
  when ten cases were sampled. Earlier termination and unavailable decisions
  supply no denominator. Zero observations of one outcome produce a warning.
  The plug-in frequency can be zero without establishing impossibility.
  No prior or smoothing is used. Complementary invoice routes share a single
  missing-receipt flag. Multiple linked decisions require declared probability.
- **Declared.** Gray inputs may provide a workflow, missing-receipt probability,
  worker and queue counts, rate, explicit shared pool identity and capacity,
  constant holds or intrinsic samples in ns, and intrinsic failure probability.
  The caller supplies the workflow declarations directly. Service metadata
  carries operator or deployment provenance. White inputs supply the controlled
  simulation graph, services, request slots and branch parameter. Target load
  controls come from the query and options. The original pilot agent cap is
  never imported. White pools use the kernel's equal-member convention.
- **Assumed or unknown.** A missing intrinsic failure probability is unknown.
  B4 conditions on zero intrinsic errors when there is no contrary classified
  evidence. Observed failed calls require explicit failure information.
  Client timeouts and rejections never train an intrinsic failure model.
  Missing queues and client slots are assumed nonbinding up to the event
  guard in gray mode. Missing shared relationships remain a limitation.
  Specified pools require capacity. Undeclared retry policies assume no
  retries only when none were observed. Supply policies for observed retries.

## Generating executions

`timing="auto"` uses declared resources when service declarations or a white
model are supplied. Incomplete resource declarations cause abstention.
`timing="resource"` requires a resource model. `timing="delay"` requests only
conditional client timing. Black inputs cannot supply infrastructure.

**Delay mode.** Draw an observed completed offer-to-end duration uniformly
with replacement by operation. Use the corresponding branch class when it
contains at least two observations, otherwise use the operation marginal.
The two-sample rule is an implementation choice to avoid singleton classes.
Draws are conditionally independent within class. A latent complexity factor
could correlate durations beyond this model. The virtual delay stations have
enough permits for every processed event and publish no backend pressure or
retirement trace. They add no contention. Only successful, retry-free histories
with complete timing support are eligible. Response includes unknown waiting,
network and execution components. No hidden service completion is estimated.
Coordination gaps outside calls are omitted.

**Resource mode.** Generate fresh intrinsic holds from the declared constant,
a uniform empirical draw over independently supplied intrinsic samples
(including repeated values), or the kernel's white exponential model with
declared mean S and draw `-S log(1-U)`. Milliseconds round to nearest ns,
ties up. Very small draws can round to zero. Client response samples are never
added to these holds. The kernel schedules worker and shared permits atomically,
FIFO waits, rate spacing and bounded queue rejections. Unmodeled network
overhead is omitted. Intrinsic failure draws are independent of congestion.
Service draws are independent conditional on service identity. Paths and
retries induce dependence in the resulting work.

The existing [workflow driver](WORKFLOW_SIMULATION.md) generates each path,
waits at joins and propagates failures. Failed calls, rejections and timeouts
can generate a fresh bounded retry after declared fixed backoff. A missing
attempt timeout uses the simulator's one-second default. Workflow deadlines
invalidate future calls. Abandoned declared work may overlap a retry.
Historical retry sequences are never reissued. B3 instead samples one intact
history. For example B4 can break an unmodeled negative correlation between
two operations that B3 preserves.

Closed clients replace terminals after fixed think time. Open fixed or Poisson
offers proceed independently of departures. A full explicit cap rejects open
offers. Warm-up, Poisson traffic and nonzero think time are simulation
extensions without matched empirical validation. Background traffic is omitted.
The default uses one measurement second and one drain second. A planned
workflow limit counts offers and can end traffic early without shortening
measurement. Choose it above expected traffic for sustained-load queries.

## Monte Carlo and interpretation

Repetition i uses `derive_seed(root, "monte_carlo", "B4-v1", str(i))`.
The workflow flag uses the workflow and receipt address, demands and intrinsic
failures use separate request-addressed streams, and arrivals use the workload
stream. Repetition count never enters seed derivation. Retries have no jitter
in the established simulator. Defaults are five repetitions, 10,000 offers
and 100,000 events each. Limits are 100 repetitions, 100,000 offers and one
million processed events per repetition, ten million events overall, 256 nodes
and 500,000 potential simultaneously active node states. These are local
execution safeguards, separate from scientific sample requirements.

For warm-up W and exposure T, count successes from W through W+T inclusive
and divide by T seconds. Drain completions remain separate. Rates divide
workflow successes, failures or timeouts by admissions and admission rejects
by offers. Amplification divides attempts by first attempts. Mean latency
covers post-warm-up admissions reaching any terminal through drain.
Incomplete clients stay in counts and suppress tails and threshold comparisons.

Each output metric is the arithmetic mean of repetition metrics, available
only with every value defined. Equal durations make mean throughput equal to
pooled measurement successes divided by pooled exposure. Rates weight
repetitions equally. Quantiles use nearest rank. The primary P95 averages
repetition P95s. Separate pooled P95 weights individual workflows. Twenty
10 ms completions in one repetition and one 100 ms completion in another give
55 ms and 10 ms respectively. A guard stop retains the failed record and
withholds all aggregate estimates.

For each supported metric report sample SD, descriptive repetition p05/p50/p95
and MCSE = SD / sqrt(R) under independent realizations of the same fixed
model. SD and MCSE require at least two repetitions. SD describes simulated
execution variability. MCSE measures finite simulation error in the estimated
mean. Neither captures uncertain fitted parameters, missing infrastructure or
model error. Repeating five sources 100 times still gives five source cases.
Parameter uncertainty, interval calibration and independent coverage checks
remain future Milestone 6 work.

Threshold frequencies average strict exceedances of supplied per-window
limits. Insufficient window length, completion count or unsupported evidence
leaves checks unavailable. Service candidates exceed the supplied violation
frequency threshold for client-response p95 or p99 with enough repetitions.
Preserve simultaneous candidates. These are conditional symptoms only.
Query predeclared points separately for a curve. Quality, backlog and full
joint feasibility remain unresolved. Capacity and interval fields stay null,
including when all queried points meet supported thresholds.

Storage covers the fitted samples, one live simulation, pooled latency bins
and per-repetition summaries. Calendar cost is O(E log(P+1)) per repetition
for E events and peak P pending events, plus graph and resource scans, sample
validation and histogram sorting. Raw traces stream only on request.
