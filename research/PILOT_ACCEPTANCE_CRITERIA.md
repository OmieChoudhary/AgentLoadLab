# Pilot acceptance and freeze

The pre-freeze [execution amendment](PILOT_EXECUTION.md) governs full
eligibility and joint B4 exceedance. The
[consolidated review](PILOT_PREFREEZE.md) records the development rehearsal
and the proposed policy awaiting scientific approval.

The thresholds below are proposed policies for a synthetic invoice workload.
All new thresholds require approval before reference collection. The
illustrative [example criteria](../examples/prediction_criteria.json) use
100 ms P95 and intentionally small evidence thresholds. The topology files'
250 ms P99 and 95% quality settings are development defaults. This proposal
uses 250 ms **P95** and explicitly registers the different cohort and
business requirement. Its rationale is a hypothetical responsive interactive
invoice workflow with time for several nominal 10 ms serial stages plus
queuing and loopback overhead. Threshold placement is not an inference about
where real saturation occurs. See the [design](PILOT_PREREGISTRATION.md) and
[typed draft](pilot_protocol.json).

## Measurement and SLO

Treat a run as one cold-start interval. Start after listener setup. Admit in
[start, stop), with stop = start + 5 seconds. Use the fixture's <= stop tie
convention for successful completions; the independently scored simulator
must use the same tie convention. Expire follow-up at stop + 1 s. Include
completed drain cases in cohort latency and outcomes. Ledger any events in
the fixture's cancellation/cleanup spill outside cutoff and derive cohort
status from observations by cutoff. Use 1 s per-attempt deadline (including
client wait), fixed closed population, immediate replacement. Track unfinished
clients and still-running backend calls separately. No whole-workflow timeout
is configured. No warm-up, delay after the initial listener measurement
boundary, background load or steady-state interpretation.

| Quantity | Run statistic and decision |
|---|---|
| Successful throughput | Verified workflow completions by stop / 5 s. Drain successes excluded. Primary numerical outcome in workflows/s. No throughput floor |
| Workflow latency | Client terminal minus admission in ms for terminal successes and failures. Mean and nearest-rank P95 (sorted item ceil(0.95 n)); 250 ms P95 maximum. A run with unresolved workflows or <50 eligible terminals has unknown tail for full SLO classification |
| Workflow failure | Terminal non-success / admitted; 1% maximum. Report unresolved fraction separately. Use lower bound failed/admitted and upper bound (failed+unresolved)/admitted. A lower bound above threshold establishes failure; unresolved mass preventing a complete pass stays unknown |
| Admission rejection | Driver drops / offered; 0% maximum under fixed closed population. Backend 429s are distinct attempt outcomes and may affect workflow success |
| Attempt timeout | Timed-out attempts / attempt offers; flag above 1% as diagnostic. Fixture has no comparable workflow-timeout outcome and its default summary fractions refer to requests, not workflows. Separate timeout and rejection diagnostic counts |
| Amplification | Attempts offered / first-attempt operations offered, including attempts that timed out before send |
| Utilization and queues | Assessor only. Busy worker-time / (window × permits), route queue depth average and wait distribution when available. Shared pool usage uses pool permits and summed occupancy. No universal utilization SLO or causal label |
| Verifier / backlog | Success requires verifier match. No separate model-quality score, backlog threshold or service-level latency threshold in joint score |

Exact equality passes. Empty denominators, missing metrics or insufficient
evidence give unknown unless an eligible observed component conclusively
fails. For pass require all three primary limits, no unresolved admissions,
at least 50 terminals and full window. Use at least three scheduled reference
runs per point and unanimous eligible outcomes for resolved pass/fail. A
missing or invalid repetition yields unknown; genuine pass/fail conflict is
inconclusive and retained. For B3 apply its eligible single replay window
point criteria and label the lack of replicated variability. For B4 require
ten successful realizations and no unresolved comparison for a pass. Each
required limit may be exceeded in at most 10% of eligible realizations.
This frequency is conditional modeled evidence. A model's workflow
timeout count (without a whole deadline) cannot substitute for fixture
attempt timeout. The future scorer must verify the same latency cohort,
failure denominator and rejection semantics in stored artifacts.
Where the existing CLI uses a different threshold, cohort or rejection
field, compute an independent comparison from supported run summaries or
declare unknown. In particular do not apply the fixture request error rate
as the workflow failure rate. Register the adapter, SLO mapping and
scripted hand checks before freeze.

Record OS/version, architecture, processor/model/core count, memory, Python
version and event loop, uv lock hash, Git revision and dirty state, local
power mode, hostname alias, available disk, ambient machine/background
state, timing precision, server and HTTP settings, wall/monotonic timestamps,
start lag, event loop lag and dropped arrivals. Reinitialize the listener
and permits per slot. Keep a fixed host, serial run execution, no synthetic
parallel jobs, and log interruptions and host power/thermal state. Startup
is excluded from measured duration. Socket traffic and the driver share
the loop with the server, so event-loop delay and queueing can be associated.
Flag monitor overshoot >50 ms (five times the 10 ms polling interval)
as review-only. Retain it in primary valid results; provide a pre-labelled
sensitivity subset without flagged cells only as a secondary diagnostic.

Classify an incorrect config/seed, truncated/unverifiable trace, broken
conservation, inconsistent clock boundaries or externally interrupted
measurement as invalid, with reason and original row. Timer jitter, failed
verifier, slow runs, dropped requests, guard termination and censoring are
recorded outcomes. Guarded references are incomplete and unknown. Failed
or censored measurements never become zeros except genuine zero successes
during a complete, valid throughput window. Audit five scheduled reruns
with fresh audit seeds and validate schema/accounting and repeatability
descriptively; real-time run hashes need not match. Computational
replay checks compare normalized seeded predictions, excluding timers and
UUIDs. Audit outcomes are excluded from the scored estimator and B6 summaries.
No adaptive replacements or indefinite retries.

## Statistical analysis

B6 numerical reference is the median of the three valid run statistics
per topology/load (all three required). Report the three values and their
range. Empirical discrepancy for an eligible point estimate is forecast
minus this matched reference in the same units and cohort. For each
topology/load/batch/predictor/arm and size, calculate signed error
SE = prediction − reference, AE = |SE| and RAE = AE/|reference| when
reference is nonzero. Report mean AE (primary), median AE, signed bias
mean(SE), RMSE = sqrt(mean(SE²)), and median RAE for eligible denominators,
with no epsilon and an explicit zero-reference count. Report mean latency
and P95 AE in ms as secondary; keep pooled simulated quantiles distinct
from means of per-realization quantiles. Failures, retries, utilization and
guard counts remain descriptives.

P1 uses size 25 for B4 gray and the same batch's exhaustive B0. Use common
matched rows. Within each topology/load average across common calibration
batches, within topology average equally across supported loads, then
average the three topology means equally. Compute relative MAE reduction
(B0 MAE − B4 MAE)/B0 MAE only when B0 MAE > 0. Adequate support requires
at least 36 of the 45 matched rows, at least 12 of 15 in each topology, and
at least four represented loads in each. Freeze eligibility before scoring.
Report both matched and each method's full requested support. Missing
pairs and zero denominators are explicit. No imputation or best-size
selection. This intentionally does not use the broader study's earlier
provisional near-zero percentage metric.

Three calibration batches per topology, three run blocks and three fixed
topologies give within-study repeatability. Reference blocks share a host
and temporal state; each B6 cell is reused across all batches and arms.
Dependence also arises from nested sizes, paired predictions and common
simulation streams. Use descriptive paired differences and topology strata,
no confirmatory p-values, simultaneous interval claims or population-level
CI from these fixed strata. Multiple diagnostics are exploratory, label the
one predeclared primary contrast and disclose all other comparisons. Later
cluster or hierarchical analysis must resample the highest defensible
independent unit, accounting for shared reference blocks and held-out
configurations. Additional simulation runs or bootstrap draws do not
increase independent information.

### Decisions and crossings

At each topology/load use the B6 resolved state. For performance of a
predictor, tabulate predicted pass/fail/unknown by B6 pass/fail/unknown.
One proposed operational decision per topology-point is the unanimous
eligible state across the three B4 gray size-25 batches; otherwise unknown.
Report counts for every estimator, plus the registered operational arm.
Use the following denominators, treating empty denominators as unavailable.

| Metric | Numerator / denominator |
|---|---|
| False-safe fraction | Predicted pass and B6 fail / predicted passes with known B6 |
| Missed violation fraction | Predicted pass and B6 fail / all B6 failures. Also report unknown predictions among B6 failures |
| False alarm or conservative rejection | Predicted fail and B6 pass / all B6 passes. Report false-alarm count separately |
| Decision coverage | Known predictions on known B6 cells / known B6 cells. Also show known predictions / all requested cells |
| Abstention and unknown reference | Each count / all eligible requests, or / all 15 topology-point cells for operational summaries |

A tested pass followed by the next tested failure gives the discrete
crossing bracket. Any missing point gives incomplete evidence; known
pass above known failure demonstrates non-monotonicity even if other points
are incomplete. All pass is right-censored at the largest tested load.
All fail is left-censored at the smallest. Never interpolate a capacity.
Classify bracket compatibility by possible first failing grid indices.
Report exact boundary agreement only when both resolve the same discrete
first failing index; report disjoint sets and unresolved cases separately.
Show a predicted conservative or optimistic shift only for ordered disjoint
sets. A local fixture result cannot establish deployment safety.

Report numerical coverage separately from decision coverage. Count every
query and partition predicted, structural non-identifiability, insufficient
data, unsupported domain, other abstention, execution failure and guards.
Use selective AE on matched supported cases and risk and coverage pairs
for each estimator, size and regime using the registered support rules.
No confidence score, after-the-fact abstention threshold or numeric penalty.

### Bottleneck and uncertainty

Report candidate sets and changes on the same grid with tie and unknown
counts. Reference assessor may record coincident queue pressure, occupancy,
known constraints and SLO observations after prediction freeze. Configuration
names and one maximum utilization do not establish causal labels. Report
descriptive overlap only with independently supported diagnostic candidates
and state their selection criteria. Formal top-k scoring requires a valid
reference label. A follow-up causal study would randomize changes to one
resource cap at fixed workload, compare matched independent blocks and
register interactions and compensating constraints. It is outside this pilot.

Keep 6A finite bootstrap sensitivity and 6B finite scenario envelopes
separate from B4 realization SD, MCSE for the simulated mean, and B6
between-run variability. No primary bootstrap/scenario refits or calibrated
coverage. An explicitly registered auxiliary containment diagnostic could
check whether an exact comparable B6 statistic lies in a descriptive range
and report denominator, finite support and missingness. No probability claim.
Independent validation/calibration and untouched test groups are required
for predictive intervals and exchangeability/shift assessment.

## Positive and negative controls

Perform pre-freeze checks on development-only seeds and fixtures. Keep
controls out of the primary denominator and disclose new control costs.
Existing tests cover single-service queue formula and conservation, serial
and parallel DAG timing, the declared-capacity bound, regime isolation,
replay censoring, demand identification, factorial changes and artifact
guards. Register these checks with exact test identities before freeze.

| Control | Expected result and failure condition | Status |
|---|---|---|
| Single deterministic service, sequential/parallel workflow | Hand-derived service rate and DAG timing agree with test. Wrong bound, makespan or conservation is an engineering failure | Existing estimator/simulation tests and bounded independent loopback tests |
| Declared capacity and known two-resource interaction | Bound changes only under explicitly changed declaration; preserve ties and joint effect. Unreported override or mixed units fails | Existing structural tests |
| Equivalent low-load public traces from different hidden capacities | Identical black projection cannot distinguish hidden capacity. Structural estimate must abstain or identify a conditional assumption. Hidden worker recovery fails | Existing projection and identifiability tests |
| Unknown pool/demand, missing branch, unsupported queue model | Explicit missing assumptions or bounded partial output. Invented demand or unsupported extrapolation marketed as identified fails | Existing simulator and predictor support tests; future scoring dry-run checks ledger |
| Deliberately incorrect hypothetical workers | Conditional what-if may move envelope; it cannot overwrite observed facts or qualify deployment | Existing 6B/6C scenario tests |
| Shift / incomplete measurement and censored latency | Preserve changed cohort or unknown label and coverage accounting. Dropping failures to improve risk fails | Existing schema, trace and evidence checks; add dry-run scoring controls before freeze |

## Proposed acceptance and outcome precedence

Hard engineering and integrity requirements come from the original pilot.
Numerical gates below are new policy proposals. Set them before reference
collection. Preserve valid negative and inconclusive findings.

| Gate | Threshold and denominator | Rationale and consequence |
|---|---|---|
| A Engineering | All registered controls and repository checks pass. Every scored record has valid schema, provenance, clock and conservation checks | Reproducibility prerequisite. Correct before execution or REVISE; corrupted scored evidence can yield FAILURE |
| B Integrity | Zero leakage, seed reuse across partitions, unregistered changes or outcome-driven exclusions. Seal every scored prediction or documented abstention before B6 release | Protect independent comparison. Violation invalidates confirmatory interpretation and yields FAILURE |
| C Measurement | At least 4 of 5 topology points in each topology have complete valid numeric reference and resolved SLO repeats for a full operational claim. Phase budget 900 s and 1 GB compressed cap | Enables most of each grid. Threshold cannot guarantee adequate tail precision. Incomplete coverage yields INCONCLUSIVE for claim; documented correctable harness issue yields REVISE |
| D Feasibility | Report all 45 nominal P1 pairs and planned strata. At least 80% matched overall and per topology, with at least four represented loads per topology | Limits selective missingness. Less support yields INCONCLUSIVE; valid abstention is reportable |
| E P1 utility | At least 10% relative matched macro MAE reduction against B0 with B0 MAE > 0, and lower MAE in at least two topologies | Candidate practical screen, selected before outcomes. Adequate valid evidence below threshold gives NO-GO for this claim. No B4 dominance requirement over B1–B3 |
| F Operational utility | At least six resolved B6 passes and six failures among 15 topology-point cells, at least six evaluable predicted passes, decision coverage ≥80% and zero false-safe cases | Requires observed contrasts and penalizes sparse operational coverage without inventing a loss for abstention. Zero errors in this small grid gives no risk guarantee. Insufficient contrast yields INCONCLUSIVE; false-safe failure blocks the operational claim |
| G Broader workloads | A/B pass and documented pilot acceptance reviewed with C/D and tested claim boundaries. GO requires E/F as well; CONDITIONAL GO requires explicit approval of limited evidence scope | Preserves roadmap pilot gate. Neither code completion nor a valid negative result automatically authorizes expansion |

Evaluate FAILURE first for integrity or unusable scored data. Use REVISE for
repairable protocol or implementation defects discovered before opening B6,
or documented as a separate new registration after release. INCONCLUSIVE
applies when support or crossing resolution is insufficient for the target
claim. NO-GO reports adequate evidence below practical gates for the relevant
claim. GO records all passed gates. CONDITIONAL GO can authorize a narrower
methodology/benchmark direction with explicit review after A/B and usable C/D,
including a valid negative P1 or inconclusive operational result. It carries
no deployment claim and does not waive roadmap approval. Report numerical
and operational outcomes individually as well as the program-level decision.

## Approval inventory and freeze

| Approval | Source and unresolved decision | Proposed resolution and justification |
|---|---|---|
| Design | Pilot design asked for five load points, 5/10/25, three seeds each, several workload factors. Live cap is 10 | A, N=1 calibration, N=2/4/6/8/10 sealed. Defer extra factors. Keeps 45 references and allows strictly out-of-calibration scoring on three known topologies |
| Measurement | Fixture and metric dictionaries differ in timeout, endpoints and failure cohorts | Approve 5 s cold measurement, ≤1 s drain, 12 s slot cap and normalized ledgers. Verify endpoint, cancellation and metric mapping on development evidence before freeze |
| Information | 5B B0 requires exhaustive exposure. Independence contract distinguishes operator declarations and truth | Approve exposure-only B0 interface and controlled gray bundle, with actual provenance and graph/dependency and queue assumptions. Practical gray is a separate future arm unless independent metadata exists |
| SLO | 5A/6C left violation probability, timeout/rejection, completion/window/repetition and backlog policy open | Approve 250 ms P95, 1% workflow failures, zero admission rejection, 1% diagnostic attempt timeout, 50 terminals, full 5 s, unanimous 3 B6 runs, 10 B4 draws and ≤10% modeled exceedance. Backlog and extra quality metrics off; verifier required |
| Acceptance | Protocol and SAP left practical improvement, evidence minima and statistical eligibility unspecified | Approve the descriptive C–G gates above and P1 pairing. No CI or calibration claim from this sample |
| Operations | Original 45–90 runs / 15 min / 1 GB targets were estimates. Harness and independent scoring aren't ready | Approve limits after bounded development timing/size checks, signed split manifest, artifact barrier, scorer/control tests and local environment checks. No B6 outcome access for approval |

The draft JSON's implementation revision identifies audited predictor and
fixture behavior. Its canonical normalized digest uses sorted compact JSON
and SHA-256 over typed values. The recording commit is separate and avoided
in the digest. Validate the draft and all topology identities locally.
Before formal execution resolve the approval table, verify the future
collection/scoring revision and control suite, and store the signed approval
record with the protocol digest, exact implementation and analysis revisions,
configuration hashes, artifact policy and split manifest digest. The separate
typed freeze receipt binds the approved protocol plus benchmark manifest.
A freeze receipt never authorizes launching through the planning example.
Archive this methodology and the exact protocol together in the approved
benchmark manifest, including digests for the approved declaration bundles,
analysis code, split IDs and policies. Hash the completed prediction set and
lock holdout access before the independent B6 operator starts collection.
Use separate credentials or local access controls for sealed outcomes;
honor the trusted-local boundary.

Amend only with a new version, a reason, differenced contents, approval and
new digest. Before reference access replace only with a newly frozen manifest.
After any outcome access retain the original analysis and mark revised analyses
exploratory, or register entirely fresh held-out identities before making a
new confirmatory claim. Evidence of execution defects stays in the ledger.
