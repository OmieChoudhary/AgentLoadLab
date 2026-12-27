# Dynamic Agent Scaling Controller

The controller changes logical agent admission, not backend replica count and
not per-service request concurrency. A separate infrastructure adapter may later
translate decisions into queues or deployments.

## Actions and observation

```text
SCALE_UP(k): admit k additional logical agents/tasks if ready independent work exists
SCALE_DOWN(k): stop/admit fewer agents only at safe task boundaries; do not drop work
HOLD: keep population unchanged
```

At time (t), the observation contains active agents, ready independent tasks,
workflow DAG/dependency state, task completion rate, estimated remaining work,
per-service utilization and queue growth, retry amplification, predicted
capacity intervals, quality score/confidence, deadline, remaining budget,
latency/error SLO headroom, action cooldown and scaling overhead estimate.

## Baseline policies

1. Fixed concurrency: a preselected (N).
2. Queue-length: scale up/down from ready-task or service-queue thresholds.
3. Utilization threshold: scale from observed service utilization with hysteresis.
4. Dependency-aware: scale only when independent ready work exceeds a minimum
   and joins/dependencies are not the critical path.
5. Capacity-aware heuristic: use lower confidence capacity bounds, SLO headroom,
   retry amplification and remaining budget to choose a safe target.
6. Uncertainty-aware predictive: maximize estimated marginal verified throughput
   subject to upper prediction intervals and a cooldown/ramp constraint; abstain
   to HOLD when estimates are unsupported.

The fixed and reactive policies are evaluated independently of the predictor.
Controller runs use the same task seeds and backend configurations; estimator
predictions are generated using only observations available at each decision.

## Decision rule

For candidate (k\in\{-K_{down},...,K_{up}\}), estimate

\[
U(k)=\widehat X_v(k)-\alpha\widehat{Cost}(k)-\beta\widehat{Tail}(k)
 -\gamma\widehat{Coordination}(k)-\eta\,Risk(k).
\]

Select the feasible candidate with the greatest lower confidence utility when
it exceeds a minimum improvement (delta); otherwise HOLD. Feasibility uses
upper latency/error/retry intervals, lower quality bounds, remaining budget,
capacity safety margins, cooldown and available independent work. SCALE_DOWN is
allowed only if it does not strand a critical task or violate the deadline
forecast.

## Evaluation

Measure verified tasks/time, quality, cost, p95/p99 latency, SLO violations,
deadline misses, population area-under-curve, action count, oscillation,
controller overhead and throughput regret against an exhaustive small-instance
oracle. Evaluate controller policies with (a) measured reference capacity and
(b) estimator outputs; the difference isolates estimator error from policy
quality. Include a no-parallelism negative control and a high-branching case.

## Future learning extensions

Contextual bandits may learn action-value estimates from workload state while
constraining exploration by hard SLO and budget guards. Reinforcement learning
may model delayed completion/quality rewards, but must use offline traces,
simulation-to-real validation, safe action sets and held-out seeds. Neither is
part of the initial scientific claim.
