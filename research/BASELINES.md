# Baseline Definitions

All baselines receive the same calibration traces, query, SLOs and known-limit
setting. B6 is a measured reference, not a predictor. Agar-style bounds are an
additional comparator, not silently folded into B2 or B4.

| ID | Method | Inputs | Output | Main limitation |
|---|---|---|---|---|
| B0 | Static capacity calculation | Documented service capacities, workflow graph and fixed branch probabilities | Bottleneck-law capacity | Assumes demand/branches and capacities are correct; weak tail model |
| B1 | Mean service-demand estimator | Calibration traces and optional known limits | (\hat\lambda^* = \min_s C_s/\hat D_s) | Means hide variance, correlation, queueing and conditional feedback |
| B2 | Queueing prediction | Demand moments, worker counts, arrival model, topology | Latency/capacity curve and bottleneck | M/G/c/network approximations can fail for batching, priorities and loops |
| B3 | Empirical trace replay | Complete within-workflow traces and scaling rule | Counterfactual curves | Cannot reveal unobserved branches, hidden limits or new behavior |
| B4 | Trace-driven Monte Carlo | Trace distributions, correlations, topology and seeded sampler | Distribution of capacity, latency and bottleneck | Model misspecification; must not reuse test outcomes |
| B5 | Learned predictor | Grouped calibration configurations and features | Point/interval predictions | Requires enough diverse data; leakage and shift risks |
| B6 | Independent measured reference | Bounded localhost runs at test settings | Measured sustainable envelope and first SLO crossing | Expensive reference; local, not production truth |
| Agar comparator | Compositional bounded what-if analysis | Component observations/configuration and learned bounds | SLO feasibility and resource allocation | Not inherently agent-aware; implement only from published method details |

Required comparisons: B0–B4 for every pilot, B5 only when training data meets a
pre-registered minimum, B6 for all primary held-out configurations, and Agar
when a faithful implementation or compatible public artifact is available.


## 5B operational definitions

B0 uses approved observed successful throughput and an explicit reference
logical concurrency. For closed-loop queries it linearly scales by the ratio of
query to reference concurrency. It cannot use calibration sample size as
concurrency. Open-loop B0 returns target offered rate as a naive no-loss
heuristic. B1 calculates demand bounds from observed visits, declared capacity
and duration proxies, preserving proxy labels. B2 uses stationary independent
M/M/c service approximations. Its closed-loop fixed point applies the
interactive response-time law to an open-network response function, so it is
approximate for finite populations and unsupported for fork-join tail claims.
See docs/ANALYTICAL_ESTIMATORS.md for formulas and hand checks.

## 5C.1 operational definition

B3 samples whole observed workflows uniformly with replacement at admission.
Repeated queries at predeclared populations or arrival rates form the replay
curve. Each draw preserves the observed path, dependencies, failures, backoff
and retry family. The default holds client timing fixed. Explicit declared
timing substitutes constant resource holds and virtual queues under documented
assumptions. Report the timing choice with every curve. A service threshold
crossing supplies conditional candidate evidence. Quality, unobserved
constraints and violation probabilities remain unresolved. See
[B3 replay](../docs/TRACE_REPLAY.md) for details.

## 5C.2 operational definition

B4 generates new workflow executions from one fitted graph, a binary route
model, conditional client timing or declared service draws, and explicit
resource and retry assumptions. Report per-point means, repetition variation,
MCSE and supported violation frequencies. Candidate services reflect
response-limit exceedances. Leave sustainable capacity unidentified while
full constraint support is missing. See [B4](../docs/STOCHASTIC_PREDICTION.md).
