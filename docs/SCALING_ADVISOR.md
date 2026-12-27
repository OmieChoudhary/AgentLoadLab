# Experimental scaling advisor

AgentLoadLab issues advice about logical workflow concurrency. Each decision
requires independent verification. The three historical invoice and broader
workload studies retain their own protocols and results. The invoice
operational verdict remains **NO-GO**.

## Interfaces and policy rules

The advisor takes a versioned policy, an optional admissible calibration
dataset and a sequence of timestamped observation windows. Concurrency is a
count of workflow agents, throughput is successful workflows per second,
latencies are milliseconds and timestamps and durations are integer
nanoseconds on one clock. A cohort has its own identifier, condition-free
public observations and explicit availability time. Rate constraints use
the measured failure and workflow-timeout counts per terminal workflow and
rejections per offer. Attempt timeouts are retained separately. The
loopback adapter marks workflow-timeout evidence unknown if observed
failures and attempt timeouts do not identify it. Comparisons require
sufficient completed cases. The supported criteria cover workflow P95,
workflow failure and timeout rates, and admission rejection. Quality,
backlog and service-specific SLO contracts require separate support.

| Policy | Rule |
|---|---|
| C0 fixed | Move strictly toward the configured fixed population on the grid within the ramp. At the configured target, hold. |
| C1 reactive | Increase only below the user-declared latency headroom threshold with other observed constraints passing. On violation, choose a bounded lower grid point. The interval between headroom and violation implements hysteresis. |
| C2 AIMD | Increase by at most the configured additive step, or target floor of the current population times the decrease factor. Choose the nearest permitted lower grid point on a violation. |
| C3 replay | Query existing B3 with declared resource timing and optimize forecast throughput on supported candidates. |
| C4 stochastic | Use B4's declared-resource simulation with bounded repetitions under the same point objective. |
| C5 evidence-aware | Add consecutive valid, fresh same-population observation windows, sufficient headroom, modeled SLO qualification and agreement of the current forecast with observation. Increases require an explicit positive forecast margin. |

C0 and C1 implement the fixed and observed-threshold roles in the archived
[controller design](SCALING_CONTROLLER.md). C2 is a second transparent
reactive baseline. C3–C5 implement the capacity-aware and uncertainty-aware
roles with finite supported candidates and explicit abstention. Queue,
dependency and quality objectives in the archived design require reliable
signals beyond these workflow-level observations. This implementation uses
an explicit constrained throughput objective, in place of a weighted
utility with unavailable terms.

Under maximum throughput, equal forecasts favor the lower concurrency.
Under minimum concurrency, choose the smallest candidate meeting the
declared throughput objective and the constraints. The current population
is always included for evaluating a hold. Values outside the ramp stay
visible but cannot be requested. Missing, guarded and censored forecasts
stay in the decision with their reasons. A selected candidate is best
among the evaluated eligible candidates. Unknown candidates and untested
concurrency levels carry no passing claim. Existing evidence qualification
supplies model execution status, availability and requests for further
measurements. Candidate pressure uses B4's reported resource utilization
when available.

## Sequential evidence and safeguards

Each decision receives one observation or explicit missing evidence.
Future timestamps, repeated cohort IDs, overlapping measurement windows,
mismatched populations and repeated epochs are rejected. An expired or
invalid window withholds adaptive advice. Initial calibration carries a
digest and release time. Features are copied, and a decision depends on
its prefix, identified by a digest of the current input and previous
decision. Runtime timings are serialized separately from canonical
decisions. Offline readback can replay identical decisions from the same
saved inputs. The evaluator cannot supply future outcomes, private
diagnostics or oracle policy scores to the advisor.

Positive policy margins reserve explicit headroom. They are user inputs,
separate from the reported raw P95. C5 abstains if the current observed
P95 exceeds the current forecast by more than that configured margin,
if evidence disagrees, or if consecutive windows fail to meet required
support. No prior holdout-derived latency correction or calibrated
confidence claim is used.

Cooldown begins when an action is advised, including in historical shadow
replay where proposals may be unapplied. A fresh, eligible observed
violation can trigger a bounded decrease during cooldown. This exception
does not authorize an increase. After two proposal reversals inside the
configured rolling epoch window, adaptive increases pause until reversals
expire. Missing evidence never initiates an adaptive increase. A simulator
event or offer limit withholds a forecast, including a horizon reached
after using the last allowed offer. A preflight caps concurrent agents,
queries, planned event and offer totals and B4 repetitions. Actual compute
time is measured separately. Research experiments use only controlled
local fixtures.

## Reproduce the example

```sh
uv run --offline python examples/scaling_advisor.py --output runs/scaling-advisor-example
uv run --offline agentloadlab advise list
uv run --offline agentloadlab advise plan runs/scaling-advisor-example/support-api-C3.json
uv run --offline agentloadlab advise run runs/scaling-advisor-example/support-api-C3.json --output runs/advice.json
uv run --offline agentloadlab advise inspect runs/advice.json --json
```

The example uses simulated calibration and a scripted timeline for all
three workflow families. It shows what the advisor would report from
that timeline. Its observation sequence does not measure the consequences
of alternative proposals. The independent localhost runner instead uses
the approved policy proposal as the next synthetic fixture population,
collects fresh public measurements, and computes policy scores offline.
[Draft study and scientific approval](../research/CONTROLLER_EVALUATION.md)
