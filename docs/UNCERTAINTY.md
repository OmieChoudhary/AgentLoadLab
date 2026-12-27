# Conditional bootstrap sensitivity

Run `uv run --offline python examples/uncertainty.py` for synthetic sizes 5,
10 and 25. The [CLI](PREDICTION_CLI.md) saves the original prediction and a
separate sensitivity report. Each query fixes one estimator, one operating
point and its permitted declarations. It estimates how that functional changes
when the empirical calibration mix changes. No external workload is executed.

## Population and support

Choose the highest defensibly independent unit **before** seeing results.
The CLI default assumes exchangeable independent workflow executions.
Serial dependence or shared load shocks can invalidate it even at low load.
A source run ID alone provides no information about between-run variation.

| Method | Draw with replacement | Assumption |
|---|---|---|
| workflow | n positions from n records | exchangeable cases |
| cluster | G of G clusters uniformly, concatenate all members in recorded order | independent exchangeable clusters, arbitrary internal dependence |
| hierarchical | same G draws, then draw each selected cluster's native size uniformly within that copy | independent clusters and exchangeable members within each |

Both grouped modes refit on pooled workflow records. Larger clusters contribute
more observations, so a workflow mean weights by realized size. A mean giving
each cluster equal weight would answer a different question and is unsupported.
Draw lengths can vary. A single cluster causes explicit abstention. Administrative
membership must be known and restricted to this approved calibration set.
Never manufacture groups from workflow numbers, mix origins, use test groups
or treat these resamples as new independent calibration runs.

Each position indexes a complete immutable case including its retries, parallel
operations, outcomes, timestamps, decisions and censored evidence. A private
view renumbers the workflow position while operations remain case-local.
Real input validation is unchanged. Draw size, distinct source positions,
original n, original group sizes, outer B and inner R have separate fields.
The distinct positions must meet the supplied source minimum before refitting.
No replacement draw is made after abstention or failure.

## Refitted quantities

| Method | Varies per draw | Fixed or unavailable |
|---|---|---|
| B0 | none | original point only, no independent reference windows for an exposure bootstrap |
| B1 | visits, completed call response proxies, workflow mean, limiting bound | worker, quota, pool and white service declarations |
| B2 | B1 inputs and queue solution | original think-time convention, instability and nonconvergence stay unavailable |
| B3 | reconstruct whole templates, run one replay | original replay mode and declared holds |
| B4 | fit graph and supported decision frequencies and empirical response delays anew, simulate R realizations | declared graph, probabilities, intrinsic distributions, retry rules and infrastructure where supplied |

B1 and B2 follow the analytical proxy convention. Responses may include waiting.
Gray intrinsic samples supplied to B4 are fixed external declarations. There
is no inferred intrinsic distribution from uninstrumented calls. B2 keeps the
original think time because adjacent draws have no chronological meaning.
Analytical draws with incomplete workflows or attempts abstain. Terminal
timeouts remain in the evidence and reveal no hidden holding time. B3 and B4
apply their existing follow-up and graph checks to every draw. A missing route
can make a draw unsupported. A rare event absent throughout cannot be learned
through repetition. Neither zero failures nor identical estimates establish
certainty. Sparse tails may reflect only a few distinct durations.

## Statistics

For metric x use the finite supported estimates from v of B draws. Report
original point, v, distinct numerical support, mean, nearest-rank median,
sample SD (divisor v−1) and the equal-tail percentile range at nominal level
L. For p in {(1−L)/2, 1/2, (1+L)/2} take sorted value ceil(vp), one-based.
The lower median convention applies also to even v. With v below two the
range and SD are unavailable. Constant samples are marked degenerate.
These are descriptive choices for development, without registered acceptance
thresholds. A narrow interval with few valid draws can reflect selection bias.

Unavailable = structural abstentions + execution failures + guard stops +
metric-specific unsupported or nonfinite results. Rates use all B requests.
Shared totals apply to every metric. Replicate reasons and SLO states are
counted separately. Candidate selection frequencies split one vote equally
among tied candidates and divide by B. Missing votes remain unallocated.
They measure selection under resampling and cannot establish causal identity.
B1 bounds stay separate from throughput forecasts. Interval-valued capacity
is excluded from exact capacity statistics. No SLO pass is inferred from
missing thresholds, and this single-target interface does no crossing search.

## Reproduction and error sources

The v1 seed scheme addresses bootstrap_group by zero-based draw index and
bootstrap_workflow by index plus selected copy position for hierarchical
draws. Estimator identity and B are absent from those keys. Reuse the same
source order, map and root seed for paired comparisons or longer prefixes.
B3 replay and B4 Monte Carlo retain their own streams. Each fit reuses the
same inner seed sequence, coupling fits to reduce numerical noise. B4 uses
independent repetition streams within a fit. Changing the fitted structure
can change how draws align.

* Execution variation is represented by the B4 within-fit throughput sample SD.
* Numerical error of a simulated mean uses SD / sqrt(R) when available.
  The report averages available inner SDs and MCSEs separately. These averages
  do not estimate the error of the outer median or endpoints. B3 lacks an MCSE.
* Calibration sensitivity is the outer spread. Finite inner simulation and
  finite B can affect it. No variance subtraction is applied.
* Structural gaps remain explicit in abstentions, assumptions and limits.
* Model discrepancy requires independent observations. Repeated simulations
  cannot validate future coverage, parameter confidence or transfer to other
  workloads. Grouped empirical evaluation and coverage checks remain open.

Time scales with B refits plus the original and up to (B+1)R simulations.
Summarization sorts at most B values per metric. Temporary storage includes
draw indices and compact summaries, with one fit at a time. No per-event
traces are retained. See the CLI for planning limits.

See [structural scenarios](STRUCTURAL_UNCERTAINTY.md) for varying assumptions
while holding the source records fixed. Linked bootstrap ranges retain their
valid denominators. They are separate from scenario extrema and inner MCSE.
