# Evidence and decision qualification

Milestone 6 is pilot analysis in the implementation roadmap. This 6C
increment supplies the reporting and abstention layer for the prediction
artifacts produced by 5D, 6A and 6B. Research coverage and model discrepancy
remain unmeasured.

## Read saved results

```sh
uv run --offline python examples/evidence_report.py
uv run --offline agentloadlab predict report RUN_DIRECTORY
uv run --offline agentloadlab predict report RUN_DIRECTORY --json
uv run --offline agentloadlab predict report RUN_DIRECTORY --with-bootstrap BOOTSTRAP_DIRECTORY --json
```

Use saved run directories from `predict run`, `compare`, `sweep`,
`uncertainty` or `sensitivity`. Inspection verifies manifests, digests,
prediction identity and result accounting. The command emits a versioned
report to stdout. Existing run directories supply its provenance and remain
read-only. Reporting requires no estimator, simulation or workflow loading.
Each additional bootstrap must match a primary estimator and target,
calibration digest, observation window, cutoff, workload settings, seed
policy, criteria, declarations, regime and baseline prediction. Pick
matching commands and simulation controls. Multiple bootstrap runs for
one point are a conflict. Counts always refer to the original distinct
calibration workflows.

The baseline retains declared provenance and assumptions. A structural
case records each explicitly hypothetical override and the conditional
regime. For legacy artifacts lacking original-regime metadata the report
uses the recorded regime. Feature digests bind the typed input, including
declarations, while the artifacts retain declaration labels. Consult the
original approved inputs for exact values of fixed declarations.

## Read the quantities together

| Evidence | Interpretation |
|---|---|
| Point | Modeled quantity at one operating point under the recorded assumptions |
| B1 throughput | Analytical bound in workflows/s |
| Bootstrap | Conditional parameter sensitivity among supported workflow or grouped draws |
| Structural envelope | Minimum and maximum supported results over a finite set of hypothetical cases |
| Monte Carlo SD | Variation across runs under a modeled query |
| Monte Carlo standard error | Numerical precision of an estimated simulated mean |
| Model discrepancy and predictive coverage | Unavailable in these artifact types |

The bootstrap valid fraction divides the number of valid estimates for
the metric by the number of requested draws. Abstention, execution failures
and guards retain separate counts. A zero-width range can coexist with
unresolved draws and between-group uncertainty. Fewer than two draws
withhold the interval and SD. Unknown estimates and unsupported metrics
remain null. Multiple simulated repetitions reuse one calibration dataset.

Scenario width is max minus min. On a complete factorial, the difference
between this width and the worst residual across the fixed-parameter
slices describes the observed reduction on the tested grid. The interaction
contrast measures how the effect of one factor differs across levels of the
other. A zero individual reduction can accompany a nonzero interaction and
a joint change. The report suggests joint observation in this case.
Candidate resources remain modeled attributions.

## Qualifications and operating grids

The command retains scientific abstention, structural non-identifiability,
unsupported assumptions and computational termination as distinct evidence.
Exits 3 and 4 preserve execution failure and guard termination respectively.
Incompatible or unreadable artifacts exit 2. Successful reporting, including
scientific abstention, exits 0. Classification uses recorded support and
registered criteria. Rule-based measurement suggestions address reported
missing information or observed scenario sensitivity.

A predicted pass requires complete eligible comparisons for the named
criteria. Structural grids use universal passage over the requested finite
cases. A fully resolved mixed point fails that universal condition. An
unknown scenario makes the point unresolved for crossing purposes. Individual
pass, fail and unknown counts stay visible. A tested pass followed by fail
gives a bracket when the grid is complete. All-pass and all-fail grids give
right and left censoring respectively. An observed pass above a failed point
gives non-monotonic evidence. Untested points are omitted. SLO counts
describe the tested set without a probability model.

The report leaves sustainable capacity and deployment recommendations
unavailable. Pre-registration still needs violation, timeout and rejection
limits, observation and completion minima, repetitions and backlog policy.
Independent evaluation, grouped calibration and suitable extrapolation
and materiality criteria remain requirements for empirical claims.
