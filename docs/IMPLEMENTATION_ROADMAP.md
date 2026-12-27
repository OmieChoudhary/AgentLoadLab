# Implementation Roadmap

Complexity is relative engineering effort: S small, M medium, L large. “EA”
means extended autonomous execution could help after the milestone contract and
tests are fixed; it does not authorize autonomous scope expansion.

| Milestone | Deliverables | Dependencies | Acceptance criteria | Verification | Complexity / EA |
|---|---|---|---|---|---|
| 1. Contracts | Typed schemas, config format, seed/run manifest, invariants | None | Versioned schemas round-trip; missing values preserved | `uv run pytest tests/contracts` | S / No |
| 2. Independent fixture | Local HTTP services, bounded client, metrics and deterministic queue cases | Contracts | Separate implementation reproduces known service/queue cases; no external calls | `uv run pytest tests/validation` | M / No |
| 3. Simulation kernel | Event queue, clock, resources, queues, failure/retry and background traffic | Contracts | Deterministic replay; conservation and ordering invariants | `uv run pytest tests/simulation` | M / No |
| 4. One vertical workload | Invoice graph, generator, verifier and canonical trace | 1–3 | Simulated and measured-local runs produce comparable summaries | `uv run agentloadlab run --workload invoice --seed 1` | M / Maybe |
| 5. Baselines | B0–B4, B6 reference runner, bottleneck labels | 4 | Estimates have assumptions, no test leakage, compact artifacts | `uv run agentloadlab estimate --run ...` | M / No |
| 6. Pilot analysis | Counts 5/10/25, grouped splits, interval metrics and report | 5 | Pilot protocol passes acceptance gates and records negative results | `uv run agentloadlab analyze --experiment pilot` | M / Maybe |
| 7. Broader workloads | Two synthetic workflow families, latency error analysis and bounded independent evaluation | 4–6 | Conditional numerical forecasting evaluated with the existing schema and estimators | `uv run pytest tests/workloads` | L / Maybe |
| 8. Full protocol | 5/10/25/50/100/250, sensitivity, ablations and reports | 6–7 | Reproducible held-out results and documented limits | `uv run agentloadlab experiment --config ...` | L / Yes |
| 9. Controller | Baselines, predictive policy, independent policy/reference evaluation | 8 | Action safety, no future information, oracle regret report | `uv run pytest tests/controller` | L / Yes |
| 10. SDK/adapters | Public Python SDK, OTel/framework adapters, export formats | 1–9 | Backward-compatible API and fixture adapter tests | `uv run pytest && uv run ruff check . && uv run mypy .` | L / Maybe |
| 11. Dashboard | Read-only local dashboard and report explorer | 6–9 | Displays required plots from stored artifacts without rerun | `uv run agentloadlab dashboard` | M / Maybe |
| 12. Integrations | Optional Ray/vLLM/KEDA/Kubernetes and agent-framework drivers | 9–11 | Integration tests isolated and clearly labelled measured/external | Adapter-specific CI | L / Yes |

The first implementation milestone should be **Milestone 1: contracts**, followed
by the independent validator (Milestone 2). Dynamic scaling and integrations
remain future scope until H1–H3 evidence exists.

## Prospective Milestone 7 amendment

The owner authorized broader forecasting research and systematic error
analysis on the basis of demonstrated conditional numerical feasibility.
The invoice operational follow-up remains NO-GO under its registered
acceptance gate. Reliable safe-concurrency recommendations and
production-ready autonomous scaling remain gated. Milestone 7 uses
a separately approved descriptive generalization study.

## Prospective Milestone 8 scope

The owner assigned the experimental dynamic scaling advisor to Milestone 8.
It covers fixed, reactive and evidence-qualified forecasting baselines,
causal offline or shadow execution, and a bounded independent policy study.
The table above preserves the earlier sequencing for context. The broader
protocol and subsequent controller research are outside this assignment.
Production actuation remains out of scope and the invoice operational
verdict remains NO-GO. [Advisory interface](SCALING_ADVISOR.md)

## Prospective Milestone 9 scope

The owner assigned the local interactive dashboard to Milestone 9. The
bounded demo estimates use existing Python estimators and advisor policies.
Historical experiments remain read-only, with no release or production
actuation in this milestone. [Dashboard guide](DASHBOARD.md)
