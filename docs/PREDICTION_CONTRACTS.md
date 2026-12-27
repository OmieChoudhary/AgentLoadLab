# Estimation and reference contracts

Milestone 5A defines contracts, not estimator algorithms. `EstimatorInput` contains typed `Features`, one target workload axis and explicit criteria. Closed-loop targets use logical-agent concurrency. Open-loop targets use offered workflows per second. Regime checks reject hidden simulation models and undeclared infrastructure fields.

`Prediction` identifies estimator and version, regime and query. Status is predicted, insufficient data, non-identifiable, outside validated domain, abstained or failed. Estimates are independently optional. Probabilities are bounded, intervals are ordered and unavailable values are null. A non-predicted result requires reasons. Interval coverage metadata requires an interval. This milestone generates no confidence levels or intervals.

## Sustainable target

The protocol defines sustainable closed-loop concurrency as the largest tested or estimated population whose declared SLOs and quality or cost constraints hold with violation probability no greater than epsilon. Open-loop sustainable arrival rate is a separate supremum. A target experiment must supply epsilon, latency percentile and limit, workflow failure limit, timeout limit, admission rejection limit, minimum observation duration, minimum completed workflows, repetition count and either a backlog-growth limit or null to disable that test. The existing config has latency, error and quality thresholds, but no epsilon, timeout/rejection thresholds, minimum sample, repetition rule or backlog threshold. Those are required pre-registration inputs. The configuration cap is not a capacity estimate.

A maximum tested passing level is an observation. If the next tested level fails, the crossing is bracketed. If the highest tested level passes, capacity is right-censored. If the lowest fails, it is left-censored. No eligible measurement, insufficient duration, insufficient completions, unresolved repetitions, or non-monotone outcomes produces an indeterminate reference. Non-monotone points remain recorded. No interpolation or point estimate is forced. Resolved levels require the declared repetition and observation minima.

The per-run reference point requires explicit SLO violation IDs. Future aggregation must define mixed repetition handling at the predeclared violation probability before B6. Multiple simultaneous constraints remain represented separately.

## Bottleneck evidence

Reference labels identify resource kind and identity. Kinds distinguish service, shared pool, global admission, load generator and event loop. Status distinguishes correlated, suspected, intervention-supported, ambiguous, multiple and unidentified. Evidence names measurements and operating points. Configuration names cannot determine labels. Utilization alone supports at most suspicion. A controlled one-factor intervention can support a modeled-resource label, not an empirical label. Empirical labels require independent measured evidence. Ties and unresolved causes remain ambiguous, multiple or unidentified.

## Evaluation definitions

For exact point capacity C and estimate C-hat, absolute error is `abs(C-hat - C)`, relative error divides by C when C is positive, and signed bias is `C-hat - C`. Underprediction means C-hat < C. Unsafe overprediction means a recommendation above the measured safe envelope. Relative error is undefined for a zero reference. Bracketed and censored references are scored against bounds or crossing classification, never an invented exact point.

For measured throughput, p50/p95/p99 workflow latency, failure probability, timeout probability and retry amplification, point error is estimate minus reference. Report absolute and signed values. Relative error is undefined at zero unless a separate scale was predeclared. Attempt failures are not workflow failures. Drain completions do not enter measurement throughput.

Top-1 accuracy is exact agreement on identified single-resource labels. Top-k counts a reference resource in a candidate set. Ambiguous, multiple and unidentified references are separate strata. Abstention is not an incorrect label, but remains in the denominator for coverage. Report selective risk among covered predictions beside coverage over all eligible queries. Do not silently discard hard references.

Interval coverage is the fraction of eligible exact references inside an interval, with nominal level and denominator stated. Censored bounds require a future interval-censoring score chosen before evaluation. Interval width is upper minus lower and is undefined for open bounds. Calibration error requires a later statistical method and predeclared bins or score. This milestone defines no confidence, bootstrap, conformal or calibration algorithm.

`mean_ms` is an optional mean workflow-latency output, in milliseconds. It is
separate from p50/p95/p99 and from service-demand seconds. Estimator assumptions
must qualify queue-inclusive response proxies and multi-service sums. An absent
or unsupported mean remains null.

Gray-box `DeclaredLimit` distinguishes service identity and shared-pool identity
from local workers, shared capacity, and rate. `shared_capacity` is explicit
permit capacity and is never inferred from membership. Members declaring one
pool must agree on its capacity. Black-box feature inputs reject all such
metadata.

B2's closed-loop branch solves the interactive-law equation with a bracketed
bisection below declared open-network resource capacity. It is an independent
M/M/c open-network response approximation for a finite population, not exact
closed-network mean value analysis. See [analytical estimators](ANALYTICAL_ESTIMATORS.md)
for assumptions, residual criterion and the exact-versus-approximate single
server example.

## B3 additions to version 1.0

The optional gray declaration `holding_time_ns` is an independently justified
positive integer hold per visit. Its provenance is the declaration's source.
It supplies B3's declared timing only. Existing B0–B2 calculations are unchanged.
Pool capacity requires a pool ID and declarations for the same pool must agree.

`Prediction.rejection_rate` is the optional share of offered workflows rejected
at global admission. `Prediction.replay` carries B3's optional typed accounting,
timing assumption, replay seed, source and drawn counts, measurement and drain
counters, event count, termination and conditional threshold comparisons.
The schema checks admission and outcome conservation. A guard stop can retain
counts with no estimates. `ReplayComparison.observed` is a replay value or
null. Its `exceeded` property compares strictly to the supplied limit and
preserves unknowns. Candidate services exceeded declared client-response
limits in the replay. See [trace replay](TRACE_REPLAY.md) for cohorts and
the distinction between a point crossing and a sustainable target.

## B4 additions

Optional gray `declared_workflow` and `declared_missing_probability` inputs
describe the allowed graph and binary route. Service declarations can include
`failure_probability` and positive `intrinsic_samples_ns` instead of a fixed
hold. These require independent provenance. Black features reject declarations.

`Prediction.monte_carlo` contains source and repetition counts, seed, ordered
realizations, conditional variation, pooled P95 and violation frequencies.
Guard failures retain counts and suppress aggregate estimates. See
[B4](STOCHASTIC_PREDICTION.md) for exposure, denominators and limitations.

## Prediction runs

The [CLI](PREDICTION_CLI.md) wraps each typed prediction in an entry with
elapsed seconds, optional error and explicit throughput kind. B1 stores a
bound in the common throughput field. The JSON summary separates
`bound_per_s` and `forecast_per_s`. Each prediction request stores a digest
of the effective features, regime, exposure, ordered targets, optional
criteria and execution settings. Summary crossings remain grid observations.
Unsupported quality, backlog and missing metrics prevent pass classification.

## Conditional sensitivity extension

The optional v1 request field `uncertainty` carries Bootstrap settings.
For action `uncertainty` one Entry includes `sensitivity`, a Sensitivity
record alongside the original Prediction. Ordinary requests omit both fields.
The manifest binds the source feature digest through the request and records
the bootstrap root seed. Offline inspection checks file hashes, identity,
planning limits and count reconciliation. The optional rows are administrative
and cannot serve as approved Features. See [metric semantics](UNCERTAINTY.md).

## Structural extension

A v1 sweep request can carry a Design with normalized specification digest,
execution limits, original regime, evidence gaps and optional verified
bootstrap summary. The Report retains baseline entries, ordered conditional
reports and structural findings keyed by local scenario IDs. The design and
assignment map identify hypothetical overrides even when a predictor consumes
a gray declaration. Inspection validates hashes and recomputes descriptive
summaries from stored entries without generating stochastic draws. The source
projection and external declarations are needed for reproduction.

The v1 evidence report projects verified prediction artifacts into point,
bootstrap, simulation and scenario evidence. Its operating grids record
tested decisions and censoring. The statistical denominator is the original
distinct workflow count. Optional `source_regime` metadata identifies an
original black projection upgraded with explicitly supplied declarations.
Existing prediction files may omit it.
