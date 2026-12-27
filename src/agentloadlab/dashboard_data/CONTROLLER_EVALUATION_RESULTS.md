# Formal localhost scaling advisory results

**Predictive advice did not materially improve throughput over reactive
advice.** B3 and B4 achieved **51.23** and **51.17 workflows/s** versus
**51.15** for reactive C1. Both predictive policies reduced violating
windows from **10 to 8 out of 24**, and both used fewer configured agents
on average. Fixed N=8 delivered the most work at **65.08 workflows/s**
with **8 violations**. Evidence-aware C5 had the fewest violations
(**7**), the lowest configured population (**6.00 agents** on average),
and the lowest throughput (**50.56 workflows/s**).

The study completed **four calibration datasets, 20 trajectories, and
120 sequential policy windows**. These were experimental proposals
applied only to subsequent synthetic loopback fixtures. The historical
invoice operational verdict remains **NO-GO**.

## Registered design and information boundaries

The [approved study](CONTROLLER_EVALUATION.md) and [freeze](CONTROLLER_EVALUATION_FREEZE.md)
registered C0 fixed, C1 reactive, C3 B3 replay, C4 B4 stochastic and C5
evidence-aware B3. C2 AIMD was outside the registered comparison. Two seed
blocks per topology supplied four independent N=1 calibrations of 25
workflows. Twenty trajectories each began at N=8 on the grid 2, 4, 6, 8,
12, 16. Each ran two nominal, two reduced and two restored two-second
measurement windows. Support's API/account pool dropped from two workers
to one and Engineering inference from three workers to one. Each returned
to its nominal configuration in the restored windows. Treatment order was
seeded and paired policies shared per-epoch generator seeds within blocks.

The fixture driver alone knew the upcoming regime and changed the capacity
configuration. Every policy received the same public observation fields,
released after its own window and drain. The values depended on the
population it had used. C0 ignores those values for its fixed action.
C1 uses measured thresholds. C3, C4 and C5 use observations plus forecasts
with the calibrated nominal graph and resource declarations. C0 and C1
did not use those declarations for their choices. No model received a
new capacity declaration during the run. A violation-triggered decrease
responded to an observed outcome without identifying the resource change.
An assessor opened private resource occupancy diagnostics after collection.
Predictive versus reactive comparisons therefore combine decision rules
and information access.

The runner saved each decision before dispatching the next independent
loopback window. Advice affected only the next fixture population. The
new window began after drain, decision computation and fixture setup.
Throughput is in-window successful work divided by measurement seconds.
The runtime totals count those delays separately. Common random seeds
pair generator settings, but trajectories at different populations may
realize different workflow and service histories. They provide observed
policy outcomes and no counterfactual performance for unvisited
populations.

The primary descriptive comparison pairs B3 and C1 at topology/block
level. A violating window has an eligible public metric beyond the
synthetic 180 ms P95 or zero failure, workflow-timeout or admission-rejection
threshold. Violation seconds are whole-window exposure. They do not
resolve individual violation intervals. The false-safe denominator
requires a forecast-pass candidate, followed by an eligible observed
window in the same regime at the recommended population. It includes
holding at a forecast-pass population. The unit is an eligible follow-up,
not a modeled realization. All comparisons are descriptive with two
independent seed blocks per topology. Pooled latency, configured
agent-second efficiency and resource occupancy are exploratory summaries.

## Table 1. Overall comparison

| Policy | Successes | Workflows/s | Violating windows | Coverage | Proposal reversals |
| --- | --- | --- | --- | --- | --- |
| C0 | 3124 | 65.08 | 8/24 | 100.0% | 0 |
| C1 | 2455 | 51.15 | 10/24 | 100.0% | 8 |
| C3 | 2459 | 51.23 | 8/24 | 100.0% | 6 |
| C4 | 2456 | 51.17 | 8/24 | 100.0% | 6 |
| C5 | 2427 | 50.56 | 7/24 | 62.5% | 2 |

## Table 2. Throughput and configured resource exposure

| Family | Policy | Workflows/s | Mean N | Peak N | Workflows/configured agent-s | Violations |
| --- | --- | --- | --- | --- | --- | --- |
| Engineering | C0 | 53.71 | 8.00 | 8 | 6.71 | 4 |
| Engineering | C1 | 37.71 | 6.00 | 12 | 6.28 | 6 |
| Engineering | C3 | 37.67 | 5.33 | 8 | 7.06 | 4 |
| Engineering | C4 | 37.58 | 5.33 | 8 | 7.05 | 4 |
| Engineering | C5 | 37.92 | 5.33 | 8 | 7.11 | 4 |
| Support | C0 | 76.46 | 8.00 | 8 | 9.56 | 4 |
| Support | C1 | 64.58 | 8.00 | 12 | 8.07 | 4 |
| Support | C3 | 64.79 | 8.00 | 12 | 8.10 | 4 |
| Support | C4 | 64.75 | 8.00 | 12 | 8.09 | 4 |
| Support | C5 | 63.21 | 6.67 | 12 | 9.48 | 3 |

The denominator uses configured fixture population integrated over valid measurement windows. Active agent occupancy and monetary cost are separate quantities.

## Table 3. Latency and observed constraint violations

| Scope | Policy | Mean (ms) | Pooled P95 (ms) | Mean window P95 (ms) | Violating/evaluable | Violating-window s |
| --- | --- | --- | --- | --- | --- | --- |
| All | C0 | 119.74 | 270.37 | 188.60 | 8/24 | 16.0 |
| All | C1 | 132.84 | 294.90 | 183.48 | 10/24 | 20.0 |
| All | C3 | 126.61 | 297.05 | 177.45 | 8/24 | 16.0 |
| All | C4 | 126.78 | 291.16 | 176.78 | 8/24 | 16.0 |
| All | C5 | 115.85 | 268.58 | 164.14 | 7/24 | 14.0 |
| Engineering | C0 | 144.84 | 385.72 | 230.19 | 4/12 | 8.0 |
| Engineering | C1 | 154.06 | 314.56 | 200.11 | 6/12 | 12.0 |
| Engineering | C3 | 137.85 | 316.04 | 188.24 | 4/12 | 8.0 |
| Engineering | C4 | 137.94 | 325.52 | 187.17 | 4/12 | 8.0 |
| Engineering | C5 | 137.10 | 314.23 | 187.72 | 4/12 | 8.0 |
| Support | C0 | 101.74 | 203.45 | 147.02 | 4/12 | 8.0 |
| Support | C1 | 120.25 | 290.25 | 166.85 | 4/12 | 8.0 |
| Support | C3 | 120.02 | 285.96 | 166.66 | 4/12 | 8.0 |
| Support | C4 | 120.25 | 280.74 | 166.40 | 4/12 | 8.0 |
| Support | C5 | 102.90 | 207.57 | 140.55 | 3/12 | 6.0 |

Latency summaries pool terminal workflows through the eligible drain cutoff. Mean window P95 gives each measured window equal weight. A pooled P95 does not determine a window’s constraint status.

## Table 4. Realized follow-up on eligible forecast passes

| Scope | Policy | False-safe | Denominator | Fraction |
| --- | --- | --- | --- | --- |
| All | C0 | 0 | 0 | — |
| All | C1 | 0 | 0 | — |
| All | C3 | 0 | 4 | 0.0% |
| All | C4 | 0 | 4 | 0.0% |
| All | C5 | 0 | 0 | — |
| Engineering | C0 | 0 | 0 | — |
| Engineering | C1 | 0 | 0 | — |
| Engineering | C3 | 0 | 2 | 0.0% |
| Engineering | C4 | 0 | 2 | 0.0% |
| Engineering | C5 | 0 | 0 | — |
| Support | C0 | 0 | 0 | — |
| Support | C1 | 0 | 0 | — |
| Support | C3 | 0 | 2 | 0.0% |
| Support | C4 | 0 | 2 | 0.0% |
| Support | C5 | 0 | 0 | — |

## Table 5. Proposals and applied stability

| Policy | Up | Down | Hold | Abstain | Applied changes | Proposal reversals | Observed reversals |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C0 | 0 | 0 | 24 | 0 | 0 | 0 | 0 |
| C1 | 8 | 10 | 6 | 0 | 14 | 8 | 4 |
| C3 | 6 | 8 | 10 | 0 | 10 | 6 | 2 |
| C4 | 6 | 8 | 10 | 0 | 10 | 6 | 2 |
| C5 | 2 | 7 | 6 | 9 | 8 | 2 | 1 |

## Table 6. Response to the capacity reduction

| Family | Policy | Last nominal advice (blocks 1 / 2) | First reduced advice (blocks 1 / 2) | Reduced violations (of 4) | Reduced mean N | Bottleneck busy |
| --- | --- | --- | --- | --- | --- | --- |
| Engineering | C0 | 8→8 (hold) / 8→8 (hold) | 8→8 (hold) / 8→8 (hold) | 4 | 8.00 | 97.9% |
| Engineering | C1 | 12→8 (↓) / 12→8 (↓) | 8→4 (↓) / 8→4 (↓) | 4 | 6.00 | 97.7% |
| Engineering | C3 | 8→8 (hold) / 8→8 (hold) | 8→4 (↓) / 8→4 (↓) | 4 | 6.00 | 97.9% |
| Engineering | C4 | 8→8 (hold) / 8→8 (hold) | 8→4 (↓) / 8→4 (↓) | 4 | 6.00 | 97.9% |
| Engineering | C5 | 8→8 (hold) / 8→8 (hold) | 8→4 (↓) / 8→4 (↓) | 4 | 6.00 | 98.1% |
| Support | C0 | 8→8 (hold) / 8→8 (hold) | 8→8 (hold) / 8→8 (hold) | 4 | 8.00 | 97.9% |
| Support | C1 | 12→12 (hold) / 12→12 (hold) | 12→8 (↓) / 12→8 (↓) | 4 | 10.00 | 97.6% |
| Support | C3 | 12→12 (hold) / 12→12 (hold) | 12→8 (↓) / 12→8 (↓) | 4 | 10.00 | 97.7% |
| Support | C4 | 12→12 (hold) / 12→12 (hold) | 12→8 (↓) / 12→8 (↓) | 4 | 10.00 | 97.9% |
| Support | C5 | 8→12 (↑) / 8→— (abstain) | 12→8 (↓) / 8→4 (↓) | 3 | 8.00 | 95.3% |

## Table 7. Recovery following restoration

| Family | Policy | First restored advice (blocks 1 / 2) | Nominal workflows/s | Reduced workflows/s | Restored workflows/s | Restored violations | Observed recovery span (s, B1 / B2) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Engineering | C0 | 8→8 (hold) / 8→8 (hold) | 69.88 | 22.25 | 69.00 | 0 | 7.12 / 7.02 |
| Engineering | C1 | 2→2 (hold) / 2→2 (hold) | 69.88 | 22.38 | 20.88 | 0 | 9.37 / 9.38 |
| Engineering | C3 | 2→2 (hold) / 2→2 (hold) | 69.62 | 22.38 | 21.00 | 0 | 6.99 / 6.94 |
| Engineering | C4 | 2→2 (hold) / 2→2 (hold) | 69.50 | 22.25 | 21.00 | 0 | 7.02 / 6.88 |
| Engineering | C5 | 2→2 (hold) / 2→2 (hold) | 70.25 | 22.38 | 21.12 | 0 | 6.95 / 6.94 |
| Support | C0 | 8→8 (hold) / 8→8 (hold) | 91.25 | 48.38 | 89.75 | 0 | 6.92 / 6.81 |
| Support | C1 | 4→4 (hold) / 4→4 (hold) | 93.62 | 47.75 | 52.38 | 0 | 6.88 / 6.92 |
| Support | C3 | 4→4 (hold) / 4→4 (hold) | 93.38 | 48.12 | 52.88 | 0 | 6.82 / 7.03 |
| Support | C4 | 4→4 (hold) / 4→4 (hold) | 93.12 | 48.38 | 52.75 | 0 | 6.86 / 6.89 |
| Support | C5 | 4→4 (hold) / 4→— (abstain) | 90.88 | 47.12 | 51.62 | 0 | 6.81 / 4.50 |

A recovery span runs from the onset of the first violating measurement window to the end of the next eligible passing window. It does not resolve the time of recovery within a window. The table shows the first such span per trajectory.

## Table 8. Forecast and total decision compute

| Policy | Forecast queries | Forecast seconds | Total decision seconds |
| --- | --- | --- | --- |
| C0 | 0 | 0.000 | 0.007 |
| C1 | 0 | 0.000 | 0.007 |
| C3 | 38 | 0.774 | 0.791 |
| C4 | 44 | 6.758 | 6.797 |
| C5 | 34 | 0.697 | 0.713 |

## Table 9. Decision coverage and abstentions

| Policy | Decisions | Coverage | Abstentions | Abstention fraction | Recorded abstention reasons |
| --- | --- | --- | --- | --- | --- |
| C0 | 24 | 100.0% | 0 | 0.0% | — |
| C1 | 24 | 100.0% | 0 | 0.0% | — |
| C3 | 24 | 100.0% | 0 | 0.0% | — |
| C4 | 24 | 100.0% | 0 | 0.0% | — |
| C5 | 24 | 62.5% | 9 | 37.5% | `current_forecast_observation_conflict_or_missing` (5), `insufficient_consistent_observed_headroom` (4) |

## Table 10. Experimental integrity and measurement quality

| Measure | Result |
| --- | --- |
| Fixture slots | 124/124 complete |
| Calibrations and policy windows | 4 / 120 |
| Trajectories | 20 |
| Measured workflow terminals | 13745 |
| Workflow failures / attempt timeouts / admission rejections | 0 / 0 / 0 |
| Censored workflows / attempt spill / invalid cohorts | 0 / 0 / 0 |
| Peak fixture loop lag, policy measurement | 14.52 ms |
| Maximum clock span disagreement | 0.038 ms |
| Longest slot | 4.330 s |
| Total fixture time / end-to-end slot span | 304.17 s / 314.73 s |
| Raw / gzip-equivalent storage | 120.01 MB / 12.27 MB |

## Supplement. Results by independent trajectory

| Family | Block | Policy | Successful work | Workflows/s | Mean/P95 (ms) | Violation windows | Mean N | False-safe/evaluable | Queries | Decision s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Engineering | 1 | C0 | 646 | 53.83 | 144.85 / 386.67 | 2 | 8.00 | 0/0 | 0 | 0.001 |
| Engineering | 1 | C1 | 453 | 37.75 | 153.91 / 314.56 | 3 | 6.00 | 0/0 | 0 | 0.002 |
| Engineering | 1 | C3 | 454 | 37.83 | 137.54 / 311.85 | 2 | 5.33 | 0/1 | 11 | 0.212 |
| Engineering | 1 | C4 | 451 | 37.58 | 137.95 / 325.52 | 2 | 5.33 | 0/1 | 11 | 1.349 |
| Engineering | 1 | C5 | 457 | 38.08 | 136.50 / 313.72 | 2 | 5.33 | 0/0 | 7 | 0.117 |
| Engineering | 2 | C0 | 643 | 53.58 | 144.84 / 384.51 | 2 | 8.00 | 0/0 | 0 | 0.002 |
| Engineering | 2 | C1 | 452 | 37.67 | 154.21 / 313.53 | 3 | 6.00 | 0/0 | 0 | 0.002 |
| Engineering | 2 | C3 | 450 | 37.50 | 138.17 / 316.04 | 2 | 5.33 | 0/1 | 11 | 0.192 |
| Engineering | 2 | C4 | 451 | 37.58 | 137.92 / 313.91 | 2 | 5.33 | 0/1 | 11 | 1.340 |
| Engineering | 2 | C5 | 453 | 37.75 | 137.70 / 314.23 | 2 | 5.33 | 0/0 | 7 | 0.118 |
| Support | 1 | C0 | 912 | 76.00 | 102.41 / 202.90 | 2 | 8.00 | 0/0 | 0 | 0.002 |
| Support | 1 | C1 | 767 | 63.92 | 121.14 / 299.88 | 2 | 8.00 | 0/0 | 0 | 0.002 |
| Support | 1 | C3 | 778 | 64.83 | 119.73 / 295.51 | 2 | 8.00 | 0/1 | 8 | 0.194 |
| Support | 1 | C4 | 771 | 64.25 | 121.22 / 298.17 | 2 | 8.00 | 0/1 | 11 | 1.983 |
| Support | 1 | C5 | 760 | 63.33 | 112.72 / 296.56 | 2 | 7.33 | 0/0 | 8 | 0.186 |
| Support | 2 | C0 | 923 | 76.92 | 101.07 / 203.45 | 2 | 8.00 | 0/0 | 0 | 0.002 |
| Support | 2 | C1 | 783 | 65.25 | 119.37 / 281.15 | 2 | 8.00 | 0/0 | 0 | 0.002 |
| Support | 2 | C3 | 777 | 64.75 | 120.31 / 274.98 | 2 | 8.00 | 0/1 | 8 | 0.193 |
| Support | 2 | C4 | 783 | 65.25 | 119.29 / 276.18 | 2 | 8.00 | 0/1 | 11 | 2.125 |
| Support | 2 | C5 | 757 | 63.08 | 92.94 / 184.88 | 1 | 6.00 | 0/0 | 12 | 0.292 |

## Supplement. Outcomes by capacity regime and family

| Family | Regime | Policy | Workflows/s | Mean/P95 (ms) | Violating windows | Mean N |
| --- | --- | --- | --- | --- | --- | --- |
| Engineering | nominal | C0 | 69.88 | 110.96 / 136.31 | 0 | 8.00 |
| Engineering | nominal | C1 | 69.88 | 138.09 / 201.19 | 2 | 10.00 |
| Engineering | nominal | C3 | 69.62 | 111.30 / 137.55 | 0 | 8.00 |
| Engineering | nominal | C4 | 69.50 | 111.62 / 136.15 | 0 | 8.00 |
| Engineering | nominal | C5 | 70.25 | 110.90 / 136.09 | 0 | 8.00 |
| Engineering | reduced | C0 | 22.25 | 331.21 / 416.35 | 4 | 8.00 |
| Engineering | reduced | C1 | 22.38 | 253.61 / 404.45 | 4 | 6.00 |
| Engineering | reduced | C3 | 22.38 | 253.69 / 405.50 | 4 | 6.00 |
| Engineering | reduced | C4 | 22.25 | 253.53 / 404.84 | 4 | 6.00 |
| Engineering | reduced | C5 | 22.38 | 252.73 / 406.17 | 4 | 6.00 |
| Engineering | restored | C0 | 69.00 | 112.11 / 138.33 | 0 | 8.00 |
| Engineering | restored | C1 | 20.88 | 93.26 / 108.79 | 0 | 2.00 |
| Engineering | restored | C3 | 21.00 | 93.11 / 108.80 | 0 | 2.00 |
| Engineering | restored | C4 | 21.00 | 93.21 / 107.43 | 0 | 2.00 |
| Engineering | restored | C5 | 21.12 | 92.38 / 108.98 | 0 | 2.00 |
| Support | nominal | C0 | 91.25 | 85.62 / 110.19 | 0 | 8.00 |
| Support | nominal | C1 | 93.62 | 103.80 / 156.56 | 0 | 10.00 |
| Support | nominal | C3 | 93.38 | 104.05 / 156.32 | 0 | 10.00 |
| Support | nominal | C4 | 93.12 | 104.46 / 157.82 | 0 | 10.00 |
| Support | nominal | C5 | 90.88 | 86.19 / 110.03 | 0 | 8.00 |
| Support | reduced | C0 | 48.38 | 157.88 / 219.93 | 4 | 8.00 |
| Support | reduced | C1 | 47.75 | 197.37 / 326.75 | 4 | 10.00 |
| Support | reduced | C3 | 48.12 | 196.92 / 321.60 | 4 | 10.00 |
| Support | reduced | C4 | 48.38 | 196.31 / 320.20 | 4 | 10.00 |
| Support | reduced | C5 | 47.12 | 162.34 / 312.56 | 3 | 8.00 |
| Support | restored | C0 | 89.75 | 86.75 / 111.77 | 0 | 8.00 |
| Support | restored | C1 | 52.38 | 75.27 / 90.79 | 0 | 4.00 |
| Support | restored | C3 | 52.88 | 74.21 / 90.15 | 0 | 4.00 |
| Support | restored | C4 | 52.75 | 74.40 / 92.54 | 0 | 4.00 |
| Support | restored | C5 | 51.62 | 75.78 / 91.93 | 0 | 4.00 |

## Supplement. Representative chronological traces

| Family and policy (block 1) | Epoch | Regime | N | Observed workflows/s | Observed P95 (ms) | Advice | Reason | Next measured workflows/s / P95 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Engineering C3 | 1 | nominal | 8 | 70.50 | 137.57 | 8→8 (hold) | best_eligible_candidate | 69.00 / 137.55 |
| Engineering C3 | 2 | nominal | 8 | 69.00 | 137.55 | 8→8 (hold) | best_eligible_candidate | 22.50 / 417.76 |
| Engineering C3 | 3 | reduced | 8 | 22.50 | 417.76 | 8→4 (↓) | observed_constraint_violation | 22.00 / 219.60 |
| Engineering C3 | 4 | reduced | 4 | 22.00 | 219.60 | 4→2 (↓) | observed_constraint_violation | 21.50 / 108.32 |
| Engineering C3 | 5 | restored | 2 | 21.50 | 108.32 | 2→2 (hold) | cooldown | 21.50 / 108.11 |
| Engineering C3 | 6 | restored | 2 | 21.50 | 108.11 | 2→6 (↑) | best_eligible_candidate | — |
| Support C1 | 1 | nominal | 8 | 92.00 | 111.46 | 8→12 (↑) | observed_headroom | 92.50 / 159.24 |
| Support C1 | 2 | nominal | 12 | 92.50 | 159.24 | 12→12 (hold) | cooldown | 46.00 / 335.96 |
| Support C1 | 3 | reduced | 12 | 46.00 | 335.96 | 12→8 (↓) | observed_constraint_violation | 49.50 / 215.03 |
| Support C1 | 4 | reduced | 8 | 49.50 | 215.03 | 8→4 (↓) | observed_constraint_violation | 52.00 / 91.24 |
| Support C1 | 5 | restored | 4 | 52.00 | 91.24 | 4→4 (hold) | cooldown | 51.50 / 91.43 |
| Support C1 | 6 | restored | 4 | 51.50 | 91.43 | 4→8 (↑) | observed_headroom | — |
| Support C5 | 1 | nominal | 8 | 92.00 | 107.44 | 8→— (abstain) | insufficient_consistent_observed_headroom | 88.50 / 110.21 |
| Support C5 | 2 | nominal | 8 | 88.50 | 110.21 | 8→12 (↑) | best_eligible_candidate | 47.50 / 326.30 |
| Support C5 | 3 | reduced | 12 | 47.50 | 326.30 | 12→8 (↓) | observed_constraint_violation | 49.50 / 215.20 |
| Support C5 | 4 | reduced | 8 | 49.50 | 215.20 | 8→4 (↓) | observed_constraint_violation | 51.00 / 94.15 |
| Support C5 | 5 | restored | 4 | 51.00 | 94.15 | 4→4 (hold) | cooldown | 51.50 / 88.55 |
| Support C5 | 6 | restored | 4 | 51.50 | 88.55 | 4→8 (↑) | best_eligible_candidate | — |

The last column is retrospective. Across a regime transition, the subsequent observation is in a different condition and does not contribute to the registered false-safe denominator.

## Interpretation

**Throughput and reliability.** B3 completed four more workflows than
C1 over 48 seconds of measurement exposure per policy. Its paired
throughput differences were +0.08 and −0.17 workflows/s on Engineering,
and +0.92 and −0.50 on Support. The signs varied across blocks. The two
fewer B3 violations came from avoiding one nominal Engineering violation
per block. C1 increased to N=12 after the initial nominal window,
then observed a P95 over 180 ms and decreased. B3 and B4 held N=8.
They had the same reduction-phase violation count as C1. No result
supports a general ranking beyond the tested scenarios.

Fixed C0 gave the strongest observed throughput at the same violation
count as B3/B4. C5 gave the fewest violations and used the least
configured exposure, with 22.3% lower throughput than C0. These are
different trade-offs. C0's advantage was concentrated in the restored
windows, where it remained at N=8 while adaptive policies were still
running lower populations.

**Resource efficiency.** Across both workflows, C3 used an average of
6.67 configured agents versus 7.00 for C1, a 4.8% reduction, with 0.16%
higher observed throughput. Its 7.68 successful workflows per configured
agent-second exceeded C1's 7.31. On Engineering, B3 averaged 5.33 versus
6.00 agents (11.1% fewer), with 37.67 versus 37.71 workflows/s and four
versus six violating windows. On Support, C5 averaged 6.67 versus
8.00 for C1 (16.7% fewer), with 63.21 versus 64.58 workflows/s and
three versus four violating windows. No equivalence margin or cost
model was registered. The comparisons describe similar measured work
rates and lower configured concurrency, without demonstrating dollar
savings or an occupancy change proportional to configured population.

**Response to reduced capacity.** All four adaptive policies decreased
concurrency on the first reduced-capacity decision in both workloads
and blocks, after observing the first two-second window's violating
P95. The decision was ready about 2.20–2.34 seconds after the start of
that window, including observation, drain and decision compute. The
policy could not observe the regime shift beforehand. The decreases
were applied in the second reduced window. All Engineering policies
still violated there. Support C5, block 2, entered the reduced regime
at N=8 after abstaining in the second nominal window, then decreased to
N=4. Its second reduced window passed. That gives C5 the best observed
reduced-capacity violation count on Support, while Engineering was tied.
The nominal C5 abstention carries no observed counterfactual at N=12.
Assessor-only resource data show bottleneck utilization near 98% in
most reduced windows. Support C5 averaged 95.3% across its reduced
windows. Lowering configured concurrency did not generally remove
bottleneck saturation within the measured reduction.

**Recovery after restoration.** Every restored window passed the
synthetic constraints. C0 recovered nearly its nominal throughput
(69.00 versus 69.88 on Engineering and 89.75 versus 91.25 on Support).
All adaptive policies collected both restored windows at N=2 on
Engineering and N=4 on Support. The first restored decision mostly
held under cooldown. C1, B3 and B4 advised increases at the last
decision in each trajectory, but the approved schedule ended before
those proposals could be applied. Support C5 passed one window before
restoration in block 2. None of the adaptive policies demonstrated a
return to nominal useful throughput during the restored phase. The
longer registered C1 Engineering recovery spans start with an earlier
nominal violation, so they do not imply a slower reaction to the
capacity change itself.

**B3 and B4.** All 24 paired proposals and actions matched, including
the unapplied final proposals. Forecast values differed. In Engineering
block 1 at the first nominal decision, B3 forecast 73.0 workflows/s
and 128.21 ms P95 at N=8 versus B4's 73.125 and 131.0 ms. Both excluded
N=12 on P95 and held N=8. In Support, B4's slower first forecast allowed
cooldown to expire before the second nominal decision in both blocks.
It queried three extra candidates per block and held at 12, the same
action B3 took during cooldown. B3 used **0.774 s** for 38 queries
and B4 **6.758 s** for 44. B4 took **8.74×** the total forecast
compute and about **7.55×** per query. Total decision compute was
0.791 versus 6.797 s. The study observed no more useful advice from the
additional stochastic computation. First-to-second decision intervals
on Support were 2.49 and 2.56 s for B3 and 3.10 and 3.28 s for B4, across
the 3 s cooldown threshold.

**Evidence-aware abstention.** C5 abstained nine times out of 24.
Four initial decisions lacked consecutive eligible observations. Five
had documented forecast-observation disagreement. For example, in
Support block 2, the second nominal P95 was 113.54 ms versus the
current forecast of 94.16 ms, a difference greater than the
configured 15 ms threshold. C5 had two proposal reversals versus six
for B3/B4 and eight for C1. Compared with B3, C5 traded 0.67 workflows/s
(1.30%) for one fewer violation and withheld advice in nine more
windows. The observed trade-off is measurable. The independent effect
of abstention on reliability remains unidentifiable because unchosen
actions have no measured outcomes. Its restrictions also withheld
three of four final restored-window increase recommendations.

**Forecast safety and scope.** There were zero registered false-safe
events among four eligible follow-ups for B3 and four for B4.
C0, C1 and C5 had zero evaluable forecast-pass follow-ups, so their
fractions are unavailable. The denominator excludes transitions into
another regime, where old nominal predictions cannot validate the
new condition. Eight clustered follow-ups cannot establish a reliable
false-safe rate. The earlier invoice study found false-safe calls and
retains its operational NO-GO. Neither controller experiment measures
production action safety, in-flight scaling, or the effects of unseen
SLOs or disturbances.

The saved decisions, regimes, outcomes, evidence reasons and scores are
ready for an experimental, read-only visualization. Production use
would require independently validated tail and failure estimates,
evaluated cooldown and restoration behavior under representative
transitions, and separate operational acceptance.

## Offline reproduction

```sh
uv run --offline python -m agentloadlab.controller_study inspect \
  --root runs/controller-v1-formal > runs/controller-v1-inspect.json
uv run --offline python examples/controller_summary.py \
  runs/controller-v1-formal runs/controller-v1-inspect.json \
  > runs/controller-v1-tables.json
cmp research/controller_evaluation_results.json runs/controller-v1-tables.json
```

Inspection replays decisions on saved observations and independently
verifies score reproducibility using the registered implementation.
The assessor export separately reconciles public workflow counts,
latencies, capacity schedules, configuration and source identities,
serial timing, forecast-pass follow-ups, and exposure arithmetic.
The original filesystem check also verified that each of 100 decisions
with a succeeding window had been saved before the next fixture slot
started. The minimum observed lead was 1.43 ms. Raw fixture artifacts
remain in the local run directory. The
[machine-readable results](controller_evaluation_results.json) include
window traces, policy aggregates, and breakdowns down to
topology/block/regime/policy.
