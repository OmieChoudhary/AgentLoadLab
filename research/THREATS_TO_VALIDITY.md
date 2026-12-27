# Threats to Validity

| Threat | Risk and mitigation |
|---|---|
| Unrealistic synthetic workloads | Hand-authored branching may miss real agent behavior. Use MCPMark/TraceLab-derived distributions where licensing permits, publish generators, and label synthetic versus measured data. |
| Incorrect queueing assumptions | Correlated arrivals, priority, batching and non-work-conserving schedulers violate simple models. Compare analytical, replay and independent localhost measurements; report where assumptions fail. |
| Temporal correlations | Shuffling can make a predictor look better than it is or erase meaningful bursts. Preserve timestamps, measure autocorrelation and include shuffled negative controls. |
| Trace selection bias | Coding or benchmark traces may overrepresent successful workflows. Stratify by task outcome, length, tool mix and failure mode; preserve negative traces. |
| Future-information leakage | Using final workflow length, future retries or post-run service capacity invalidates online prediction. Enforce event-time feature cutoffs and audit feature availability. |
| Distribution shift | New prompts, models, tools, policies and provider limits alter behavior. Hold out families and versions; report calibration drift and abstention. |
| Model-dependent agent behavior | A deterministic stub hides semantic changes and correlated tool choices. Treat the first experiment as infrastructure-method validation, then add recorded real traces without paid APIs. |
| Incomplete observability | External APIs and hidden queues expose only partial telemetry. Simulate missing spans and report performance by observability level. |
| Simulated versus real agents | A simulator may encode its own assumptions. Use independent localhost validation, known queueing cases and external trace replay; never call simulator agreement sufficient. |
| API concurrency versus logical population | One logical agent may issue sequential calls while many requests can be in flight. Report both IDs and never use them interchangeably. |
| Localhost artifacts | Shared machine scheduling, loopback networking and clock resolution differ from production. Pin run conditions, repeat seeds and treat absolute latency as non-generalizable. |
| SLO definition | Tail percentiles and error budgets can change conclusions. Pre-register SLOs and show sensitivity to p95/p99 and error thresholds. |
| Quality measurement | Task success may be noisy or incomplete. Use programmatic verifiers where possible, repeated runs, and separate quality from infrastructure metrics. |
| Controller confounding | A scaling policy may change task mix, quality and contention simultaneously. Use fixed task seeds, ablations and oracle regret on small instances. |
