# Formal workflow generalization results

Controlled replay and stochastic simulation repeated the invoice throughput
finding on both additional synthetic workflow families. Across 24
topology/load cells, B3 cut throughput MAE by **92.80%** and B4 by **92.56%**
versus linear B0. B3 had slightly lower overall throughput and latency
MAE than B4 and used one twentieth the estimator computation. Both still
underpredicted P95 on most matched forecasts. These results support
conditional numerical forecasting on the tested local workloads. The
invoice operational verdict remains **NO-GO**.

The run completed all **12 calibration collections, 240 predictions,
72 scored reference slots and eight unscored audits**. The
[compact result tables](generalization_results.json) include each prediction
case with its status, each reference cell, and assessor-side hold summaries.

## Design and estimands

This study applied [the approved protocol](GENERALIZATION_PROTOCOL.md) and
[freeze receipt](GENERALIZATION_FREEZE.md). The Customer Support RAG workflow
has parallel retrieval, a context join and linked optional operations. The
Software Engineering workflow has a repository/context join and at most one
revision. Each family had two topologies. Serial loopback runs used a
five-second admission window, up to one second of drain and three independent
reference repetitions per operating point. Calibration used closed-loop N=1
with three independently seeded batches per topology. Eight audit slots
used distinct seeds and were excluded from scoring.

B0 extrapolates from exhaustive in-window public successes. Controlled B3
and B4 use the same 25 sampled workflows per batch and declared graph,
nominal holding demand, worker counts, and shared-pool capacities. Those
declarations are synthetic deployment specifications. The 24 black-box
B4 queries compare matched sampled workflows and seeds at N=8. The rich
arm contains all active observable predecessors and reached decisions. The
sparse arm projects one predecessor per attempt and omits decisions.
Neither black-box arm receives infrastructure declarations.

Each throughput error pairs a forecast with the median of the three
reference repetitions at that topology and load. The reference mean and
nearest-rank P95 also use medians of repetition-level statistics. They use
the terminal admitted cohort through the registered drain cutoff and require
complete support with at least 20 terminals per repetition. Errors are
forecast minus reference. MAE averages absolute errors across matched
topology/load/calibration-batch combinations. Table 3 averages the three
calibration forecasts at each cell. Tables 1, 2 and 4–6 calculate error
before aggregating. Three calibration forecasts share the same reference
cell. Counts describe coverage and matching on this grid.

The primary comparisons use common support for each controlled method and
B0. The secondary comparison uses common B3/B4 support. Underprediction
requires a strictly negative signed error. B4 tail forecasts average
realization-level P95s. The study treats the three historical and current
protocols separately and reports descriptive results without significance
tests or workflow SLO classification.

## Table 1. Overall accuracy and coverage

| Primary estimator | Forecasts | Matched throughput | Throughput MAE | Throughput bias | Mean latency MAE (ms) | P95 MAE (ms) |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 72/72 | 72 | 100.28 | +100.27 | — | — |
| B3 | 72/72 | 72 | 7.22 | +6.78 | 14.42 | 19.48 |
| B4 | 72/72 | 72 | 7.46 | +7.15 | 14.52 | 20.33 |

## Table 2. Throughput MAE by family and topology (workflows/s)

| Scope | B0 | B3 | B4 |
| --- | --- | --- | --- |
| Support RAG | 109.82 | 8.80 | 9.01 |
| Software Engineering | 90.74 | 5.64 | 5.90 |
| Support retrieval | 107.57 | 5.26 | 5.29 |
| Support API/account | 112.08 | 12.34 | 12.73 |
| Engineering inference | 101.00 | 5.13 | 5.23 |
| Engineering pooled tool | 80.49 | 6.14 | 6.58 |

## Table 3. Measured and forecast throughput by operating point (workflows/s)

| Topology | N | B6 median | B0 | B3 | B4 |
| --- | --- | --- | --- | --- | --- |
| Support retrieval | 2 | 26.2 | 26.3 | 31.3 | 32.1 |
| Support retrieval | 4 | 51.4 | 52.5 | 61.2 | 62.1 |
| Support retrieval | 8 | 95.8 | 105.1 | 101.8 | 102.5 |
| Support retrieval | 16 | 103.6 | 210.1 | 103.7 | 104.0 |
| Support retrieval | 24 | 102.6 | 315.2 | 104.4 | 103.8 |
| Support retrieval | 32 | 104.6 | 420.3 | 102.7 | 104.1 |
| Support API/account | 2 | 25.6 | 26.3 | 33.1 | 33.6 |
| Support API/account | 4 | 51.2 | 52.5 | 64.6 | 65.8 |
| Support API/account | 8 | 90.4 | 105.1 | 106.1 | 107.1 |
| Support API/account | 16 | 96.6 | 210.1 | 110.6 | 109.6 |
| Support API/account | 24 | 96.8 | 315.2 | 108.3 | 108.7 |
| Support API/account | 32 | 96.4 | 420.3 | 108.4 | 108.6 |
| Engineering inference | 2 | 21.2 | 22.0 | 26.2 | 26.4 |
| Engineering inference | 4 | 43.0 | 44.0 | 50.9 | 52.1 |
| Engineering inference | 8 | 69.2 | 88.0 | 74.0 | 74.0 |
| Engineering inference | 16 | 68.6 | 176.0 | 73.8 | 73.4 |
| Engineering inference | 24 | 69.6 | 264.0 | 72.8 | 73.1 |
| Engineering inference | 32 | 68.4 | 352.0 | 73.1 | 72.4 |
| Engineering pooled tool | 2 | 21.6 | 21.5 | 25.1 | 25.6 |
| Engineering pooled tool | 4 | 42.4 | 42.9 | 49.1 | 50.2 |
| Engineering pooled tool | 8 | 81.0 | 85.9 | 92.1 | 93.1 |
| Engineering pooled tool | 16 | 98.6 | 171.7 | 103.7 | 103.7 |
| Engineering pooled tool | 24 | 98.4 | 257.6 | 103.6 | 103.7 |
| Engineering pooled tool | 32 | 98.4 | 343.5 | 103.7 | 103.7 |

## Table 4. Mean and P95 latency MAE by scope (ms)

| Scope | B3 mean MAE | B4 mean MAE | B3 P95 MAE | B4 P95 MAE |
| --- | --- | --- | --- | --- |
| All | 14.42 | 14.52 | 19.48 | 20.33 |
| Support RAG | 14.89 | 14.86 | 18.15 | 18.43 |
| Software Engineering | 13.94 | 14.19 | 20.81 | 22.23 |
| Support retrieval | 8.85 | 8.43 | 12.35 | 12.34 |
| Support API/account | 20.94 | 21.28 | 23.95 | 24.51 |
| Engineering inference | 15.97 | 15.79 | 22.92 | 24.26 |
| Engineering pooled tool | 11.90 | 12.59 | 18.70 | 20.20 |

## Table 5. Signed latency bias and P95 underprediction

| Scope | Estimator | Mean bias (ms) | P95 bias (ms) | P95 below reference |
| --- | --- | --- | --- | --- |
| All | B3 | -13.30 | -18.87 | 71/72 |
| All | B4 | -13.77 | -20.05 | 69/72 |
| Support RAG | B3 | -12.66 | -16.92 | 35/36 |
| Support RAG | B4 | -13.35 | -17.86 | 33/36 |
| Software Engineering | B3 | -13.94 | -20.81 | 36/36 |
| Software Engineering | B4 | -14.19 | -22.23 | 36/36 |
| N=2 | B3 | -15.12 | -19.85 | 12/12 |
| N=2 | B4 | -16.16 | -23.40 | 12/12 |
| N=4 | B3 | -13.65 | -18.37 | 12/12 |
| N=4 | B4 | -15.06 | -20.05 | 12/12 |
| N=8 | B3 | -9.10 | -13.66 | 12/12 |
| N=8 | B4 | -9.58 | -14.59 | 12/12 |
| N=16 | B3 | -10.65 | -15.07 | 12/12 |
| N=16 | B4 | -10.33 | -16.41 | 12/12 |
| N=24 | B3 | -13.13 | -21.62 | 12/12 |
| N=24 | B4 | -13.19 | -20.19 | 11/12 |
| N=32 | B3 | -18.14 | -24.63 | 11/12 |
| N=32 | B4 | -18.31 | -25.64 | 10/12 |

## Table 6. Matched throughput comparisons and computation

| Comparison | Matched forecasts | Comparator MAE | Candidate MAE | Candidate MAE reduction | Candidate/comparator elapsed compute |
| --- | --- | --- | --- | --- | --- |
| B3 vs B0 | 72 | 100.28 | 7.22 | 92.80% | — |
| B4 vs B0 | 72 | 100.28 | 7.46 | 92.56% | — |
| B4 vs B3 | 72 | 7.22 | 7.46 | -3.31% | 20.14× |

Controlled B3 used 3.48 s and controlled B4 used 70.09 s of elapsed estimator computation. These are summed query times from serial execution.

## Table 7. Black-box B4 trace comparison at N=8

| Topology | Trace | Graph used in execution | Forecast available | Throughput MAE | Reasons |
| --- | --- | --- | --- | --- | --- |
| Support retrieval | rich | 0/3 | 0/3 | — | `declare_correlated_branch_graph` (3) |
| Support retrieval | sparse | 0/3 | 0/3 | — | `incomplete_path_requires_declared_graph` (3) |
| Support API/account | rich | 0/3 | 0/3 | — | `declare_correlated_branch_graph` (3) |
| Support API/account | sparse | 0/3 | 0/3 | — | `incomplete_path_requires_declared_graph` (3) |
| Engineering inference | rich | 3/3 | 3/3 | 20.23 | — |
| Engineering inference | sparse | 0/3 | 0/3 | — | `incomplete_path_requires_declared_graph` (3) |
| Engineering pooled tool | rich | 3/3 | 3/3 | 5.70 | — |
| Engineering pooled tool | sparse | 0/3 | 0/3 | — | `incomplete_path_requires_declared_graph` (3) |

## Table 8. Prediction statuses, abstentions and guards

| Estimator | Arm | Status | Count | Reason |
| --- | --- | --- | --- | --- |
| B0 | black | predicted | 72 | — |
| B3 | gray | predicted | 72 | — |
| B4 | gray | predicted | 72 | — |
| B4 | rich | non_identifiable | 6 | `declare_correlated_branch_graph` |
| B4 | rich | predicted | 6 | — |
| B4 | sparse | non_identifiable | 12 | `incomplete_path_requires_declared_graph` |

## Table 9. Measurement quality and resource accounting

| Phase | Complete | Terminals | Failures | Unresolved | Spill (workflows / attempts) | Max loop lag (ms) | Fixture seconds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| calibration | 12 | 732 | 0 | 0 | 0 / 0 | 5.07 | 63.55 |
| reference | 72 | 26867 | 0 | 0 | 0 / 0 | 34.75 | 392.66 |
| audit | 8 | 2975 | 0 | 0 | 0 / 0 | 22.05 | 43.85 |

## Table 10. Independent studies, descriptive comparison

| Study | Grid | B0 MAE | B3 MAE | B4 MAE | B3/B4 P95 signed bias (ms) | Operational assessment |
| --- | --- | --- | --- | --- | --- | --- |
| Invoice pilot | 2, 4, 6, 8, 10 | 31.63 | 12.71 | 13.96 | −18.19 / −24.22 | Inconclusive |
| Invoice operational follow-up | 2, 4, 8, 12, 16, 20, 24, 32 | 164.23 | 7.42 | 7.88 | −21.98 / −22.77 | NO-GO |
| Workflow generalization | 2, 4, 8, 16, 24, 32 | 100.28 | 7.22 | 7.46 | -18.87 / -20.05 | No SLO registered |

## Throughput by workflow and load

Both controlled methods improved on B0 in aggregate for every topology.
On Support RAG, B3 and B4 reduced MAE by 91.99% and 91.79%. On Software
Engineering, the reductions were 93.79% and 93.49%. At N=2 and N=4 the
linear baseline had lower aggregate MAE than either resource-aware method
(0.45 and 1.00 workflows/s). At N=32 its MAE rose to 292.05 as the
fixture throughput flattened. B3 and B4 had MAEs of 6.55 and 6.05 at
that load. Controlled throughput error did not grow monotonically with
concurrency. It was highest around N=4 and N=8 on the aggregate grid.

The hardest family for controlled throughput was Support RAG. Its pooled
API/account topology drove the difference, with throughput MAE of
12.34 for B3 and 12.73 for B4. The largest controlled discrepancies were
at that topology's N=8, batch 3. The reference was 90.4 workflows/s,
versus 110.6 for B3 and 112.94 for B4. At N=32, B0 overpredicted the
same topology by 332.4 workflows/s in batch 1 (428.8 versus 96.4).
The data do not isolate workflow complexity from resource topology.
Software Engineering had lower family-level throughput MAE but higher
family-level P95 MAE.

B4 beat B3 on throughput MAE in 7 of 24 cells and on P95 MAE in 5.
For example, at Support retrieval N=32, B4 reduced P95 MAE by
5.25 ms compared with B3. Across both families B4 cost 20.14× as much
and increased aggregate throughput MAE by 0.24 workflows/s and P95
MAE by 0.85 ms. The observed cell-level gains support localized benefits
from stochastic simulation. They did not establish an overall benefit
on the more branched workflow or on either family in aggregate.

## Latency bias and measured resource holds

Across both families B3 underestimated P95 in 71 of 72 matched
forecasts (98.6%) and B4 in 69 of 72 (95.8%). For both, the negative
bias was larger for P95 than for mean latency. Tail underprediction was
more pronounced at N=24 and N=32 than at N=8 or N=16, while N=2 also
showed bias. In Support API/account N=32, batch 3, the P95 was 435.75 ms
measured, 393.97 ms forecast by B3 and 391.80 ms by B4. The shortfalls
of 41.78 and 43.95 ms were each estimator's largest absolute P95 error.

Private fixture visits let the assessor compare actual time holding a
worker with its declared nominal demand. The table pools completed visits
whose hold endpoints fell inside the reference observation windows at
N=32. Pool utilization sums member-route utilization over the same
shared capacity. These diagnostics were opened after the formal run
and remained outside predictor features.

| Topology and service at N=32 | Nominal hold (ms) | Observed mean / P95 hold (ms) | Service or pool utilization |
| --- | ---: | ---: | ---: |
| Support retrieval, retrieval | 12.00 | 12.39 / 12.80 | 98.70% |
| Support API/account, API | 6.00 | 6.41 / 6.95 | 98.18% combined pool |
| Support API/account, account | 8.00 | 8.37 / 8.87 | Same pool |
| Engineering inference, inference | 16.00 | 16.70 / 17.66 | 98.41% |
| Engineering pooled tool, metadata | 8.00 | 8.38 / 8.72 | 98.71% combined pool |
| Engineering pooled tool, context | 11.00 | 11.36 / 11.69 | Same pool |

Mean effective holds exceeded nominal declarations in all 144
topology/load/service summaries, by 0.28–0.89 ms. This repeats a measured discrepancy from the invoice
follow-up. It plausibly contributes to tail error alongside client and
transport overhead, queueing, route mixing and scheduling on a shared
event loop. These observations do not estimate the separate causal
contribution of any mechanism. No timing correction was fitted.

## Trace identifiability and safeguards

Rich traces let black-box B4 reconstruct and execute both Engineering
graphs in all six attempts. All six produced eligible forecasts at N=8.
Sparse traces left path structure incomplete in both families. Rich
Support paths exposed correlated decisions, but black-box B4 still
required a declaration of the joint graph to model them. It withheld
all six Support forecasts. The rich arm improved observable graph
reconstruction and forecast availability on Engineering. It provided
no matched accuracy comparison against sparse traces because the
sparse arm had no numerical output.

Among the six eligible Engineering rich cases, throughput MAE was
12.97 workflows/s and P95 MAE was 30.48 ms. On those same cases
controlled B4 had MAE of 8.47 workflows/s and 16.23 ms, respectively.
The information sets differ. The black-box model's client delays leave
resource capacities, queues and intrinsic demand unidentified.

No formal query exhausted the event or offer budget. There were 72
replay windows and 780 stochastic realizations, all ending at the
horizon. They used 6,346,615 events and 350,492 offers within the
approved aggregate safeguards. The offer-capped N=32 rich forecasts
belong to the separate development rehearsal. The registered formal
trace comparison uses N=8.

## Measurement integrity and limitations

All slots passed the dual-clock guard. The largest clock difference was
0.688 ms and the longest slot was 5.657 s. The 72 scored runs included
26,867 terminal workflows across 201,672 attempts, with at least 107
terminals in each run. No workflow failed, no attempt timed out, no
admission was rejected, and no unresolved workflows or cutoff spill were
recorded. Maximum loop lag was 34.75 ms, below the 50 ms review flag.
The largest within-cell spreads were 7.0 workflows/s for throughput and
13.46 ms for P95. Across eight paired audit comparisons, the largest
absolute differences were 3.0 workflows/s and 6.20 ms P95.

The run used **500.05 s** of fixture time, **84.17 s** of prediction
computation and **3.24 s** of scoring. The first fixture start to the
last fixture end spanned **586.80 s**. The runner measured **258.34 MB
raw** and **25.81 MB gzip-equivalent** before writing report metadata.
The host was an Apple M3 Pro on macOS 26.6.2 arm64 with Python 3.12.13.

The strongest common finding across Invoice, Support RAG, and Software
Engineering is that observed workflows combined with controlled graph and
resource declarations forecast throughput better than linear extrapolation
across loads that include saturation. This is a conditional comparison
that changes both the estimator and its information. B3 consistently
offers a lower-cost starting point. Tail errors, loopback timer workloads,
shared-host scheduling, limited families, and the fixed operating grid
constrain external validity. This study included no fault contrast or
workflow SLO. The previous invoice operational gate failed, with three
observed violations missed by each predictor.

These results support further research on offline or shadow-mode
experimental advisory scaling using independently evaluated decisions
and explicit abstention. Reliable autonomous action and safe concurrency
recommendations remain unsupported. The roadmap's full-protocol and
independent policy evaluation requirements still apply.

## Offline reproduction

From the repository root with the retained local files:

```sh
uv run --offline python -m agentloadlab.pilot_run inspect \
  --protocol research/generalization_protocol.json \
  --root runs/generalization-v1-formal > runs/generalization-v1-formal-inspect.json
uv run --offline python examples/generalization_summary.py \
  runs/generalization-v1-formal runs/generalization-v1-formal-inspect.json \
  > runs/generalization-v1-formal-tables.json
cmp research/generalization_results.json runs/generalization-v1-formal-tables.json
```

Inspection validates the typed approval, configuration identities, sealed
records, source hashes and normalized slots. The independent export
recomputes exposure counts, nearest-rank P95s, reference medians and
matched forecast errors. It also validates simulation budgets and the
paired trace addresses. Retained raw artifacts and diagnostics stay in
the local run directory. Both earlier invoice studies reproduce using
their original inspection commands.
