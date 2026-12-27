# Decisions

- 4C.1A checks finite-window queueing identities on matched, fully observed
  visits. Use clipped backend intervals when observation is partial. Keep
  [estimator inputs](../docs/VALIDATION_INDEPENDENCE.md) explicit in all
  three regimes, with empirical fixture diagnostics private throughout.

- 4C.1 uses an independent integer-ns event calendar. Within a causal round
  completion and atomic release precede client cancellation, deadline, FIFO
  dispatch, retry eligibility and arrival. Client abandonment leaves accepted
  backend work intact unless cancellation is explicitly propagated.
- Waiting slots exclude workers. Acquire local and shared capacity together.
  Oldest eligible route heads compete across a pool. Equal worker counts give
  the default shared capacity. Record any explicit capacity override separately
  from the v1 configuration hash. The shared pilot uses a single API route.
- Integrate occupancy over the post-warm-up admission window and follow the
  offered cohort through bounded drain. Preserve censoring and separate client
  and backend balances. See [kernel semantics](../docs/SIMULATION_KERNEL.md).

- The B6 fixture uses standard-library asyncio HTTP streams and cold-start windows. Keep server diagnostics out of trace-only calibration. The three pilot graphs now encode the missing-receipt branch and bounded ERP retry explicitly.

- 4A uses strict JSON for configuration to keep Pydantic as the sole runtime
  dependency. Task dependencies encode graph edges once. Pilot service times
  are scalar milliseconds. Estimators will receive observable traces through
  their own interface. Manifest transitions serialize writers with POSIX locks.

- The project continuity files were initialized before application development.
- Generic agent load testing is not a sufficient novelty claim: XPerf, TraceLab,
  MCPMark, replay tools and conventional load testers already cover major parts.
- The recommended research scope is uncertainty-aware, trace-driven prediction
  of multi-service capacity envelopes and first SLO bottlenecks for logical
  agent populations, validated independently on localhost.
- Proceed with GO conditionally; pivot toward a benchmark/schema contribution if
  held-out prediction does not beat strong queueing, replay and empirical
  baselines.
- Adopt a modular local-first architecture: typed schemas, workflow graphs,
  seeded simulation, independent localhost validation, estimators, uncertainty,
  controller and artifact-based analysis/dashboard.
- Treat trace-only capacity prediction as potentially non-identifiable. The
  system must abstain or widen intervals unless known limits or bounded
  multi-level calibration support a defensible estimate.
- Freeze the first vertical slice around the invoice workflow, B0–B4 plus B6,
  grouped held-out configurations and independent validation before adding the
  controller or framework integrations.


- 4C.2 follows independent siblings to completion after a required branch
  fails, cancels descendants and permits continuations during drain. Client
  request slots and backend permits have independent release times.
- Count workflow departures at the measurement end tick as measured, consistent
  with the fixture stop condition. Admit strictly before that tick. Keep
  occupancy integrals half-open and retain incomplete clients explicitly.
- Use the documented fixed retry policy and a complementary receipt case flag.
  Limit the engineering timing check to the unchanged pilot maximum of 32 agents.

- 5A bounded simulator diagnostics confirm equal ERP and inference aggregate
  throughput can arise from different single-worker services with equal
  10 ms demands and equal workflow visit ratios. Doubling the limiting service
  changes modeled throughput. This does not identify an empirical bottleneck.
- Sustainable targets require predeclared epsilon, timeout/rejection limits,
  repetitions, sample and duration minima, and backlog policy. Existing SLO
  configuration does not supply these choices.
- Calibration samples whole admitted workflows by nested deterministic 5/10/25
  selection and explicit cutoff. Run IDs, seeds, paths, configuration and
  diagnostics remain outside feature serialization. Splits group run, scenario,
  branch, infrastructure, seed and correlated batch families.

- 5B records B0 reference logical concurrency separately from workflow sample
  count and target concurrency. B1 response duration is labeled a proxy where
  intrinsic service duration is not observed. Shared-pool capacity requires an
  explicit declaration.
- 5B B2 uses independent stationary M/M/c service queues. Closed-loop
  populations use a bracketed fixed-point approximation with the interactive
  response law. This is not exact finite-population analysis; unsupported
  workflow tail quantities remain unavailable.
- B0's reference exposure and logical concurrency are explicit dataset fields.
  Subsample count, target concurrency and backend request concurrency cannot
  stand in for reference concurrency.
- B2 uses Erlang-B recursion to compute Erlang C stably, then bisection for its
  closed-loop interactive-law approximation. Exact closed-system behavior is
  kept as a separate reference and is not claimed by this approximation.
- 5C.1 B3 draws complete templates uniformly with replacement from an
  independent replay stream. The original calibration size stays fixed.
  A censored source blocks complete-trace replay to avoid selection on future
  outcomes. Sparse inter-case gaps do not determine target think time.
- B3 holds observed client timing fixed by default. Optional resource timing
  replaces the entire round trip with scheduling and an independently
  justified constant hold. It requires complete dependencies, worker and
  pool declarations. It never resamples a failure or adds retries to an
  observed retry history. A newly rejected backend path triggers abstention.
- Replay comparisons report per-point exceedances and preserve simultaneous
  service candidates. Omitted constraints, unknown tails and independent
  validation still prevent sustainable-capacity and causal bottleneck claims.
- 5C.2 fits a fixed B4 model per query. A single observed decision uses
  reached opportunities without smoothing. Multiple linked decisions require
  a declared common probability. Conditional delay sampling uses at least two
  observations per class, otherwise the operation marginal.
- Separate unconstrained empirical delays from declared resource demand.
  Simulate fresh retries only with policy support. A failed repetition
  withholds the aggregate. Average repetition quantiles and retain a separate
  pooled P95. MCSE concerns the simulated mean alone.
- 5D compares deep copies of one approved feature projection. Simulation
  controls apply only to compatible predictors. Pair seeds across grid points,
  keep B1 bounds separate, withhold passes at the planned offer cap and never
  infer exact capacity from an all-pass grid. No SLO is evaluated by default.
- Only attach reference concurrency at calibration build time for an explicitly
  known closed population with exhaustive in-window observations. Preserve
  raw calibration data separately from digest-checked prediction summaries.
- 6A pairs outer workflow or cluster indices across estimators and shares
  inner streams across fits. Keep declarations and B2 reference think time
  fixed. Withhold B0 uncertainty without independent exposures. Use nearest
  ranks conditional on finite supported draws and report all missing mass.
  The development defaults establish no empirical coverage criterion.
- 6B uses unweighted finite structural alternatives and paired streams.
  Keep the original estimate outside the envelope. Require complete metric
  support for factorial interactions and residual-width comparisons. Preserve
  unknown SLO states and all bootstrap abstentions. No new pilot thresholds.
- 6C qualifies decisions from digest-checked saved artifacts. Require
  matching baseline assumptions and query settings to attach bootstrap
  evidence. Report fixed and hypothetical provenance and preserve all
  uncertainty denominators. Keep capacity and deployment decisions
  unavailable without independent evidence. Require named SLO comparisons.
- 6D proposes a sealed, descriptive invoice pilot with 45 scored references
  on the fixture-supported 2/4/6/8/10 grid. Preserve all unsupported,
  censored and invalid outcomes. Compare realized throughput forecasts
  separately from demand bounds. Exact generator knowledge is a controlled
  declaration arm. Freeze remains contingent on explicit approvals and a
  verified scoring harness.
- The pilot adapter uses exhaustive public successes during calibration
  exposure for B0 and keeps sampled workflows separate. B4 uses joint
  any-criterion violation across ten eligible modeled windows. Unanimous
  size-25 controlled predictions across batches supply one decision per
  topology/load cell. The development rehearsal is separate from formal
  scoring, and prediction sealing precedes reference fixture dispatch.
- The registered formal pilot retains the development-exposed N=8 setting
  with fresh seeds and reports a separate descriptive exclusion. Keep the
  numerical pass and operational inconclusive verdict distinct. The
  UTC versus monotonic timing discrepancy is a recorded limitation.
  Preserve all valid cohorts and leave the broader-workload gate closed.
- The operational follow-up keeps the 250 ms SLO and original operational
  gates. Its proposed grid expands through a closed-loop-only fixture
  opt-in capped at 32. The separate protocol uses controlled B3/B4 at
  size 25 plus exhaustive B0, independent seeds and a new seal. The
  dual-clock guard qualifies new slots only. Preserve original outcomes.
- Use the approved operational follow-up on its separate 24-cell grid.
  All 24 references resolved and B4 exceeded the zero false-safe tolerance
  with three false-safe cells. The registered result is NO-GO. B3 had the
  same decisions and lower descriptive error at about one twentieth the
  compute cost. Keep the original numerical pass and the operational failure
  attached to their respective experiments. The broader-workload gate stays
  closed.

## Prospective Milestone 7 amendment

The owner authorized two additional synthetic workflow families, an offline
invoice error investigation and independent descriptive generalization
research based on demonstrated conditional numerical feasibility. Historical
invoice pilot and operational follow-up verdicts, acceptance criteria and
seals are preserved. The operational follow-up verdict remains NO-GO.
Claims of reliable safe concurrency or production-ready autonomy remain
gated. The new formal benchmark requires a separate approval and freeze.
Use declared nominal demand and separately label richer client observations.

The development-only black-box B4 run at N=32 exhausted the offer budget
on both Engineering topologies after reconstructing their graphs.
Preserve the raw outputs and flag the exhaustion in scoring. No numerical
accuracy comparison or eligible coverage credit uses an offer-capped
forecast. The prospective trace comparison stays at its original N=8.

## Formal Milestone 7 conclusion

Use the [frozen generalization study](GENERALIZATION_FREEZE.md) as
descriptive evidence on four synthetic loopback topologies. Controlled
B3 and B4 again beat B0 on aggregate throughput error. B3 had the lower
aggregate throughput and latency error and used about one twentieth of
B4's estimator computation. Preserve B4's isolated cell-level wins
and all structural abstentions. Rich Engineering trace support does
not identify infrastructure capacities. Observed effective holds
exceeded nominal declarations, and P95 underprediction persisted.
Keep the operational NO-GO in force. A future advisory approach would
require independent decision evaluation before assigning any operational
role. [Formal results](GENERALIZATION_RESULTS.md)

## Milestone 8 advisory scope

Use the owner-authorized advisory controller as Milestone 8. Retain the
historical invoice NO-GO. C0–C2 provide fixed and reactive baselines, C3/C4
use the existing controlled predictors and C5 requires observed headroom,
modeled qualification and current forecast agreement. A fresh eligible
observed violation may trigger a bounded decrease during cooldown.
Missing data and unsupported model results remain explicit. Measured
decision overhead is outside the deterministic decision record.

Evaluate policy trajectories with independent local fixture windows and
fresh seeds. The next-state outcome becomes available after a decision
is saved. The assessor requires a same-condition applied proposal and an
eligible observed follow-up for its false-safe denominator. Unobserved
counterfactuals leave regret and unnecessary decreases unavailable.
Approve the proposed study separately before formal collection.

## Formal Milestone 8 conclusion

Read the [approved comparison](CONTROLLER_EVALUATION_RESULTS.md) as
descriptive evidence on two seeded synthetic capacity-change scenarios.
B3 and B4 selected the same actions and used fewer configured agents
than reactive advice. Their descriptive violation reduction came from
nominal Engineering windows. Fixed concurrency recovered the highest
throughput after restoration. C5's lower observed violation count came
with nine abstentions and no eligible forecast-pass follow-ups. Keep
reliability, throughput and information regime distinct. The registered
invoice NO-GO still governs operational claims. Stop at Milestone 8.

## Milestone 9 dashboard boundary

Use a bundled React/Vite application with the standard-library loopback
server. Keep Python as the authority for predictions, scenarios, evidence
qualification and advice. Bundled synthetic features are the only live
forecast source. Historical compact results and user-directed JSON imports
are read-only display evidence. Client cancellation suppresses stale
updates while bounded computation may finish on the server. Persist only
explicitly saved scenario settings in the browser. No new runtime Python
dependency, external publication or milestone expansion.
