# Operational invoice follow-up results

**NO-GO for the registered operational gate.** The independent fixture
resolved all 24 topology/load cells, including nine SLO failures. Controlled
B3 and B4 both predicted the first failure one tested step late in all
three topologies. Each produced three false-safe decisions among 18
evaluable predicted passes, with no false alarms.

The original pilot's numerical pass remains intact. In this separate
study, both controlled estimators again had lower throughput error than
linear B0. B3 had slightly lower error than B4 and used about one twentieth
of its computation time under the registered settings. The broader-workload
gate remains closed.

## Design and measurement

This separate, approved study asks whether controlled estimators can identify
the first tested SLO failure as closed-loop invoice concurrency increases.
The [freeze record](OPERATIONAL_FOLLOWUP_FREEZE.md) binds the analysis
revision, benchmark and prediction seal. It retains the original topology
configurations and uses fresh calibration and reference seeds, including for
the previously tested N=2, 4 and 8. Each topology has three independent N=1
calibration batches. B3 and B4 use the 25-workflow projection and controlled
declarations. B0 extrapolates the exhaustive successful in-window exposure.
All 216 queries were sealed before any B6 slot. The eight audit slots have
no weight in the scored cells.

The independent loopback HTTP fixture measures a five-second cold-start
window with up to one second of drain. Throughput counts successful
in-window completions. Workflow latency includes eligible terminals through
drain. A reference SLO decision requires three unanimous eligible runs.
Each run requires at least 50 eligible terminals, a complete window,
P95 ≤250 ms, observed workflow failures ≤1%, and zero admission rejection
for a pass. Attempt timeouts are diagnostic. B4 uses ten eligible
realizations per batch and permits at most 10% joint any-criterion
exceedance. B3 uses one eligible replay per batch. Three calibration
batches must agree to assign either model a cell decision. B0 has no
registered latency or SLO decision. Full methods are in the
[operational follow-up protocol](OPERATIONAL_FOLLOWUP.md).

## Throughput and latency by operating point

B6 values are medians of three fixture repetitions. Forecasts are means of
the three calibration-conditioned point estimates. Each B4 point estimate
averages ten realization summaries, including ten realization-level P95s.
Decisions are cell-level verdicts under
the registered rules. See the [compact tables](operational_followup_results.json)
for per-batch values, repetition-level observations and exceedance rates.

| Topology | N | B6 workflows/s | B0 | B3 | B4 | B6 P95 ms | B3 P95 ms | B4 P95 ms | SLO B6 / B3 / B4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ERP | 2 | 30.4 | 32.0 | 38.2 | 39.8 | 70.3 | 54.0 | 50.0 | pass / pass / pass |
| ERP | 4 | 57.8 | 64.0 | 76.4 | 79.4 | 77.0 | 54.0 | 50.0 | pass / pass / pass |
| ERP | 8 | 91.0 | 128.0 | 99.4 | 99.2 | 91.1 | 80.1 | 80.0 | pass / pass / pass |
| ERP | 12 | 90.8 | 192.0 | 99.4 | 99.2 | 138.2 | 120.1 | 120.0 | pass / pass / pass |
| ERP | 16 | 90.8 | 256.0 | 99.4 | 99.2 | 180.7 | 160.1 | 160.0 | pass / pass / pass |
| ERP | 20 | 90.6 | 320.0 | 99.4 | 99.2 | 228.1 | 200.1 | 200.0 | pass / pass / pass |
| ERP | 24 | 90.6 | 384.0 | 99.4 | 99.2 | 271.9 | 240.2 | 240.0 | fail / pass / pass |
| ERP | 32 | 90.6 | 512.0 | 99.4 | 99.2 | 359.2 | 320.1 | 320.0 | fail / fail / fail |
| Inference | 2 | 30.4 | 32.3 | 38.3 | 39.8 | 69.8 | 53.9 | 50.0 | pass / pass / pass |
| Inference | 4 | 57.0 | 64.5 | 76.3 | 79.4 | 75.4 | 54.1 | 50.0 | pass / pass / pass |
| Inference | 8 | 91.6 | 129.1 | 99.0 | 99.2 | 88.0 | 80.1 | 80.0 | pass / pass / pass |
| Inference | 12 | 91.4 | 193.6 | 99.0 | 99.2 | 132.4 | 120.1 | 120.0 | pass / pass / pass |
| Inference | 16 | 91.4 | 258.1 | 99.0 | 99.2 | 177.3 | 160.1 | 160.0 | pass / pass / pass |
| Inference | 20 | 91.4 | 322.7 | 99.0 | 99.2 | 224.3 | 200.1 | 200.0 | pass / pass / pass |
| Inference | 24 | 91.6 | 387.2 | 99.0 | 99.2 | 264.2 | 240.1 | 240.0 | fail / pass / pass |
| Inference | 32 | 91.2 | 516.3 | 99.0 | 99.2 | 353.4 | 320.1 | 320.0 | fail / fail / fail |
| Shared API | 2 | 30.2 | 31.7 | 38.1 | 39.7 | 72.9 | 54.4 | 50.0 | pass / pass / pass |
| Shared API | 4 | 56.4 | 63.5 | 60.7 | 61.8 | 84.8 | 80.1 | 80.0 | pass / pass / pass |
| Shared API | 8 | 60.6 | 126.9 | 63.1 | 62.9 | 172.2 | 156.7 | 160.0 | pass / pass / pass |
| Shared API | 12 | 61.6 | 190.4 | 62.3 | 62.7 | 256.4 | 239.9 | 240.0 | fail / pass / pass |
| Shared API | 16 | 60.6 | 253.9 | 62.7 | 63.3 | 341.5 | 320.0 | 320.0 | fail / fail / fail |
| Shared API | 20 | 62.4 | 317.3 | 62.8 | 62.7 | 427.8 | 400.0 | 400.0 | fail / fail / fail |
| Shared API | 24 | 61.4 | 380.8 | 62.9 | 62.7 | 513.6 | 480.0 | 480.0 | fail / fail / fail |
| Shared API | 32 | 60.8 | 507.7 | 61.5 | 62.3 | 685.5 | 640.0 | 639.7 | fail / fail / fail |

## Matched accuracy and cost

Each method supplied 72 numerical forecasts on the same 24 cells. B3 and
B4 supplied every mean and P95 forecast on this matched set. Errors are
calculated before averaging across calibration batches, tested loads and
equally weighted topologies. Reuse of the reference cells across batches
does not provide 72 independent references.

| Method | Throughput MAE, workflows/s | Median relative throughput error | Mean latency MAE, ms | P95 MAE, ms | Prediction computation, s |
|---|---:|---:|---:|---:|---:|
| B0, exhaustive black-box exposure | 164.23 | 182.76% | — | — | 0.00047 |
| B3, controlled replay | 7.42 | 8.89% | 13.93 | 21.98 | 3.47 |
| B4, controlled simulation | 7.88 | 9.01% | 14.22 | 22.77 | 68.25 |

B4 reduced throughput MAE by 95.2% versus B0 on this grid, a descriptive
comparison that changes both the estimator and the available information.
The original pilot's 55.9% reduction remains the registered numerical
result. B3's throughput MAE was 0.46 workflows/s lower than B4's and its
P95 MAE was 0.79 ms lower. B4 took 19.68 times as long as B3 and ran 720
simulated realizations. These are compute costs on this host under these
settings. Lower error here establishes neither a statistically resolved
difference between B3 and B4. The comparison covers one workload family.

Both controlled methods overpredicted throughput on average (B3 by 7.13,
B4 by 7.68 workflows/s) and underpredicted B6 P95 in all 72 comparisons
each. Their largest throughput overpredictions were at inference N=4
(+19.8 and +22.4 workflows/s), where measured throughput had yet to
reach its plateau. Their largest P95 errors were at shared API N=32
(−45.6 and −46.5 ms). Nominal virtual holding times omit some host and
HTTP execution costs and may produce more synchronized service than
the fixture. This comparison cannot isolate how much of the discrepancy
comes from those costs, resource scheduling or other modeling assumptions.

## First tested failure and operational gate

| Topology | B6 tested pass–fail bracket | B3 bracket | B4 bracket | B6 P95 at first failure, ms |
|---|---:|---:|---:|---:|
| ERP | 20–24 | 24–32 | 24–32 | 271.9 |
| Inference | 20–24 | 24–32 | 24–32 | 264.2 |
| Shared API | 8–12 | 12–16 | 12–16 | 256.4 |

All reference and predicted grids were complete and bracketed. Both
estimators matched zero of three first tested failures. These brackets
name observed grid points and leave intermediate loads unevaluated. At
each false-safe cell, all three reference runs exceeded the 250 ms
threshold. All ten B4 realizations in each of the three batches stayed
within the required criteria at those loads. Every scored reference
failure was due to latency. The scored reference runs observed zero
workflow failures, admission rejections or attempt timeouts. The study
therefore does not assess sensitivity to failures on those other axes.

| Arm | Predicted pass / B6 pass | Pass / fail | Fail / pass | Fail / fail | Unknown | Decision coverage |
|---|---:|---:|---:|---:|---:|---:|
| B3, descriptive | 15 | 3 | 0 | 6 | 0 | 24/24 |
| B4, registered | 15 | 3 | 0 | 6 | 0 | 24/24 |

For each controlled arm the false-safe fraction was 3/18 (16.7%) among
evaluable predicted passes. The missed violation fraction was 3/9 (33.3%)
among B6 failures and the false-alarm fraction was 0/15 among B6 passes.
These denominators count unique topology/load cells.

| Registered B4 criterion | Required | Measured | Result |
|---|---:|---:|---|
| Resolved B6 passes | ≥6 cells | 15 | Meets |
| Resolved B6 failures | ≥6 cells | 9 | Meets |
| Evaluable predicted passes | ≥6 cells | 18 | Meets |
| Decision coverage on resolved B6 | ≥80% | 100% | Meets |
| False-safe cells | 0 | 3 | Fails |

The original grid had 14 resolved passes, zero resolved failures and one
unresolved cell, leaving operational utility inconclusive. This follow-up
resolves the diversity requirement and rejects operational acceptance
for the tested predictors and policy. The studies have separate seals,
estimands on different grids and separate acceptance results.

## Measurement reliability and resources

On Apple M3 Pro, macOS 26.6.2 arm64 and Python 3.12.13, all 89 registered
fixture slots completed (nine calibration, 72 scored reference and eight
audits). All 216 prediction queries produced numerical output. There were
no failed, invalid, interrupted or replacement slots. All dual-clock
checks passed. The largest clock disagreement was 0.015 ms and the
longest slot was 5.754 s. Maximum event-loop lag was 20.91 ms overall and
16.04 ms in scored references, below the 50 ms review threshold. The
72 scored slots had at least 151 terminal workflows, with zero unresolved
workflows or cutoff spill. At N=32 all nine scored runs had at least 332
terminals with maximum lag 12.82 ms. The largest within-cell reference
range was 4.0 workflows/s for throughput and 10.17 ms for P95.
The eight unscored audits had the same SLO status as their paired reference
runs, with absolute differences up to 5.2 workflows/s and 26.61 ms P95.
These measures support bounded local measurement at 32 concurrent
agents on this host. Client and server still share an event loop and host.

Fixture time totaled 483.27 s (47.88 calibration, 391.57 scored reference
and 43.82 audit). Prediction work took 71.72 s and scoring 0.75 s.
The first slot start to last slot end monotonic span was 557.22 s.
Artifacts occupied 166.41 MB raw and 18.23 MB compressed
(sum of filewise gzip sizes before report metadata), within both budgets.

The [pre-freeze diagnostics](OPERATIONAL_FOLLOWUP.md) document that the
original black-box B4 withheld 65 predictions for incomplete paths and
60 for inconsistent dependencies. The client-visible predecessor field
could not disambiguate the optional receipt route, and the larger samples
exposed both routes. That limitation is distinct from the controlled
forecasts studied here. The original anomalous UTC spans and scheduler
lag flags are preserved. The available original timing evidence cannot
distinguish host suspension, wall-clock adjustment or another disturbance.
The new endpoint checks found no such discrepancy in this run.

## Offline reproduction

From the repository root with the saved local run directories:

```sh
uv run --offline python -m agentloadlab.pilot_run inspect \
  --protocol research/operational_followup.json \
  --root runs/operational-followup-formal > runs/operational-followup-inspection.json
uv run --offline python examples/operational_followup_summary.py \
  runs/operational-followup-inspection.json > runs/operational-followup-tables.json
cmp research/operational_followup_results.json runs/operational-followup-tables.json
uv run --offline python -m agentloadlab.pilot_run inspect --root runs/pilot-formal
```

Inspection reproduced both formal findings files and verified the receipts,
prediction seals, source artifacts and cohort accounting. A separate
arithmetic check recomputed public exposure counts, nearest-rank P95s,
unanimous cell decisions, marginal and joint modeled rates, and the
false-safe and false-alarm matrices. The follow-up findings file SHA-256 is
`9c2d73eb6e4d7f21e7625258a0f7b03d9fd02143ad04c07da050566151f0398b`.
The compact archive is sufficient to read the results. Rescoring requires
the saved raw artifacts. All claims are limited to the tested synthetic
invoice workflow, topology configurations, concurrency grid and host.

The macOS verification passed 402 tests, Ruff lint and formatting, strict
mypy across 47 source files, and CLI help. There are no dependency changes.
