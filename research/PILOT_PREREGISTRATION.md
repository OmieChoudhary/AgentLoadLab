# Invoice pilot preregistration draft

Milestone 6D specifies a descriptive within-topology extrapolation pilot.
Can a small calibration sample and explicitly admissible infrastructure
information predict successful throughput and diagnose contention at
unobserved closed-loop populations? A secondary question concerns the first
tested workflow SLO violation. The registered settings concern one synthetic
workflow on one host. The original research targets include sustainable
capacity, causal attribution and calibrated coverage across held-out
configurations. This pilot supplies evidence about feasibility and tested
crossings. The remaining targets need independent follow-up. See
[roadmap](../docs/IMPLEMENTATION_ROADMAP.md), [hypotheses](HYPOTHESES.md),
[experiment protocol](EXPERIMENT_PROTOCOL.md) and [pilot design](PILOT_EXPERIMENT.md).

## Hypotheses

Numbers P1–P8 identify pilot contrasts. Original H1 concerns agent-aware
features versus token-only volume (the token-only comparator is absent);
H2 concerns sparse-trace capacity and calibration; H3 concerns first-bottleneck
detection. The pilot addresses facets of H1–H3. Original H4–H6 concern version
regression and control or joint optimization. Preserve them for later work.

| Contrast | Role and independent unit | Comparison, outcome and expected direction | Evidence against / inconclusive and main confounders |
|---|---|---|---|
| P1 Throughput under contention | Primary. Calibration batch paired at each reference topology-point, analyzed within three fixed topologies | B4 declared-metadata arm at 25 workflows versus exhaustive B0 over all higher loads. Lower matched absolute throughput error | No registered practical gain on adequate matched evidence / incomplete support or budget. Compound comparison includes information and estimator changes, timing mismatch and shared B6 |
| P2 Information | Secondary. Same batch, nested size and target | B4 gray versus B4 black, and comparable B1/B2 number or abstention support. Report error benefit where matched and coverage changes separately | No gain on matched support / one arm lacks outputs. Metadata may be an oracle or induce misspecified service times |
| P3 Sample size | Secondary. One batch contributes all sizes jointly | B1–B4 within regime, 25 versus 5, with 10 intermediate. Better error or support in some strata | No benefit on supported strata / sparse coverage. Nested cases, route coverage and censoring are dependent |
| P4 Replay structure | Exploratory. Synthetic control case or batch | B3 versus B0/B2 for throughput and branch/parallel support. Whole templates retain retry and path correlation | Replay no better on comparable cases / incomplete dependencies or unsupported paths. Timing and model differences prevent attribution to replay alone |
| P5 Stochastic value | Exploratory. Same batch and regime | B4 versus B3 on supported throughput and tails under observed branch variability | No lower matched error / missing branch or tail support. Replay and generative assumptions differ |
| P6 Structural uncertainty | Development control. One declared design | 6B worker/pool alternatives and parameter interactions. Observe directional response or wider finite envelope where expected by the control | No known toy-case sensitivity / unsupported cases. Scenario coverage is finite. No causal empirical test |
| P7 Abstention | Secondary diagnostic. Requested query paired to topology-point | B0–B4 known versus missing declarations and data. Report risk and coverage; expect less unsupported numeric output | Hidden-capacity control asserts a resolved hidden parameter / too few comparable predictions to assess error-coverage tradeoff |
| P8 First tested violation | Secondary. One topology-level sweep with matched batch/regime | B3/B4 versus B6 on conditional decisions, discrete crossing compatibility and false-safe counts. Compare throughput-only B0 as unknown for SLOs | False-safe errors or disjoint resolved brackets / no crossing, mixed repeats or insufficient cells. Reference is a cold-start finite grid |

P1 is the sole primary numerical decision. P2/P3/P7/P8 remain descriptive
with denominators stated. Successful throughput is the practical pilot
endpoint because exact sustainable capacity, causal labels and calibrated
intervals cannot be identified in this design.

## Fixed workload and comparability

Read the typed [ERP](../configs/invoice-erp.json),
[inference](../configs/invoice-inference.json) and
[shared API](../configs/invoice-shared.json) configurations. The auth node
releases docs, ERP and CRM concurrently. ERP leads to DB. Missing receipts
select a receipt visit on the API service after docs. The main API waits for
receipt resolution, CRM and DB. LLM waits for API and docs, then the invoice
source/classification verifier decides match. Fixture probability of a missing
receipt is 0.5. This is private generator truth. Nominal constant holds are
10 ms at all services. All routes have eight workers except the following.

| Topology | Workers reduced to one | Structural interpretation |
|---|---|---|
| ERP | ERP and DB | Sequential distinct resources with reduced capacity |
| Inference | LLM | One reduced-capacity service |
| Shared | API | Receipt and API use the same service semaphore. The shipped configuration has no separate cross-route shared pool |

Configuration cap is 32 logical agents and 64 client request slots. Fixture
enforces at most 10 agents. Queue limit defaults to 64 per route in the fixture.
No configured rate limits or injected failures. ERP permits two retries with
5 ms fixed backoff. Attempt deadline is 1 s including client slot wait.
No whole workflow deadline. Parallel jobs participate in terminal verification.
Zero think time, immediate replacement under fixed closed population, and zero
background load. The fixture caps drain at one second after admissions close,
cancels unfinished clients and retires remaining backend handlers at shutdown.
A timed-out client may leave server work running.

| Boundary | Pilot treatment |
|---|---|
| Timing | Cold fixture measurement starts after the loopback listener is ready. Real HTTP connection/setup per attempt, same Python loop, cooperative timers and nonatomic permit timing. Match duration and cutoff in simulation. Report differences as discrepancy rather than attributing all delay to service demand |
| Outcome and capacity | Successful means the verifier passed. Fixture can continue independent tasks after a node fails. Simulation event ordering, failure propagation, queue binding and cancellation may differ. Require semantic review of comparable cohort and SLO metrics before freeze |
| Public dependencies | Measured request rows record at most one parent. An observed absence of a branch is not a negative decision event. Keep unknown dependencies and rare paths visible. B3/B4 may abstain |
| Outside scope | Simulator levels above 10, separate shared-pool experiments, stochastic background, arrival-mode experiments, workflow variants and injected faults remain diagnostics or follow-up. The existing mixed/parallel/branch graph is the only formal workload. No controlled resource intervention in the primary design |

## Experimental matrix and budget

A is the smallest design matching three held-out seeds, the original
five-point grid and the live fixture. N=1 is calibration only. N=2,4,6,8,10
is the sealed reference grid. N=12,16,20,24,32 from the proposed grid exceed
the fixture limit and remain simulator diagnostics. Even the largest live
point may be below the first violation, in which case report right censoring.
No live exploratory points are appended after outcome release. B and C
illustrate alternatives with the same fixture cap.

| Design | Grid | Reference | Calibration | Audit | Total fixture slots | Queries | B4 realizations | B3 realizations | Collection estimate | Compressed reservation |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 2,4,6,8,10 × 3 | 45 | 9 | 5 | 59 | 1,125 | 2,700 | 270 | 413 s | 747 MB |
| B | 2,3,4,6,8,10 × 5 | 90 | 9 | 9 | 108 | 1,350 | 3,240 | 324 | 756 s | 1,184 MB |
| C | 2–10 × 5 | 135 | 9 | 14 | 158 | 2,025 | 4,860 | 486 | 1,106 s | 1,719 MB |

Exact counts include one B0 exposure-based query per batch and target
(45 for A), and 270 queries for each of B1 through B4 (nine batches × three
sizes × five points × two regimes). B0 is regime-invariant and broadcasts
one result for pairing without multiplying the denominator. For A, 45
batch-point pairs enter P1 and those pairs share 15 reference cell summaries.
Predicted rows and B4 realizations are not independent
empirical samples. Planned bootstrap and structural refits are zero.

Reservations assume 5 seconds of measurement, at most 1 second of drain,
and 1 second of process/serialization allowance per fixture slot. A totals
295 measured seconds, at most 59 seconds of drain and 59 seconds of overhead.
A 12-second per-slot wall cap implies 708 seconds for fixture slots excluding
analysis and external interruption. A separate 900-second session stop governs
fixture collection time. Storage is a planning reservation of 8 MB compressed
per fixture slot, 0.2 MB per query, 50 MB for summaries and ledgers. Check
both raw temporary disk free space and retained compressed storage before
launch. Preserve protected evidence and stop new work at the cap. A reserves
up to 89.1M virtual events and 4.455M offers; per realization caps are 30,000
events and 1,500 offers. Prediction time depends on host and case complexity.
For illustration, at 25,000 events/s, the full event cap would take about
59 minutes before overhead. This is an assumed sensitivity calculation and
the 15-minute target concerns fixture collection. A pre-freeze development
timing audit must confirm feasibility or require a transparent scope revision.
B exceeds the selected artifact and compute reserves; C also exceeds
reference and duration budgets. Do not silently downgrade an active study.

## Calibration, partitions and provenance

A calibration group is one fresh N=1 client-facing run, serially collected
in each of three balanced blocks (one per topology per block). Admit for 5 s.
A workflow qualifies by observed admission during the window, independent
of verifier outcome or completion. Use the registered cutoff at the end of
bounded follow-up. Preserve failures, timeout and retry histories, incomplete
work and attempt/parent identifiers. Slice all features at cutoff and keep
drain completions eligible without counting them in in-window throughput.
Shuffle eligible workflow identifiers once with the registered sampling seed
and use prefixes 5, 10, 25. Insufficient admission count leaves the relevant
size unavailable. Failed runs and unsupported queries remain in their
denominators. Group identity is the run/batch and remains administrative.

B0 needs an exhaustive exposure summary on the same client-visible
calibration source, separately counted from all successful in-window
departures divided by 5 s at N=1. Register the existing B0 equation
X(N)=N×X(1). Existing Features encodes only 5/10/25 samples. The pilot runner
must verify an exposure-only adapter or record B0 unavailable under the
existing API. Sample case counts cannot substitute for an exhaustive rate.
Freeze requires a verified B0 path; no new predictor is proposed.

Calibration and reference use disjoint identities, seed roles and load
conditions. Reference runs are generated after prediction freeze. Development
and validation-only checks use separate registered identities and no
evaluation-tuning feedback. The three topologies and workflow are already
known. This is new measurement and higher-load prediction within these
topologies. Whole-family/configuration held-out evaluation is reserved for
the broader study.

| Field | Black | Gray | Controlled white |
|---|---|---|---|
| Client attempts, observable ordering/outcomes and timestamps | Approved projection | Same | Simulated traces only |
| Client N, exposure, deadline and think time | Registered observable client policy | Same | Declared controls |
| Workers, queue, quota, pool and service holding time | Unknown unless identified by admissible model | Independently signed operator metadata with source and per-field evidence; approve exact bundle before execution | Explicit simulation model |
| Graph, retries, branch and failure probabilities | Observed evidence up to cutoff | Documented public graph/policy if pre-approved. Infer probabilities from permitted observations; no generator probabilities in practical arm | Full declared synthetic settings |
| Exact topology signature and seed | Administrative only | Administrative only | Private model fixture parameters allowed in controlled simulation |
| Private queues, runtime timings, test futures and B6 labels | Withheld | Withheld | Withheld for empirical reference |

For feasibility, propose a **controlled gray declarations arm** with explicitly
copied worker counts and nominal 10 ms holds and a declared invoice graph and
retry limits. Register JSON and provenance before freeze. Treat these as
generator-informed metadata, an upper-information comparison, separate from
any practical independent gray arm. Leave branch probability and realized
failure knowledge out, leave undisclosed limits unknown, and disclose the
nonbinding-queue assumption. A practical gray claim needs independently
justified values. No measured-local white runs are valid under Features.
Freeze records actual arm manifests and either validates the declared fields
or withdraws the claim before any reference release.

Copy provenance and observable-only projections through an allowlisted
handoff, with randomized batch IDs and topology labels remaining blinded
administrative metadata. Reserve calibration seed namespaces by group and
sampling; use separate development, simulation, Monte Carlo, bootstrap,
reference, scenario, order, negative-control and audit roles. The planner
uses domain-separated addressable seeds, deterministic shuffles by phase
and block, and an independent audit selection. Prefix sizes share a sampling
order. Matched simulation draws can share seeds when random operations have
the same meaning, with repetitions independently addressed per estimate.
Simulation draws cannot pair fixture timing noise. Local repetitions with
different seeds still share host context. Record actual dispatch order.

### Development exposure ledger

Previously observed evidence includes [5A diagnostic sweeps](PILOT_DIAGNOSTICS.md)
(three topology configs, seeds 41–43, N=1/10/20/32 and capped resource
perturbations), [predictor diagnostics](PREDICTOR_DIAGNOSTICS.md) (synthetic
variable demand, duration and nested-branch checks), prior virtual sanity
sweeps, synthetic mathematical checks, 4B fixture smoke and automated
loopback tests, and the simulated 5D/6A/6B/6C invoice quick starts and evidence
examples (seeds 41/42 among their settings). Exclude all artifacts and future
repeats of those identities from scoring and calibration. Developers have
seen topology parameters and modeled trends. No SLO cutpoint was estimated
from held-out data. Register novel namespaces before collection.

## Estimator eligibility

All entries remain conditional on result support. F/T/R are workflow failure,
workflow timeout and logical admission rejection. A candidate is an estimator
hypothesis, never empirical truth.

| Method | Throughput | Mean / P95 | Failure, retry | SLO / candidate | Regimes | Sensitivities and B6 comparison |
|---|---|---|---|---|---|---|
| B0 | Linear forecast from valid exhaustive exposure | — / — | — | — / — | Black, gray invariant; white control possible | No pilot bootstrap without independent exposure design, no structural capacity estimate. Score throughput |
| B1 | Analytical bound or duration-proxy bound | Observed calibration mean only / — | — | — / demand-bound candidates | Black often unidentified, gray or simulated white with verified inputs | 6A conditional bootstrap of identified metrics, 6B resource overrides. Compare bound diagnostics only |
| B2 | Queue-model forecast | Approximate mean where supported / workflow tail unsupported | — | Workflow complete SLO unsupported / limiting candidates | Black often unidentified, gray and simulated white conditional | 6A/6B supported estimates. Compare throughput and matched mean only |
| B3 | Seeded template replay | Mean / P95 when uncensored | Conditional outcome and retry | Supported replay window criteria / service-threshold candidates | Black observed-delay, gray declared resources where admissible, white simulated controls | 6A/6B if supported. Compare matched cohorts, delay semantics and SLO support |
| B4 | Mean across ten valid seeded realizations | Mean / mean of per-realization P95, pooled P95 separately | Conditional outcomes and amplification | Realization exceedance criteria / candidates where service thresholds declared | Black empirical timing, gray declared resources, white simulated controls | 6A/6B if supported. Compare forecast quantities and decision support |
| B6 | Measured success rate | Measured terminal mean / nearest rank P95 | Measured failures and attempts | Replicated tested states / assessor-only queue pressure | Private independent reference | Reference variability across runs |
| B5 / Agar | Unimplemented in this pilot | — | — | — | — | Separate future registration requires admissible method/data |

B3 default black observed timing, gray declared timing only on supported
trace dependencies and complete holds. B4 retains its existing stochastic
semantics. Use identical windows and policy where feasible. An estimator can
return legitimate partial output. B3/B4 report supported F/T/R prediction
fields, with workflow timeouts separate from attempt timeouts. B0–B2
provide no full modeled decision under the registered criteria. For B1 report reference > bound counts
over matched eligible comparisons, excess max(0, measured−bound) in
workflows/s, and measured/bound when bound > 0. Stratify actual intrinsic
demand versus response-time proxy and only call the former a bound under
compatible resource/visit assumptions. Finite-window random exceedance is
not evidence of mathematical contradiction by itself.

See [acceptance and freeze rules](PILOT_ACCEPTANCE_CRITERIA.md) for measurement,
scoring, controls, thresholds and unresolved approvals.
