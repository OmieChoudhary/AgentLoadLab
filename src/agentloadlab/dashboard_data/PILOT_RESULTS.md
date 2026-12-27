# Formal localhost invoice pilot

**Controlled-declaration B4 passed the registered numerical utility gate.**
Across all 45 matched batch-point comparisons, equal-topology throughput
MAE fell from **31.63 to 13.96 workflows/s** versus B0, a **55.9% reduction**.
B4 beat B2 on the same 45 controlled cases. B3 had the lowest throughput
MAE of the three. Operational utility and overall pilot acceptance are
**INCONCLUSIVE**. The reference yielded 14 resolved passes, zero resolved
failures and one unresolved cell, leaving an untested violation contrast.

## Question and design

Can 5, 10 or 25 observed invoice workflows support useful predictions at
higher loads in the same infrastructure topology? Design A used three
N=1 calibration batches per topology, nested samples, and three reference
repetitions at N=2, 4, 6, 8 and 10. The formal run completed all nine
calibration collections, 45 scored references, and five audits. The 1,125
requests yielded 730 predictions or bounds and 395 structural abstentions.
All 270 B3 replays completed, and 145 supported B4 requests produced
1,450 realizations. There were no execution failures, guard terminations,
invalid slots or replacement runs. The 45 comparisons per method arm
and sample size reuse 15 reference cells.

The environment was an Apple M3 Pro, arm64, macOS 26.6.2, Python 3.12.13,
with independent localhost HTTP measurements and a separate virtual-time
prediction engine. Predictions were validated and sealed before B6 dispatch.
Black-box estimators used public records. The controlled arm used approved
worker counts, nominal holding demands, graph and retries. B0 used the
exhaustive public N=1 exposure. Fixture diagnostics were opened for
post-run interpretation only. The primary contrast jointly changes
estimator and information availability. See the [freeze record](PILOT_FREEZE.md)
and the [scoring and cohort definitions](PILOT_EXECUTION.md).

## Accuracy, coverage and calibration size

Throughput error is equal-topology macro MAE in workflows/s. Mean and P95
latency columns are MAE in ms. Size-25 rows use 45 eligible comparisons
where reported. B0 has one exhaustive prediction per batch and target.
The seconds column sums recorded prediction computation at the displayed size.

| Estimator / arm | Size | Throughput coverage | Throughput MAE | Median relative AE | Mean latency MAE | P95 MAE | Seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| B0 exhaustive | — | 45/45 | 31.63 | 21.35% | — | — | 0.00048 |
| B1 black | 25 | 0/45 bounds | — | — | — | — | 0.0137 |
| B1 controlled | 25 | 45/45 bounds | — | — | — | — | 0.0147 |
| B2 black | 25 | 0/45 | — | — | — | — | 0.0129 |
| B2 controlled | 25 | 45/45 | 28.72 | 47.52% | 38.31 | — | 0.0316 |
| B3 black | 25 | 45/45 | 31.72 | 23.22% | 30.72 | 64.79 | 0.88 |
| B3 controlled | 25 | 45/45 | **12.71** | 16.94% | **16.06** | **23.61** | 3.14 |
| B4 black | 25 | 0/45 | — | — | — | — | 0.061 |
| B4 controlled | 25 | 45/45 | 13.96 | 16.82% | 17.19 | 24.22 | 63.39 |

| Method / arm | Size 5 macro MAE | Size 10 | Size 25 | Supported requests by size |
|---|---:|---:|---:|---|
| B2 controlled | 46.99 | 39.42 | 28.72 | 45 / 45 / 45 |
| B3 black | 33.72 | 32.91 | 31.72 | 45 / 45 / 45 |
| B3 controlled | 15.82 | 13.80 | 12.71 | 45 / 45 / 45 |
| B4 controlled | 17.06 | 15.50 | 13.96 | 45 / 45 / 45 |
| B4 black | 58.93 | — | — | 10 / 0 / 0 |

Five workflows supplied useful conditional throughput estimates in this
experiment. Controlled B3 and B4 had lower descriptive MAE than B0 even at
five. Moving from five to 25 reduced controlled B4 MAE by 3.10 workflows/s
(18.2%) and controlled B3 MAE by 3.11 (19.7%). The samples are nested, and
the acceptance hypothesis was registered for 25. Black-box B4's five-size
MAE reflects only ten supported cases. Its coverage fell with larger
samples as graph and dependency inconsistencies became visible.

At size 25, controlled B4 reduced macro MAE by **51.4% versus B2** and had
**9.9% higher MAE than B3** across the same 45 pairs. B4 cost about 20 times
as much as B3 at this size, including the ten-realization design. At the
same size, controlled B3 lowered MAE **59.9%** relative to black B3,
with full paired coverage in both arms. B4 had no overlapping eligible
black/controlled cases at 25, so its information comparison concerns
coverage, with 45/45 controlled versus 0/45 black. Across all sizes,
B1 and B2 black abstained on 135/135 each, B4 black on 125/135 (92.6%),
and B3 black on 0/135. Overall black structural abstention was **395/585
(67.5%)**, counting B0's 45 exhaustive queries. The B4 reasons were 65
incomplete graph paths and 60 inconsistent dependency sets.

Controlled B1 produced 45/45 bounds at each size. Measured throughput
exceeded the response-proxy bound in **22/45**, **18/45** and **24/45**
cases at 5, 10 and 25. At 25, average positive-part excess across all
45 cases was **3.27 workflows/s** and median reference/bound tightness
was **1.0034**. These finite-window checks expose proxy and assumption
sensitivity. They provide a bound diagnostic under the registered
duration proxy, with realized throughput scored separately.

## Throughput across the registered grid

B6 is the median of three independent repetitions. Predictions are batch
means, using 25 samples for B2–B4. All rates are workflows/s. Within-cell
B6 repetition ranges were 0.2–4.6 workflows/s. The five audits differed
from their paired scored runs by −4.2 to +1.4 workflows/s and stayed
outside the scored reference summaries.

| Topology | N | B6 | B0 | B2 controlled | B3 controlled | B4 controlled |
|---|---:|---:|---:|---:|---:|---:|
| ERP | 2 | 28.4 | 31.33 | 9.64 | 38.60 | 39.80 |
| ERP | 4 | 54.2 | 62.67 | 18.81 | 76.93 | 79.40 |
| ERP | 6 | 85.0 | 94.00 | 27.37 | 99.40 | 99.20 |
| ERP | 8 | 86.2 | 125.33 | 35.15 | 99.40 | 99.20 |
| ERP | 10 | 86.4 | 156.67 | 42.03 | 99.40 | 99.20 |
| Inference | 2 | 28.2 | 30.13 | 17.60 | 36.53 | 39.80 |
| Inference | 4 | 54.6 | 60.27 | 33.36 | 73.13 | 79.40 |
| Inference | 6 | 85.4 | 90.40 | 46.26 | 97.27 | 99.20 |
| Inference | 8 | 86.2 | 120.53 | 55.63 | 98.93 | 99.20 |
| Inference | 10 | 86.2 | 150.67 | 61.84 | 99.00 | 99.20 |
| Shared API | 2 | 28.4 | 32.27 | 15.08 | 38.00 | 39.76 |
| Shared API | 4 | 53.4 | 64.53 | 26.24 | 63.40 | 65.15 |
| Shared API | 6 | 56.8 | 96.80 | 33.38 | 68.07 | 67.78 |
| Shared API | 8 | 57.8 | 129.07 | 38.04 | 66.87 | 68.19 |
| Shared API | 10 | 55.4 | 161.33 | 41.44 | 68.27 | 67.53 |

B4 MAE by N=2, 4, 6, 8 and 10 was **11.45, 20.58, 12.99, 12.13 and
12.64** workflows/s. B0 was closer at 2 and 4, then its error grew to
80.22 at N=10 as linear scaling missed saturation. For controlled B4
at 25, ERP was hardest by absolute throughput MAE (**15.32**), followed
closely by inference (**15.24**) and then shared (**11.32**). B0 MAE
was 25.96, 22.49 and 46.44 respectively. Shared API had the most
ambiguous SLO behavior.

## Largest discrepancies and likely mechanisms

Controlled B4 overpredicted throughput in all 45 size-25 cases. Its
largest error was ERP at N=4, with **79.4 versus 54.2 workflows/s**
(+25.2, +46.5%) and P95 of **50.0 versus 80.56 ms**. At this cell the
reference spread was 2.4 workflows/s, substantially smaller than model
error. The worst supported black B4 case overpredicted shared API N=10
by 145.18 workflows/s. Its model lacked the declaration of a competing API
resource. B2 at 25 underpredicted all 45 throughput cases. The queue
approximation and observed duration proxies warrant separate scrutiny
for this fork-join workload.

Post-run fixture diagnostics showed nontrivial differences from 10 ms
nominal holds. At N=10, mean in-window completed holds across repetitions
were **11.19–11.37 ms** for ERP's ERP service, **11.19–11.52 ms** for
inference's LLM and **11.50–11.76 ms** for shared API. The corresponding
mean utilizations were about **98.3%, 97.8% and 97.8%**. These observations
support longer effective service time and resource contention as plausible
contributors. HTTP setup, event-loop scheduling and model structure can
also contribute. No intervention isolated their effects or established a
causal bottleneck.

## Decisions and first tested violation

Decision counts below use unique topology/concurrency cells at size 25
where applicable. There were 14 resolved B6 passes and zero resolved
failures. Decision coverage is conditional on the 14 resolved cells.

| Estimator / arm | Predicted pass | Predicted fail | Predicted unknown | False-safe | Coverage |
|---|---:|---:|---:|---:|---:|
| B0, B1 and B2 (all applicable arms), plus B4 black | 0 | 0 | 15 | 0 | 0/14 |
| B3 black | 14 | 0 | 1 | 0 | 13/14 |
| B3 controlled | 15 | 0 | 0 | 0 | 14/14 |
| B4 controlled | 15 | 0 | 0 | 0 | 14/14 |

All 15 registered controlled-B4 decisions were passes. It had 14/14
evaluable predicted passes with zero observed false-safe decisions and
zero false alarms. The missed-violation fraction is undefined. ERP and
inference are right-censored at 10. Shared API passed through 8 and was
unresolved at 10. Its three P95s were **294.88, 234.61 and 251.43 ms**,
yielding failure/pass/failure at the 250 ms limit. Controlled B4 nevertheless
predicted a pass there, with batch mean P95s of **200, 200 and 190 ms** and
zero modeled joint or marginal exceedance. This is a material unresolved
decision discrepancy. The frozen unanimity rule keeps the cell unknown,
so it contributes no resolved false-safe case. No first violation was
identified by the registered grid. No deployment conclusion follows.

## Secondary sensitivity excluding development-exposed N=8

Development had already observed N=8 in **all three** topologies. Formal
N=8 measurements use fresh seeds and new observations. The registered
analysis retains those cells. Removing them gives 36/36 matched pairs
over 12 cells. B0 MAE becomes **27.48** and controlled B4 **14.42**
workflows/s, a **47.5% reduction**. Controlled B3 remains lower at
**12.97**. This is descriptive and leaves the primary gate unchanged.

## Runtime, artifact integrity and acceptance

Recorded monotonic fixture time was **314.39 s** and prediction took
**215.12 s**, including **203.49 s B4** and **11.46 s B3**. B0, B1 and B2
each took less than 0.12 s across their full inventories. Scoring took
**0.49 s**. These sum to about **530 s of instrumented phase time**.
All monotonic slots took 5.215–5.973 s under the 12 s guard. The fixture
calendar timestamps span about 12 h, with nine per-slot UTC spans exceeding
12 s despite normal monotonic cohort spans. The run cannot distinguish
clock discontinuity, suspension or other host effects from these records.
The instrumented budget calculation uses monotonic timing. This discrepancy
limits environmental and elapsed-time interpretation. The maximum registered
loop lag was **204.22 ms**, and eleven slots exceeded the 50 ms review
threshold. All were retained under the approved rule. Artifact volume
before final report metadata was **101.59 MB raw**, **11.61 MB compressed**.

| Gate | Registered threshold | Observed | Verdict |
|---|---|---|---|
| Engineering and integrity | Valid records, independent B6 after seal | 59 complete slots, prediction seal verified, no outcome-driven exclusions | Pass under the registered monotonic cohort and identity checks |
| Measurement adequacy | ≥4 eligible resolved points per topology | ERP 5, inference 5, shared 4 | Pass |
| Matched support | ≥80% overall and per topology, ≥4 loads each | 45/45, 100% per topology, 5 loads each | Pass |
| Numerical utility | ≥10% lower macro MAE and improvement in ≥2 topologies | 55.9% lower, improvement in 3 | **Pass** |
| Operational utility | ≥6 resolved pass and ≥6 resolved fail cells, ≥6 evaluable predicted passes, ≥80% coverage, zero false-safe | 14 pass, **0 fail**, 14 predicted-pass support, 100% coverage, zero false-safe | **Inconclusive** |
| Scientific feasibility | A complete, inspectable comparison and preserved limitations | Full requested inventory and honest unsupported outcomes | Demonstrated |
| Overall pilot | Numerical and operational evidence for GO | Numerical utility supported, operational contrast missing | **INCONCLUSIVE** |

The pilot demonstrates useful **conditional throughput prediction
relative to the registered B0 baseline**. The main limitations are
incomplete graph observability in black-box inputs, systematic nominal-model
overprediction, and missing resolved SLO failures. These are results for
one synthetic graph, three known topologies, one host, and N≤10.
The experiment provides no calibrated predictive coverage or unseen-workload
generalization. Milestone 7 remains gated. A separately approved follow-up
should preserve these outcomes, improve timing observability and register
conditions that can produce a resolved SLO contrast before collecting
new outcomes.

## Reproduction and compact outputs

Run from the repository root with the retained local artifact directory.
Inspection verifies identities and the seal and rescores offline.

```sh
uv run --offline python -m agentloadlab.pilot_run inspect \
  --root runs/pilot-formal > runs/pilot-formal-inspection.json
uv run --offline python examples/pilot_summary.py \
  runs/pilot-formal-inspection.json > runs/pilot-results-reproduced.json
cmp research/pilot_results.json runs/pilot-results-reproduced.json
```

The [compact result tables](pilot_results.json) retain the numerical,
latency, size, topology, information-arm, SLO and secondary summaries.
Raw observations and private diagnostics stay in the local run directory.
The formal run used the exact revision and receipt in the
[freeze record](PILOT_FREEZE.md). Re-execution requires that clean
revision and a fresh output directory. Fresh measurements can vary.
SHA-256 of the recorded primary findings file:
`a14d29587c2508d637880c0bfe45178cc17903870f36dfdc441f5703c87db175`.
