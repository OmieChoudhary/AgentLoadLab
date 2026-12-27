# Statistical Analysis Plan

The [6D pilot scoring proposal](PILOT_ACCEPTANCE_CRITERIA.md#statistical-analysis)
specifies one descriptive within-topology primary contrast and preserves
the broader study estimands below. The proposal awaits pre-freeze approval.

## Primary estimands

For held-out configuration (c), let (C_c^*) be B6’s first sustainable
concurrency under predeclared SLOs and (\hat C_c) a prediction. Primary
estimands are absolute capacity error, first-bottleneck classification and
coverage of the declared prediction interval. Secondary estimands cover latency,
quality, throughput and controller regret.

## Metrics

For (y_i) and (\hat y_i), with (n) valid held-out cases:

- **Absolute capacity error:** (AE_i=|\hat C_i-C_i|); report median and
  mean with a paired interval.
- **Median absolute percentage error:** (operatorname{MdAPE}=
  \operatorname{median}_i(100|\hat y_i-y_i|/\max(|y_i|,\delta))), with a
  declared small (delta) for near-zero values.
- **Bottleneck accuracy:** (n^{-1}\sum_i1[\hat b_i=b_i]). Top-k replaces equality
  with (b_iin\hat B_{i,k}); ties/unknown are separate labels.
- **Tail-latency error:** absolute and relative error for predicted p95/p99,
  computed per run before aggregation.
- **Interval coverage:** (n^{-1}\sum_i1[y_i\in[L_i,U_i]]), reported against
  nominal coverage and interval width (U_i-L_i).
- **False-safe rate:** fraction recommended safe cases with measured SLO failure.
- **Conservative rate:** fraction recommended below the measured safe envelope
  while not false-safe; report lost capacity.
- **Abstention rate:** abstained queries / all eligible queries, stratified by
  prediction setting and reason.
- **Throughput regret:** (X_v^{oracle}-X_v^{policy}), normalized by oracle
  when nonzero; include cost and SLO violations.
- **Computational overhead:** wall time, CPU time, memory and artifact bytes per
  estimator/controller decision.

## Intervals and correlated data

Confidence intervals for a mean describe uncertainty in an estimated average
over sampled cases; a prediction interval describes uncertainty for a future
case/run and is wider because it includes outcome variation. They are not
interchangeable and neither guarantees coverage under distribution shift.

Use paired bootstrap resampling at the highest independent unit (seeded
configuration or workload/backend group), not individual correlated spans.
For interval calibration, use split conformal prediction only when calibration
and test exchangeability is a defensible approximation; use grouped or
weighted variants when groups differ and report the assumption. Bootstrap
intervals summarize finite-sample variability, not hidden backend uncertainty.

## Preliminary sample-size planning

The pilot targets 45–90 independent measured runs and at least 3 seeds per
primary configuration. This is enough to estimate feasibility and expose
variance, not to establish narrow confidence intervals. The larger study aims
for at least 48 held-out configurations per workload across five workloads and
five seeds, about 1,200 independent group-level observations before estimator
stratification. Final power depends on the minimum practically important
capacity-error reduction and within-group variance; estimate it from pilot
paired differences without peeking at test labels.

## Decision rules

Report point estimates, intervals, effect sizes and missing/censored counts.
Do not use a single p-value as evidence of generalization. A claim of useful
prediction requires improved primary error or bottleneck accuracy over B1–B4,
calibrated safety behavior, no unacceptable negative-control degradation and
performance on held-out workload/backend groups. Otherwise preserve the null
finding and narrow the scope.


## 5A metric and censoring contract

Absolute capacity error uses an exact eligible held-out point only. Relative
capacity error is undefined when the reference is zero. Signed bias is estimate
minus reference. A measured safe/failing bracket is an interval-censored
crossing, not an exact point, and right-censored capacity remains a lower bound.
Future scoring must use a predeclared bound-aware metric. Do not substitute the
highest tested passing load as the exact capacity.

For throughput, workflow percentile latency, workflow failure rate, timeout
rate and retry amplification, report estimate-minus-reference and absolute
error. Percentages use admitted workflow or offered-arrival denominators as
specified in the metric dictionary. Retry amplification is attempts divided by
initial logical operations, never by workflows. Tail observations use nearest
rank. Empty denominators and censored tail latency are unavailable, not zero.

Bottleneck top-1/top-k scores apply only to identified reference labels.
Ambiguous, multiple and unidentified labels are reported separately. Abstention
remains in overall query coverage and is scored separately from incorrect
predictions. Report selective error and coverage together. Interval coverage
and width require a stated eligible exact-reference denominator. No confidence
interval or uncertainty calibration procedure is added in 5A.

## Development sensitivity (6A)

[Conditional percentile ranges](../docs/UNCERTAINTY.md) use paired draws
of the highest justified independent units. Workflow exchangeability is an
explicit simplifying assumption for development. Grouped fits pool members
at native sizes. Report missing mass and tie-split selection frequencies.
These descriptive summaries leave confirmatory coverage, independent group
requirements, repetition counts and acceptance thresholds open.
