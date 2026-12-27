# Executive Summary

## Decision: GO, with a narrowed claim

Agent-aware infrastructure research is timely, but major pieces already exist.
XPerf provides agentic serving trace replay; TraceLab provides real coding
agent traces; MCPMark and MCP-Universe provide stateful multi-tool evaluation;
Agent VCR and TracePact provide deterministic regression replay; and
HPA/KEDA/Ray Serve/vLLM provide reactive infrastructure scaling. Google,
Anthropic and recent papers also show that agent-team benefits depend on task
parallelism, coordination and cost.

The unresolved intersection is a reproducible, framework-neutral method that
uses a small calibration trace set to predict multi-service capacity envelopes
and first SLO bottlenecks for much larger logical agent populations, with
uncertainty, held-out validation and explicit quality/cost/latency constraints.

This matters because agent traffic is conditional, correlated, stateful,
retry-amplified and shared across model, tool, storage and gateway services;
token volume or HTTP concurrency alone can misrepresent demand.

Proposed differentiation is therefore scientific validation of workflow-aware
capacity prediction, followed by a controller that adjusts logical agent
population under quality, cost, deadline and backend constraints. Engineering
integration is useful, but not itself a novelty claim.

The biggest technical risk is distribution shift: synthetic or recorded traces
may not predict model-dependent behavior, provider throttling or production
topologies. The biggest commercial risk is platform vendors and observability
providers absorbing the functionality, while buyers may resist telemetry and
integration cost.

Initial experiment: seeded local invoice-exception services, six workload
families, 5/10/25 calibration traces, independent localhost validation, and
comparisons to token-only, empirical scaling, queueing, replay and Monte-Carlo
baselines. GO if held-out capacity/bottleneck prediction adds calibrated value;
pivot to a benchmark/schema project if it does not.
