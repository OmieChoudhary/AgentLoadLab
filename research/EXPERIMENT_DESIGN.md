# Initial Reproducible Experiment

## Aim

Test H1–H3 first: whether agent-aware traces predict a multi-service capacity
envelope and first SLO bottleneck better than simple baselines. Run entirely on
macOS Apple Silicon or Linux with Python and localhost services; no GPU, cloud
infrastructure or paid model API.

## Synthetic enterprise environment

Build a small independent localhost harness representing an invoice-exception
workflow: orchestrator, model endpoint stub, document store, policy lookup,
MCP-like tool gateway, audit/log sink and rate-limited external-provider stub.
Each service has configurable capacity, queue discipline, latency distribution,
failure probability and retry policy. The harness emits timestamped spans with
logical-agent ID, task ID, parent/child relationship, tool, request/response
size, queue delay, service time, retry number and outcome. The model stub uses
seeded fixtures, never a real API.

“Independent” means the validator is a separate asyncio/HTTP implementation
with its own event loop and metrics collector, not the same simulator classes
used by the predictor. It must validate service time and queue behavior against
known deterministic cases before any prediction test.

## Workload families

1. Sequential retrieval: fixed tool chain and no branching.
2. Conditional exception handling: branch probabilities depend on seeded task
   classes and returned tool state.
3. Parallel decomposition: independent document/policy subtasks with a join.
4. Retry-amplified workflow: transient failures, exponential backoff and a
   bounded retry budget.
5. Correlated burst: shared arrival shocks and common slow-tool periods.
6. Mixed population: weighted combination with heavy-tailed workflow lengths.

Logical agent population is kept separate from in-flight HTTP requests and
from model-server concurrency. This distinction is a primary measurement.

## Controls and calibration

- Fixed Python version, OS metadata, configuration hash and random seeds.
- Warm-up discarded; fixed run duration and repeated independent replicates.
- Calibration traces: 5, 10 and 25 traces per family at low concurrency.
- Held-out tests: unseen seeds, branch probabilities, retry rates, service
  capacities, correlation strengths and population multipliers.
- No calibration trace may contain events from a held-out configuration.
- Save raw event summaries and compact aggregate CSV/JSON files to disk; report
  medians and confidence intervals rather than large logs.

## Estimators and strong baselines

- Token/request-only linear regression.
- Per-agent empirical scaling with bootstrap intervals.
- Little’s-law utilization estimate using measured service demand.
- M/G/1 and M/G/c approximations for each service, with network-of-queues
  composition where assumptions permit.
- Trace replay with resampling and population scaling.
- Discrete-event Monte-Carlo simulation calibrated only on the calibration set.
- Oracle exhaustive search on small populations, used only to measure regret.

The proposed model may use workflow graph features, conditional probabilities,
retry distributions, correlation descriptors and service observations. Any
learned model must be trained only on calibration data and report uncertainty.

## Statistical analysis

For each held-out configuration, report absolute/relative error for utilization,
p95/p99 latency, service demand and maximum sustainable logical concurrency;
top-1 and top-2 bottleneck accuracy; 90% interval coverage and interval width;
and paired bootstrap confidence intervals across seeds. Use paired tests because
all estimators see the same configurations. Pre-register a primary metric:
absolute error in maximum sustainable concurrency subject to all SLOs. Include
effect sizes, not only p-values.

## Sensitivity and negative controls

Vary one factor at a time and then use a fractional factorial design for
interactions: branch entropy, retry probability, correlation, service-time
variance, trace count and extrapolation factor. Negative controls include:

- fixed sequential workloads where token-only/queueing baselines should be
  competitive;
- shuffled timestamps to remove temporal correlation;
- a topology with no shared bottleneck;
- a no-retry workload where retry features must not help;
- a predictor given future service capacity, which must be rejected as leakage.

## Avoiding circular validation

The simulator generates training/calibration data, but the primary test is the
independent localhost harness. Parameters are fitted from low-load calibration
runs and validated on separate live runs with changed capacities and seeded
service-time distributions. A second validation layer uses hand-derived queue
cases with known results. Cross-check event counts and queueing identities
between the harness and predictor without using predictor outputs as labels.

## Limitations

The no-GPU, no-paid-API design cannot reproduce model inference kernels,
provider throttling, network geography or true model-dependent tool choices.
Synthetic enterprise tasks may be less diverse than production. This is a
feasibility experiment, not evidence of production capacity or commercial ROI.
