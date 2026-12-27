# Bounded synthetic predictor diagnostics

Reproduce with `uv run --offline python examples/predictor_diagnostics.py`.
These development checks use no held-out outcomes. No predictor was tuned.

## Variable demand

The 5C.2 example contains five consecutive observations, 8, 9, 10, 11 and
12 ms, from one agent over 50 ms. Each workflow visits one service once.
The gray declaration supplies one worker, the same five intrinsic demand
values with equal weight and zero failure probability. Target N is two,
with immediate replacement, cold start, zero warm-up and one second of drain.

- B0 scales 5 / 0.05 by 2, giving 200 workflows/s.
- B1 uses the observed 10 ms client-response mean as a proxy. Under these
  controlled zero-overhead conditions it equals the declared mean hold.
  The one-worker long-run bound is 1 / 0.010 = 100 workflows/s.
- B2 applies the open M/M/1 response function in the closed fixed point,
  giving 2 / (3 × 0.010) = 66.67 workflows/s.
- B3 runs observed-duration replay in this example. Its declared timing
  requires a fixed hold. Here it resamples whole durations without enforcing
  a worker queue. At seed 41, 38 successes in 0.2 s give 190 workflows/s.
  Two drain successes are excluded.
- B4 draws a fresh intrinsic duration for each request and enforces one
  worker. Five repetitions with root seed 41 had 20, 20, 20, 21 and 21
  successes at 0.2 s. Mean throughput was 102/s. Across these windows the
  completed holds comprised 29, 21, 26, 13 and 13 observations at 8 through
  12 ms respectively. The mean completed hold was 9.608 ms. Boundary
  selection and finite random sequences affect this descriptive mean.

## Duration check

Same fixed model and five addressed repetition seeds at every duration.
Throughput, sample SD, Monte Carlo SE and difference from 100 are in
workflows/s. End counts are average outstanding workflow clients after the
inclusive measurement tick. All windows started empty and drained fully.

| Seconds | Mean | SD | MCSE | Difference | Completed hold ms | End count |
|---:|---:|---:|---:|---:|---:|---:|
| 0.1 | 100 | 10 | 4.472 | 0 | 9.660 | 2 |
| 0.2 | 102 | 2.739 | 1.225 | +2 | 9.608 | 2 |
| 1 | 100 | 1 | 0.447 | 0 | 9.968 | 1.8 |
| 10 | 99.96 | 0.586 | 0.262 | −0.04 | 9.998 | 2 |

With two agents keeping one worker busy, the long-run renewal rate uses
the expected hold. A short realization can exceed that rate. No accounting
defect was found. These windows share prefixes, and neither monotone
convergence nor empirical prediction accuracy follows.

## Nested evidence

The second check uses one synthetic batch of 25 cases. Every third case
including the first takes an extra 5 ms call after the initial 10 ms call.
The existing calibration sampler uses seed 7 without replacement. Each
smaller selected ID sequence is a prefix of the next. The same graph, holds,
worker counts, target N=2, 200 ms duration and five B4 seeds are used throughout.
One arm declares probability 1/3. The other estimates selections / decisions.

| Sources | Selected branch | Fitted probability | Fitted arm workflows/s | Fixed arm workflows/s |
|---:|---:|---:|---:|---:|
| 5 | 1 | 0.20 | 98 | 97 |
| 10 | 2 | 0.20 | 98 | 97 |
| 25 | 9 | 0.36 | 97 | 97 |

The fitted probability changed with evidence even where rounded or discrete
throughputs coincided. This is a sensitivity check only. It cannot establish
sample efficiency, statistical significance or an accuracy trend.
