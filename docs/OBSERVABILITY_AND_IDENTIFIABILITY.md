# Observability and Identifiability

## Core warning

Low-load traces do not, by themselves, reveal maximum backend capacity. Two
systems can produce identical latency and tool-call traces at (ho\ll1) while
having different worker counts, queue limits, batching policies, rate limits or
failure curves near saturation. Any method that extrapolates without an
identifiability claim must abstain or return a wide interval.

Example: System A and B both answer a 1-request-at-a-time calibration with 20 ms
service and p99 25 ms. A may have one worker and a hard queue of 10; B may have
ten workers and a token-bucket limit that activates at 100 req/s. Their low-load
observations are observationally equivalent but their sustainable populations
can differ by an order of magnitude.

## Information classes

| Class | Examples | Treatment |
|---|---|---|
| A. Observable telemetry | timestamps, service/tool IDs, queue delay when exposed, outcomes, retries, request sizes, task graph events, logical-agent IDs | Store with event-time validity and provenance |
| B. Known configuration/limits | worker count, documented rate limit, SLO, buffer bound, timeout, deployment version | Version and hash; distinguish documented from measured |
| C. Estimated calibration parameters | branch probabilities, service moments, correlation, retry hazard, cache-hit rate | Fit on calibration split with uncertainty |
| D. Hidden simulator truth | exact queue state, hidden capacity, generated branch seed, internal scheduler | Use only for simulator diagnostics, never as an observed feature |
| E. Not reliably identifiable | tail beyond observed load, hidden quotas, topology not exercised, future model behavior, causal capacity under untested branches | Abstain, widen interval or request additional calibration |

## Prediction settings

1. **Trace-only:** canonical traces and event features only. Capacity is
   identifiable only under strong invariance assumptions; otherwise report a
   broad distribution and likely abstention. Useful for measuring how much
   traces alone can support.
2. **Trace plus known limits:** add documented worker counts, quotas, buffer
   sizes and SLOs. This supports demand-based bounds and better bottleneck
   ranking, but documentation may be stale or incomplete.
3. **Trace plus bounded multi-level calibration:** add isolated local fixture
   measurements at at least three nonzero load levels, including one near but
   below each suspected limit, with independent seeds and a configuration
   change. This supports measured service curves and tail calibration while
   remaining local and controlled.

## Minimum defensible information

For a non-abstaining capacity estimate, require: (a) stable trace schema and
workflow boundary; (b) enough traces to estimate branch/tool/retry rates with
reported effective sample size; (c) service identity and request timestamps;
(d) known or bounded service limits and SLOs; (e) at least one independent
multi-level calibration or a justified invariant capacity model; (f) held-out
validation at a different population/configuration; and (g) uncertainty
calibration checked on independent runs. If any item is absent, widen the
interval, flag the missing assumption and consider abstention.

## Abstention policy

Return `ABSTAIN` when effective sample size is below a configured threshold,
the requested population is outside the calibrated extrapolation envelope,
branch/tool support is missing, intervals fail calibration diagnostics, or two
plausible backend models produce materially different predictions. The output
must include a reason code, observed range, assumptions and recommended next
measurement; it must never silently convert absence of evidence into capacity.

## Identifiability experiment

Construct paired hidden backends with identical low-load distributions and
different saturation parameters. Give estimators only the low-load traces,
then add known limits and three-level calibration in separate arms. Compare
interval coverage and abstention. A valid system should abstain or remain wide
in arm 1, improve in arms 2–3, and not claim certainty from indistinguishable
observations.


## 5A calibration boundary

The typed `Features` projection contains whole workflow cases and observable
attempt families through a declared cutoff. Its strict schema rejects
configuration, run identity, seed, capacity, diagnostics, future events and
labels as extra feature fields. Gray-box limits carry explicit declaration
provenance. White-box model parameters are accepted only for simulated upper
reference inputs. The administrative selection and split sidecars are not
predictor inputs. This prevents accidental schema leakage and negative-control
tests verify hidden metadata changes leave canonical black-box serialization
identical. It does not isolate arbitrary estimator code from local files.

A grouped manifest assigns connected run, scenario, branch, infrastructure,
seed and batch groups together. Low-load support and measured references can
share a scenario only with separate seed and batch families. The inventory must
encode dependence correctly. Results within a scenario and across unseen
configurations are distinct estimands.

The synthetic non-identifiability check uses one 10 ms request at a time under
ideal constant-demand single-service assumptions. One worker and ten workers
have identical permitted observations and different maximum service rates.
No estimator can distinguish these worlds from that input alone. Similar client
latency also hides queue and execution decomposition. Unobserved rare branches,
hidden high-load shared pools and tail behavior from five workflows remain
unknown and must not be supplied through administrative metadata.

## Analytical baseline inputs

Calibration sample size does not identify reference concurrency. B0 requires a
separately recorded reference logical population and approved exposure. B1 and
B2 retain unknown workers as unknown; client-observed call response is a
queue-inclusive proxy, never relabeled intrinsic demand. Explicit gray-box
shared-pool capacity includes identity, membership, capacity and demand as
separate quantities. Changing that private declaration cannot alter black-box
prediction because it is absent from the strict black-box feature projection.

## Whole-workflow replay

[B3](TRACE_REPLAY.md) conditions on the observed sample. Two hidden systems
with identical client traces yield the same black-box result. The default
assumes client timing stays invariant as load changes. That assumption can
hide saturation entirely. Gray contention replay requires an independently
declared fixed holding time and worker capacity for every visited service.
Resource replay replaces each recorded round trip, so observed queueing cannot
be charged again as service demand. A timestamp gap alone supplies no causal
edge. Missing parent links, unobserved branches and work after a timeout can
remain unidentified even with thousands of replayed instances.

## Stochastic prediction

B4 can use client times as unconstrained delay samples. Resource simulation
requires separate intrinsic holds. It cannot infer worker counts from observed
overlap or separate intrinsic failures from overload without declarations.
The fitted model records opportunity counts and missing route support.
Reducing Monte Carlo error by increasing repetitions leaves the calibration
sample and hidden-world ambiguity unchanged.

### Resampling boundary

Only source positions and their approved observations enter a refit. The
group map controls multiplicities outside the estimators. No metadata lookup
occurs. [Bootstrap sensitivity](UNCERTAINTY.md) conditions on declarations.
Identical permitted data and grouping can yield identical distributions
despite different hidden capacities.

### Hypothetical inputs

[Structural scenarios](STRUCTURAL_UNCERTAINTY.md) use allowlisted typed
alternatives. A worker count supplied for a black source is a conditional
assumption. A response to this change does not identify that source's
actual worker count or establish a causal empirical bottleneck.
