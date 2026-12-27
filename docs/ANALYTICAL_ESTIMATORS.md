# Analytical baselines B0, B1 and B2

All functions accept `EstimatorInput` and return the versioned `Prediction` contract. They use only its `Features`, query and criteria. `run("B0"|"B1"|"B2", request)` is the programmatic entry point. No estimator reads an artifact, configuration file, run path, empirical reference or simulator. Numerical outputs are model calculations, not validated prediction accuracy.

| Baseline | Formulation | Information | Main limits |
|---|---|---|---|
| B0 | Observed completed workflows / approved exposure, scaled by target/reference logical concurrency | Observable throughput and explicit reference concurrency | Linear heuristic ignores queues, resource limits, retries and SLO crossings |
| B1 | min over service, rate and declared shared-pool `capacity / expected per-workflow demand` | Gray-box declarations or white-box model; response proxy is labeled | Theoretical bottleneck-law upper bound; intrinsic demand and hidden resources may be unknown |
| B2 | Independent M/M/c service queues, then interactive-law fixed point for closed populations | Declared worker counts and positive duration proxies | Open-network approximation; no fork-join/product-form claim, bounded buffers, retry feedback or exact workflow tail |

## B0 static heuristic

For closed-loop query `N_target`, an explicitly supplied `Dataset.reference_concurrency` is required. B0 computes `X_ref = completed reference workflows / documented observation duration` and `X_target = X_ref * N_target / N_ref`. Reference concurrency is separate from calibration sample size, target, active-workflow observations and backend concurrency. The calibrated dataset records the original approved observation window and never uses the subsample count divided by the entire run duration. B0 returns insufficient data when reference concurrency is absent or zero, exposure is unavailable, or the completed-workflow minimum is unmet. Open-loop B0 simply echoes target offered rate as a named naive no-loss/no-saturation heuristic. It does not predict capacity. Complexity is O(workflows + attempts).

## B1 service demand and resource bounds

For resource `r`, expected demand is `D_r = sum_s V_s * H_{s,r}` seconds per workflow. `V_s` counts initial logical operations, including observed conditional visits, while retries add their actual attempt durations to total resource demand. Known worker capacity `m_r` gives `X_r = m_r / D_r`. Rate `q_s` calls/s gives `X_s = q_s / V_s`. An explicitly declared shared pool has one capacity and aggregate member holding demand summed once. Local worker and rate limits remain distinct. The reported theoretical throughput bound is the minimum applicable resource bound. Equal minima return all tied resource IDs in stable order.

Measured-local request response durations include client/backend overhead and may include queueing; current observable-only B1 labels them proxies. They are not intrinsic server service times. Failed attempts with observed duration can add demand, while censored attempts cannot. If any required operation's demand is unavailable, that resource cannot be bounded. Missing workers stay unknown. A worker declaration of one must be supplied explicitly. B1 does not infer fixed branch probability from absent branches. Its current API uses observed branch visit frequencies. It does not produce a safe concurrency from the throughput bound. Complexity is O(workflows + attempts + services).

## B2 queueing approximation

`mmc(lambda, S, c)` implements stationary M/M/c with exponential service, Poisson arrivals, homogeneous work-conserving servers and infinite waiting room. Erlang C uses a recurrence for the finite sum and geometric tail, avoiding factorials. `rho=lambda*S/c`; at or above one it returns unavailable. `Wq=P(wait)/(c/S-lambda)` and `R=Wq+S`. The exact M/M/1 response percentile is `-ln(1-p)/(1/S-lambda)`; it is exposed only by the standalone M/M/1 calculation. No multi-server or workflow percentile is fabricated.

Open-loop predictions use the imposed arrival rate. An unstable queue returns an outside-domain status. Closed-loop predictions use `N = X(R(X)+Z)`. B2 brackets X below the smallest declared resource capacity and bisects `F(X)=X(R(X)+Z)-N`, checks a scaled residual and stops after 200 iterations. Here `R(X)` is a sum of independent service-visit M/M/c mean responses. This is an open-network approximation embedded in a finite-population interactive law. It is not exact finite-population mean value analysis. A one-server, zero-think example with S=10 ms and N=10 yields about 90.909/s and 110 ms response from this approximation. The exact closed single-server reference is 100/s and 100 ms. The difference is documented approximation error.

Black-box B2 abstains from absolute capacity when workers or positive service-duration proxies are missing. Gray-box declarations can resolve worker counts and explicit pool capacities. White-box service times are declared model inputs; branches remain unsupported where probabilities are not declared. Parallel operations contribute separately to resource demand. Their response means are summed only as an explicitly approximate service-work sum, not an exact fork-join workflow latency. Retry visits, shared-pool overlap, finite buffers and client admission feedback can invalidate independent queues. No prediction interval, confidence, SLO pass or safe-concurrency claim is inferred from these means.

The prediction `mean_ms` is mean workflow latency when the estimator has a defensible workflow-level value; B2's current multi-service aggregate is labeled an approximation in assumptions. Percentile fields remain null without a supported distribution. Throughput capacity, requested operating-point throughput, the queueing approximation, SLO-constrained concurrency and observed saturation are different quantities. 5A pre-registration inputs for epsilon, timeout/rejection limits, observation minima, repetitions and backlog policy remain unresolved and are not supplied by diagnostic results.

## Hand checks

| Calculation | Result |
|---|---|
| B0: 100/s at N=10, query N=30 | heuristic 300/s |
| B1: two workers, 20 ms/workflow | 100/s bound |
| B1: four visits × 10 ms, two workers | 50/s bound |
| B1: LLM 2×40 ms/8 workers; DB 4×10 ms/2 workers; auth 1×5 ms/4 workers | 100, 50 and 800/s; DB is minimum |
| B1 shared pool: two 10 ms operations, one permit | aggregate 20 ms; 50/s |
| B1 rate: 120 calls/s, 3 visits | 40 workflows/s |
| M/M/1: S=10 ms, lambda=50/s | rho=.5, Wq=10 ms, R=20 ms, p95=59.914645 ms |
| M/M/1: lambda=90/s | rho=.9, R=100 ms |
| M/M/1: lambda=100/s | no stationary finite mean |
| M/M/2: S=10 ms, lambda=100/s | rho=.5, Erlang C=1/3, Wq=3.333 ms, R=13.333 ms |
| Interactive law: N=20, R=150 ms, Z=50 ms | X=100/s |
| Delay-only: N=10, R=100 ms, Z=100 ms | X=50/s |

The executable `examples/analytical_estimators.py` compares methods on one identical black-box input. B1 and B2 require declarations for absolute capacity and demonstrate gray-box partial predictions. These examples verify equations only.
