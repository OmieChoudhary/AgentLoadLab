# Novelty Assessment

## Research-question classifications

| RQ | Classification | Assessment |
|---|---|---|
| RQ1 workload characterization | Active research with substantial overlap | TraceLab empirically characterizes coding-agent traffic; MCPMark supplies realistic multi-tool task traces; XPerf motivates replay. A broader, typed workload model covering conditional tools, retries, correlated arrivals and shared dependencies remains plausible, but characterization alone is not novel. |
| RQ2 trace-driven capacity prediction | Potential meaningful research contribution | Trace replay is established, GAUSS covers analytical/Monte-Carlo inference serving, and Agar covers compositional counterfactual microservice SLO bounds. The open gap is validated extrapolation from few traces to larger logical populations across model, tool, queue and rate-limit services with calibrated uncertainty. |
| RQ3 bottleneck prediction | Potential meaningful research contribution | Queueing, scheduling and tool-aware serving work exist (FastServe, TAO, GAPS/Vesta-related work). A workflow-level first-SLO-violation predictor across heterogeneous services remains insufficiently evidenced, but must beat strong queueing and simulation baselines. |
| RQ4 infrastructure regression testing | Active research with substantial overlap | k6 and conventional regression gates cover performance; LangSmith/Phoenix/Langfuse cover traces/evals; Agent VCR and TracePact cover deterministic replay/diff. Novelty requires predicting backend-demand regressions caused by prompt/model/tool/architecture changes, not merely detecting behavior changes. |
| RQ5 dynamic agent scaling | Active research with substantial overlap | AgentDropout, LATTE, Google scaling work and coding-agent compute-allocation work address population, coordination or cost. Potential contribution remains in runtime control using remaining work, capacity, quality and deadlines simultaneously. |
| RQ6 joint optimization | Potential incremental contribution | Many pieces exist separately: agent team compute allocation, serving schedulers, autoscalers and quality evaluators. A combined controller is not automatically scientifically novel; a meaningful result requires a reproducible formulation, strong baselines, ablations and Pareto improvements under held-out workloads. |

## Five closest competing implementations/workstreams

1. **XPerf** — closest to agentic serving load generation and trace replay.
2. **TraceLab** — closest public empirical trace dataset and workload analysis.
3. **MCPMark/MCP-Universe** — closest multi-tool stateful task environments and quality verifiers.
4. **Agent VCR/TracePact** — closest deterministic agent/MCP regression replay and diff.
5. **Ray Serve + vLLM/KEDA** — closest production infrastructure scaling primitives.

Agar is the closest methodological competitor for compositional counterfactual
SLO feasibility and should be included in all capacity/uncertainty comparisons.

AgentDropout and recent team-allocation papers are the closest algorithmic
competitors for logical population control, even though they are not complete
infrastructure implementations.

## What would establish contribution

AgentLoadLab should demonstrate all of the following before making a strong
scientific novelty claim:

- A workload representation that preserves agent state, DAG/conditional paths,
  tool/service dependencies, retries, correlations and logical-agent identity.
- A predictor trained/calibrated on a small trace set that estimates service
  utilization, tail latency, error/SLO violation and first bottleneck at larger
  populations, with held-out task families and uncertainty intervals.
- Independent localhost validation using a separately implemented service
  harness; the simulator must not be judged only against its own generated
  traces.
- Comparisons against empirical scaling, Little’s-law/queueing approximations,
  replay-only extrapolation, Monte-Carlo simulation and reactive HPA/KEDA-like
  policies.
- A controller that improves a pre-registered utility such as verified task
  throughput subject to quality, cost, latency and reliability constraints,
  including negative controls where scaling should not help.
- Reproduction across at least two workflow families and two backend topology
  configurations, with seeds, configurations and raw summaries archived.

## Engineering, scientific and commercial differentiation

**Engineering novelty:** an open, typed, local-first framework joining trace
capture/replay, synthetic branching, service simulation, capacity prediction
and controlled scaling. This is valuable even if individual techniques are
known.

**Scientific novelty:** only supported if the study reveals a generalizable,
validated relationship or controller policy that outperforms baselines under
held-out agent workflows and uncertainty, not merely a convenient software
integration.

**Commercial differentiation:** workflow-aware capacity guardrails and
regression reports that connect agent changes to infrastructure/cost/SLO impact
could be differentiated from generic observability, load testing and replica
autoscaling. The claim is conditional on integration quality and evidence of
customer pain.
