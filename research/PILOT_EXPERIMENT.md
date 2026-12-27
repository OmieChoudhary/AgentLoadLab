# Pilot Experiment

## Minimum viable study

Use only the invoice-exception workload and a fictional enterprise topology
with CRM-like policy lookup, ERP, database, document storage, internal API,
authentication and seeded LLM inference. Run three topology settings:

1. inference-limited, 2. ERP/database-limited, 3. shared internal-API-limited.

Generate sequential, parallel, retry-amplified, correlated-burst and mixed
workload variants. Use calibration counts 5, 10 and 25, three calibration
seeds and three held-out seeds. Query five population levels around the expected
safe point. Use B0–B4 predictors and B6 independent localhost measurements;
record Agar-style bounds as an optional comparator if a faithful implementation
is available.

## Acceptance gates

- Canonical traces pass schema, DAG-order and conservation checks.
- Independent validator reproduces hand-derived single-service queue cases.
- No test configuration, final length, future retry or B6 measurement enters
  calibration features.
- Every prediction has assumptions, observed range, interval and abstention
  status.
- B6 identifies a measured first SLO crossing or explicitly reports censored.
- Results include negative controls and at least one case where trace-only
  prediction abstains or widens its interval.

## Expected output

Produce one manifest, compact per-run summaries, prediction tables, interval
calibration table, bottleneck confusion matrix, capacity curves, sensitivity
plots, censored-run ledger and a short report. The pilot is successful if it
establishes a reproducible measurement path and clarifies whether the proposed
prediction gap survives strong baselines; numerical performance thresholds are
pre-registered before execution rather than invented here.

## Planning budget

Approximately 225 prediction cases per estimator and 45–90 short measured
reference runs are expected. A normal laptop should handle simulation in
minutes and local validation in under 15 minutes under the assumptions in
`research/EXPERIMENT_PROTOCOL.md`; actual timing must be measured and recorded.
Plan under 1 GB for compressed summaries and reports, with raw event retention
configurable and bounded.

## Stop/pivot criteria

Stop the pilot and repair the harness if deterministic cases fail, trace hashes
are not reproducible or independent validation disagrees with known queue
behavior. Pivot toward a schema/benchmark contribution if B4 replay is as good
as the proposed method on all held-out cases, intervals are not calibrated, or
the gain disappears when future information is removed. Continue to controller
work only after the estimator analysis is frozen.
