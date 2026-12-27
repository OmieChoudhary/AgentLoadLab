# Experimental Protocol

The [6D draft registration](PILOT_PREREGISTRATION.md) proposes the concrete
fixture-compatible pilot subset and [approval gates](PILOT_ACCEPTANCE_CRITERIA.md).
The broader objectives and factor inventory below continue to guide follow-up.

## Objective and claims

Primary outcome: prediction of maximum sustainable logical concurrency and first
infrastructure SLO bottleneck from small execution-trace sets. Secondary outcome:
whether those predictions enable safe improvement in verified throughput. The
pilot tests H1–H3 only; it does not claim production capacity, model quality or
general autoscaling superiority.

## Benchmark factors

Each workload is crossed with selected factors:

- low/high parallelism and sequential dependency;
- smooth, bursty and correlated arrivals;
- light and heavy-tailed service times;
- background traffic at 0%, 25% and 50% of service capacity;
- retry rates 0%, 10% and 30%, with fixed backoff policy;
- expected and unexpected branches;
- changed tool mix and distribution shift;
- backend settings with different worker counts, queue limits and rate limits.

The initial full candidate trace counts are 5, 10, 25, 50, 100 and 250 per
workload family. If 250 is computationally excessive, retain it for the most
important family and pre-register the reduction; never choose counts after
seeing test results.

## Splits and leakage prevention

Use grouped splits: calibration groups contain only low-load traces; validation
groups tune estimator hyperparameters and interval methods; test groups hold out
entire workload configurations, branch distributions and backend settings.
Never split individual spans from one workflow across groups. No feature may
use future events, final workflow length, test capacity or post-run retries at a
decision cutoff. Independent reference runs use new seeds and are not used to
fit predictions.

## Pilot

Use invoice exception investigation only, five workload factors, three backend
topologies, trace counts 5/10/25, three calibration seeds, three test seeds and
five population queries. Run B0–B4 and B6; include the identifiability pair and
negative controls. That is approximately (5\times3\times3\times5=225)
prediction cases per estimator, plus 45–90 short measured reference runs,
depending on whether each topology shares a load sweep. The pilot is a
feasibility estimate, not a statistical guarantee.

## Larger experiment

Use five workloads, six trace counts, four factor bundles, four backend settings,
five calibration seeds, five test seeds and five population queries. A fully
crossed design would be too large; use a pre-registered fractional factorial
design with about 48 held-out configurations per workload and count. This yields
about (5\times6\times48\times5=7,200) estimator cases before repeated
bootstrap draws, with B6 measured at a stratified subset and all primary cases.

## Runtime and storage assumptions

Pilot assumptions: 30-second simulated runs, 0.5 seconds per local measured
run including startup, 45 measured runs per topology, 12 topology/configuration
sets, and 100 KB compressed summary per run. Simulation is expected to finish
in minutes on an ordinary laptop; measured runs plus startup are under 15
minutes in this conservative plan; summary storage is under 1 GB including
raw event samples and reports. These are planning estimates, not measurements.

Larger experiment assumptions: 1–5 minutes per local run, 1,000–5,000 runs,
and 0.5–2 MB compressed artifacts per run, implying roughly 1–10 GB. Use pilot
timing to revise transparently before execution.

## Execution controls

Record Python version, OS/architecture, git revision, configuration hash, seed,
CPU/memory limits, warm-up, run duration, timeout, dropped events and fixture
version. Run simulation and validator separately. Re-run a 10% audit sample
from manifests and compare summary hashes.

## Censoring and failures

Classify each run as complete, timeout, resource-censored, invalid-config or
workflow-unsuccessful. Preserve raw evidence and reason codes. Do not treat a
timeout as zero latency or a failed quality check as missing-at-random. For
capacity curves, use the last known safe point and first observed violation as
an interval-censored crossing; report conservative and interval-censored
metrics separately. Exclude invalid-config runs from performance metrics but
report their count.

## Sensitivity and ablation

Ablate branch state, retry features, correlation features, queue moments,
known limits, background traffic and uncertainty calibration. Compare trace-only,
trace-plus-limits and trace-plus-multilevel-calibration arms. Shuffle timestamps,
remove retries and remove shared-resource edges as negative controls.

## Independent controller phase

After primary prediction analysis is frozen, evaluate fixed, queue, utilization,
dependency-aware and uncertainty-aware controllers using identical task seeds.
The estimator is frozen before controller evaluation. A controller may use B6
only in the measured-reference arm for policy evaluation, never as an online
oracle in the predictive arm.


## 5A pre-registration additions

The 5A diagnostics are simulator-only audits and are excluded from calibration,
held-out reference outcomes and pilot acceptance claims. The simulator scenario
uses five virtual measurement seconds, cold start, the configured workflow and
service demands, and the documented one-second drain. Report measurement-window
throughput separately from drain completions. Three seeds are descriptive only.
One-factor counterfactuals diagnose modeled resource sensitivity and do not
change pilot parameters or establish empirical bottlenecks.

Before B6, each target query must register latency and error/quality criteria,
violation probability epsilon, timeout and rejection limits, minimum duration,
minimum completion count, repetitions and backlog-growth policy. Existing JSON
SLO fields do not provide all these choices. Do not infer the missing values
from diagnostic results. Group low-load support and reference runs by run,
scenario, branch family, infrastructure family, seed family and correlated
batch. Keep reference seeds and batches outside calibration. Preserve all
failures, timeouts and right-censored runs. Non-monotone crossings are
indeterminate under 5A and require a predeclared noisy-repetition rule before
use as point capacity.
