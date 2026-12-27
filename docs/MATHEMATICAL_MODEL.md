# Mathematical Model

## Entities and rates

Let (a\in\{1,ldots,N(t)\}) be a logical agent, (w) a workflow instance,
(v\) a workflow version, and (s\in\mathcal S) a backend service. A logical
agent may own multiple ready tasks but is not itself an HTTP request.

- **Logical population** (N(t)): agents admitted to the experiment/controller.
- **Active-agent concurrency** (A(t)): admitted agents with unfinished work.
- **Workflow arrival rate** (lambda_w(t)): new workflow instances per time.
- **Tool request rate** (lambda_{s}(t)): completed or admitted requests to
  service (s) per time, including retries unless explicitly stated otherwise.
- **Per-service demand** (D_s=E[B_s]): mean service time consumed by one
  completed workflow, including expected conditional calls and retries.
- **Capacity** (C_s): sustainable service work rate in service-time units per
  time for the configured worker pool; for a simple pool (C_s=m_s/E[B_s]).
- **Utilization** (ho_s=lambda_s E[S_s]/m_s), or (lambda_wD_s/C_s) when
  demand is measured per workflow.
- **Workflow throughput** (X_w): completed workflow instances per time.
- **Verified successful throughput** (X_v): workflows/time satisfying an
  independent quality predicate (Q(w)=1), so (X_v=X_wP(Q=1)).
- **Queueing delay** (W_{q,s}): time waiting before service at (s).
- **End-to-end latency** (L_w=t_{complete}-t_{arrival}), including waits,
  service, tool/network delay, backoff and coordination.
- **Retry amplification** (R_s=\text{all attempts}_s/\text{first attempts}_s);
  workflow amplification is the analogous ratio over all services.
- **Saturation:** a service is saturated at an operating point when its SLO,
  stability or error budget is violated; (ho_s\ge1) is a useful warning,
  not a universal SLO definition.
- **First SLO bottleneck:** the service with the earliest increasing-population
  crossing of its declared SLO, using a deterministic tie rule and recording
  ties/unknowns.
- **Sustainable concurrency** (N^*_epsilon): largest tested/estimated
  closed-loop population for which all SLOs and quality/cost constraints hold
  with violation probability at most (epsilon).
- **Maximum sustainable arrival rate** (lambda_w^*): supremum open-loop rate
  satisfying the same constraints.

For workflow (w), let (K_{w,s}) be the random number of attempts at (s)
and (S_{w,s,j}) their service times. Then

\[
D_s=E\left[\sum_{j=1}^{K_{w,s}}S_{w,s,j}\right],\qquad
\rho_s(\lambda_w)=\lambda_wD_s/C_s.
\]

The idealized bottleneck upper bound is

\[
\lambda_w^*\le \min_{s:D_s>0} C_s/D_s,
\]

before latency, finite buffers, burstiness, quality and budget constraints.

## Open versus closed workloads

An open workload supplies arrivals independently at rate (lambda_w) (or from
a specified point process); congestion does not change arrivals. A closed
population has (N) agents that issue the next task after the previous task,
so throughput and think/coordination time respond to delay. For a closed stable
system, operational analysis gives (N=X(R+Z)), where (R) is response time
and (Z) is external/think time. Little’s Law (L=lambda W) applies to a
stable time-average flow through a defined boundary with matching arrivals and
departures; it does not turn a closed system into an open one, remove warmup,
or identify tail behavior. It fails or needs care for nonstationarity,
loss/abandonment, censored runs, changing populations and feedback-dependent
sampling.

## Baseline estimators

1. **Static capacity (B0):** use documented (C_s), assumed fixed branch
   probabilities (p_{b}), and (D_s=\sum_b p_bE[B_{s|b}]); return the minimum
   bottleneck law and no unjustified tail claim.
2. **Mean demand (B1):** estimate (hat D_s) from calibration workflows,
   including calls and retries; (hat\lambda^*=min_s C_s/hat D_s).
3. **Queueing (B2):** for M/G/1 use (W_q=\lambda E[S^2]/(2(1-\rho))); for
   M/G/m use an explicitly labelled approximation such as Erlang-C plus service
   moments. Compose only when routing, independence and stationarity are
   defensible. Tail estimates require more than means.
4. **Replay (B3):** resample complete traces, preserve within-workflow order,
   scale arrivals/population and measure the first constraint crossing.
5. **Trace Monte Carlo (B4):** sample branch, duration, retry and correlation
   features from calibration traces and simulate many counterfactuals.
6. **Learned (B5):** optional supervised model over workflow/topology/features;
   nested grouped splits and uncertainty are mandatory.
7. **Measured reference (B6):** bounded localhost experiments estimate the
   actual reference envelope; B6 is not a predictor and cannot train on test
   outcomes.

## Assumptions and failure modes

| Assumption | Useful when | Agent-workload failure |
|---|---|---|
| Independent arrivals | Exogenous requests or randomized fixture | Shared user events, coordinated agents and burst shocks correlate arrivals |
| Stationarity | Short steady windows | Context, retries, cache state, quotas and controller actions drift |
| Poisson arrivals | Baseline open-loop model | Heavy tails, schedules and common upstream events create overdispersion |
| IID service times | Stable service/configuration | Input length, cache, tool arguments and branch state change service time |
| Work-conserving finite pools | Simple queues with visible workers | Batching, priorities, rate limits, admission control and hidden queues |
| Independent services | Separable microservices | Shared databases, network, caches and synchronized retries create coupling |
| No feedback | Exogenous traffic | Failures cause retries; delays alter closed-loop agent behavior |
| Known background traffic | Controlled fixture | Unknown tenants/background jobs shift capacity and bottlenecks |

Report assumption diagnostics and abstain when they are unsupported.

## Uncertainty-aware control objective

At decision time (t), choose logical population (n_t) and action (u_t) to
maximize expected verified throughput while satisfying conservative constraints:

\[
\max_{u_{0:T}} E\left[\sum_t X_v(t)-\alpha Cost(t)-\beta L_{tail}(t)
 -\gamma\,Coordination(t)\right]
\]

subject to

\[
P(L_{p99}\le l_{SLO})\ge1-\epsilon_L,\quad
P(Error\le e_{SLO})\ge1-\epsilon_E,\quad
Cost\le B,
\]
\[
P(\rho_s\le 1-m_s^{safe})\ge1-\epsilon_s\ \forall s,
\quad Q\ge q_{min},\quad n_t\in\mathbb N.
\]

The margin (m_s^{safe}) is a declared uncertainty/safety margin, not a
guarantee. Scaling incurs startup/teardown delay (H(u_t)), coordination cost
and possible duplicate work; include them in transitions and regret.
