# Retrospective invoice latency error analysis

The formal invoice pilot and operational follow-up retain their original
protocols and verdicts. This analysis reads their saved scores, sealed
predictions and assessor-only fixture diagnostics. It changes no estimator
inputs and uses no fresh invoice measurements. Signed errors are prediction
minus measurement. Each size-25 calibration batch is paired with its
cell's median reference. Repetition comparisons reuse predictions and
are descriptive.

## Magnitude and consistency

Values below are signed means and MAE. The relative column is the mean
signed percentage of the measured P95.

| Study | Method | Pairs | Throughput bias / MAE (workflows/s) | Mean latency bias / MAE (ms) | P95 bias / MAE (ms) | Relative P95 bias |
|---|---|---:|---:|---:|---:|---:|
| Pilot | B0 | 45 | +31.56 / 31.63 | — | — | — |
| Pilot | B3 controlled | 45 | +12.71 / 12.71 | −16.06 / 16.06 | −18.19 / 23.61 | −15.8% |
| Pilot | B4 controlled | 45 | +13.96 / 13.96 | −17.19 / 17.19 | −24.22 / 24.22 | −23.8% |
| Follow-up | B0 | 72 | +164.23 / 164.23 | — | — | — |
| Follow-up | B3 controlled | 72 | +7.13 / 7.42 | −12.84 / 13.93 | −21.98 / 21.98 | −12.7% |
| Follow-up | B4 controlled | 72 | +7.68 / 7.88 | −13.20 / 14.22 | −22.77 / 22.77 | −13.8% |

In the original pilot B3 was below 129 of 135 individual reference P95s
and B4 below all 135. In the follow-up every one of 216 batch × reference
repetition comparisons per estimator was negative. B3 batch biases were
−22.19, −21.85 and −21.91 ms. B4 biases were −22.80, −22.76 and
−22.76 ms. B3/B4 P95 bias was −23.45/−24.55 ms for ERP,
−19.52/−20.61 ms for inference and −22.98/−23.15 ms for shared API.
P95 bias was 9.14/9.57 ms more negative than mean-latency bias in the
follow-up. P95 bias within 25 ms of the registered threshold was
−25.07/−25.15 ms across 12 batch-cell pairs. This threshold band is retrospective.

| Follow-up N | B3 P95 bias (ms) | B4 P95 bias (ms) |
|---:|---:|---:|
| 2 | −16.89 | −20.98 |
| 4 | −16.37 | −19.08 |
| 8 | −11.44 | −10.45 |
| 12 | −15.64 | −15.69 |
| 16 | −19.75 | −19.85 |
| 20 | −26.63 | −26.71 |
| 24 | −29.84 | −29.91 |
| 32 | −39.30 | −39.49 |

## Why the first-failure forecasts clustered at 240 ms

| Topology | First observed failure N | B6 P95 (ms) | B3 P95 (ms) | B4 P95 (ms) | B3 / B4 mean error (ms) |
|---|---:|---:|---:|---:|---:|
| ERP | 24 | 271.9 | 240.2 | 240.0 | −22.73 / −21.88 |
| Inference | 24 | 264.2 | 240.1 | 240.0 | −19.13 / −19.16 |
| Shared API | 12 | 256.4 | 239.9 | 240.0 | −2.01 / −2.28 |

Every saved B4 realization at these first-failure cells had P95 exactly
240 ms. The registered model uses 10 ms constant holds with a saturated,
single-worker queue. ERP and inference serialize one primary bottleneck
visit per workflow. One turnover of 24 continuously circulating agents at
the nominal service rate takes about 240 ms. ERP also has a single-worker
DB in tandem, paced by the upstream ERP service. Shared API serializes a
mandatory API call and an optional receipt call on the same worker. For
12 agents a two-visit turnover scale is 24 service quanta. This describes
the upper route scale. The modeled mean is about 177–178 ms at that cell,
which is consistent with route mixing. A turnover scale is an explanation
of the model output, not a general P95 formula for closed-loop networks.
B3 also uses nominal holding time but retains sampled client gaps and
workflow tails, giving small deviations around 240 ms. No 240 ms clamp or
threshold calculation produces these P95s.

## Measured timing discrepancy near saturation

The table joins public attempt times to private visit records for
completed bottleneck visits with both hold endpoints inside the
measurement window. Tail workflow membership uses each repetition's
nearest-rank P95 of successful admitted workflows through cutoff.
Means are pooled across the three runs. API figures include both API
call types. The component delays are visit-level and cannot be added
across a parallel workflow as a causal attribution of P95.

| Resource | Mean utilization | Hold mean / P95 (ms) | Queue mean / tail-cohort mean (ms) | Send→server arrival (ms) | Backend end→client terminal (ms) |
|---|---:|---:|---:|---:|---:|
| ERP N=24, ERP | 98.76% | 10.77 / 10.97 | 184.44 / 199.29 | 0.95 | 0.48 |
| ERP N=24, DB | 97.59% | 10.70 / 10.91 | 13.47 / 10.04 | 0.75 | 0.44 |
| Inference N=24, LLM | 98.13% | 10.70 / 10.90 | 195.00 / 198.11 | 0.53 | 0.42 |
| Shared N=12, API | 98.26% | 10.63 / 11.02 | 88.37 / 100.14 | 0.76 | 0.42 |

The same discrepancy was visible in the original pilot. At N=10 the
reported mean saturated-service holds were 11.19–11.76 ms across the
topologies and repetitions. Near the follow-up failures the means still
exceeded 10 ms by 6–8%. Client semaphore waits averaged less than 0.01 ms
on the four routes above. The observed send and return intervals cover
loopback connection setup/teardown, simple HTTP encoding and decoding,
and scheduling. The fixture opens a new TCP connection per attempt.
No finer observation isolates serialization, connection management,
timer granularity, queue dispatch or either side's event-loop delay.
Maximum loop lag in the nine runs ranged up to 12.45 ms. A maximum does
not quantify the accumulated scheduling cost of individual requests.

**Model simplifications.** B4 generates branch paths but uses controlled
nominal holds and omits local coordination delay. B3 keeps sampled
within-workflow timing dependencies and local gaps. The historical
one-predecessor traces do not identify every fork-join edge, and an
observed low-load gap cannot reproduce a newly slow parent at high
load. B4 controlled uses the declared DAG to resolve that ambiguity.
Both predictors still miss the tail in the follow-up. Neither controlled
resource model estimates the measured hold distribution or cross-service
dependence from privileged observations.

**Unresolved.** The stored evidence distinguishes a longer effective
hold and separate communication/dispatch intervals. It does not identify
how much of the tail gap each mechanism causes, how much comes from
scheduling-induced correlation, or how a reused connection would behave.
Nominal versus realized holding times are a measurement/model discrepancy.
Retries, conditional routing, join behavior and outcome/censoring boundaries
were considered. The first-failure cells had resolved cohorts with no
workflow failures or client attempt timeouts. Shared API route mixing and
queueing differentiate its tail from its mean. The records do not establish
a retry or cohort-definition defect as the cause. The historical sparse
trace deficiency is demonstrated. No implementation defect explaining
the shared P95 bias was established.

## Reproduction

```sh
uv run --offline python examples/latency_error_analysis.py runs/pilot-formal > runs/m7-pilot-latency.json
uv run --offline python examples/latency_error_analysis.py runs/operational-followup-formal > runs/m7-followup-latency.json
```

The JSON contains estimator, topology, load, batch and near-threshold
strata. The analyses use the saved reference cohorts and diagnostics.
Use the historical reports' existing `pilot_run inspect` commands to
verify the sources and regenerate their scores before comparing tables.
