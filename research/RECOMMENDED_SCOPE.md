# Recommended Scope

## Recommendation

Proceed with a narrow research contribution: **uncertainty-aware, trace-driven
prediction of multi-service capacity envelopes and first SLO bottlenecks for
logical agent populations**, with explicit separation of logical agents,
requests and infrastructure replicas.

## Demonstration and experiment

The strongest open-source demonstration is a local invoice-exception workload
with six workload families, a typed trace schema, an independent localhost
validator, analytical/replay/Monte-Carlo baselines, held-out extrapolation and
compact reproducible reports. The minimum feasibility result is H2: prediction
of maximum sustainable logical concurrency and first bottleneck with calibrated
uncertainty on held-out configurations.

## Implementation order

1. Freeze schema, SLOs, seeds, threat model and experiment protocol.
2. Implement independent localhost service harness and deterministic queue
   validation.
3. Add trace capture, workload generators and replay.
4. Implement baseline estimators and uncertainty/calibration reports.
5. Evaluate held-out population/topology/branch/retry conditions.
6. Add regression-diff analysis for prompt/model/tool/workflow versions.
7. Only after evidence, add dynamic logical-agent control and joint objectives.

## Long-term roadmap

Keep multi-tool simulation, recursive delegation, provider rate limits,
quality-aware scaling, cost optimization, cross-framework adapters and
infrastructure integrations as roadmap capabilities. They should not be
implemented or claimed as validated in the initial milestone.

## Reconsiderations from competing work

Do not position trace replay, MCP evaluation, generic autoscaling, agent-team
size optimization or observability as new individually. XPerf and TraceLab make
agentic serving/load characterization a direct overlap; MCPMark and replay
tools make multi-tool regression a direct overlap; TAO/GAUSS and serving
schedulers narrow the systems novelty. The project should pivot away from a
generic “agent load tester” label if the independent validation cannot show
extrapolation value over replay and queueing baselines.
