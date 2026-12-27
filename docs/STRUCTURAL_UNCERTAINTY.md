# Structural scenario analysis

Run `uv run --offline python examples/structural.py` from the repository root.
This runs the local invoice quick start, checks an unidentified black-box
B1 case, varies hypothetical workers, links a matching 6A artifact and
compares paired B4 simulations. See [CLI commands](PREDICTION_CLI.md#structural-sensitivity).

## What changes

The approved workflow observations stay fixed. The baseline uses the input
plus any separately supplied metadata. Each alternative independently overlays
only the named assumptions on an isolated projection. A black source can
yield a gray conditional query. The supplied value is hypothetical even
if it matches an existing declaration. No scenario queries a backend, loads
a pilot configuration or reveals hidden capacities. White analysis retains
the explicit simulation-only model. A declared service or workflow graph
must come from the approved feature contract.

The specification is a strict v1 Space. Each factor has unique key, target,
kind, unit, assumption, provenance (defaults to hypothetical), and either
distinct numeric values or a grid of integer start, positive step and count.
Reference values must be among the levels. See [the example](../examples/scenarios.json).

| Kind | Target | Unit | Estimators |
|---|---|---|---|
| workers | service | workers | B1–B4 |
| holding_time_ns | service | ns | B1–B4 |
| rate_per_s | service | requests/s | B1, B3, B4 |
| shared_capacity | declared gray pool | permits | B1, B3, B4 |
| queue_limit | service | requests | B3, B4 |
| think_ns | workflow | ns | B3, B4 closed load |
| failure_probability | service | probability | B4 |
| missing_probability | workflow | probability | B4 declared conditional graph |
| max_retries | declared node | retries | B4 |
| backoff_ms | declared node | ms | B4 |

B0 has no structural response. Unsupported combinations fail validation,
including cancellation overrides and new resource edges. Gray pool membership
is fixed. White equal-member pools cannot be resized independently. B1 and B2
use their existing observed response proxies except for explicitly varied
intrinsic holds or white service means. B1 workflow mean stays observational.
B2 retains its queue approximation. B3 requires declared timing for resource
changes and retains recorded retries. B4 generates attempts, so declarations
must satisfy its graph and failure checks. Gray constant holds replace any
empirical demand distribution for that service. White overrides change the
mean of the declared distribution. Resource variation requires compatible
timing and any remaining required capacities and demands. Insufficient
information produces explicit estimator limitations or abstentions.

## Finite designs

* `explicit` requires a cases array of complete key-to-level maps, without
  duplicates. Order follows the array.
* `ofat` starts at all references, then varies one factor at a time in
  declaration order. Count is 1 + sum of (level count − 1).
* `factorial` uses the product of level counts, last factor changing fastest.

IDs s000 onward are local to the specification digest. The original baseline
sits outside the scenario count. B3 and B4 reuse root and addressed streams
across alternatives and targets. This pairs results and can induce dependence.
B4 maintains independent repetition streams within a fit. Changing execution
paths can change draw alignment.

For each operating point and metric, the range is max minus min among finite
supported values. Relative width divides by the absolute original estimate
when nonzero. Extrema retain all tied scenario IDs. B1 bounds, throughput
forecasts, milliseconds, fractions and amplification remain separate. The
one-factor reference is the explicit reference case, which may differ from
the baseline. Report signed change, change divided by absolute reference,
and secant slope per parameter unit where defined. Ordered adjacent changes
of both signs indicate non-monotonicity. Sort complete factors first by
descending peak absolute change within a single metric. Incomplete effects
are descriptive only. These comparisons depend on the tested levels.

For a complete two-factor, two-level factorial, the interaction is
Y(high,high) − Y(high,low) − Y(low,high) + Y(low,low), in response units.
Other contrasts are unavailable. On complete factorial support only, fix
each factor at each value and recalculate extrema and widths of the remaining
slice. The worst residual is the largest such width. Its reduction is full
width minus worst residual. This is a grid description without probabilities,
costs, optimized measurement selection or an empirical error guarantee.

Candidate sets can change or tie. Missing attribution stays unknown or
unsupported. Pressure alone cannot establish a causal bottleneck. The
existing point SLO verdict is counted once per scenario. Missing required
evidence prevents universal passage. Mixed results fail the all-pass test.
Incomplete grids are indeterminate. A pass after a failed point is recorded
as non-monotone on complete grids. All-pass grids are right-censored.
No interpolation or deployment decision follows from the highest tested pass.

## Evidence and limits

A linked bootstrap summary describes resampled evidence at the original
query. In the invoice example the 90% throughput range [30, 30] describes
14 valid draws out of 20. Six lacked operation evidence. The observed zero
spread therefore coexists with 30% abstention. It cannot establish certainty.
The 0.2 s B4 factorial at N=8 gave 80, 80, 80 and 138.33 workflows/s.
Only the joint increase changed throughput. The interaction and both worst
residual widths were 58.33 workflows/s. This is modeled behavior conditional
on the declared grid, with finite simulation error.

Scenario extrema have no sampling distribution or calibrated coverage.
Scenarios carry no weights. Neither pass counts nor bootstrap or Monte Carlo
diagnostics quantify deployment success. Unseen routes, omitted infrastructure,
dependence, rare events and discrepancy with independent measurements remain
open. No pilot thresholds were selected here.

For S scenarios and T targets the engine schedules (S+1)T point evaluations,
each with R realizations for B4. Retention scales with point summaries and
repetition diagnostics. Factorial slicing scans S cases per factor level,
metric and target. Budgets are checked before Cartesian expansion. The CLI
rejects oversized requests without truncation.
