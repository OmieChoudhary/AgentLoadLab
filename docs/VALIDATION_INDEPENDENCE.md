# Empirical reference boundary

The localhost fixture owns its HTTP driver, admission decisions, real semaphores and monotonic clock. The [simulation kernel](SIMULATION_KERNEL.md) owns a virtual clock, event calendar, per-route FIFOs, permit accounting, request transitions, cancellation, deadlines and occupancy integrals. Neither implementation consumes the other's execution code or results. Shared inputs are limited to declarative configurations, schemas, seed utilities, serialization and documented contracts.

Run `uv run pytest tests/simulation` for analytical and generated checks without HTTP. The import regression inspects simulator sources and checks fresh interpreters for fixture modules after replay. Run `uv run pytest tests/validation` separately for the real loopback implementation. Coincident-event priorities, atomic acquisition and virtual durations are explicit simulation assumptions. OS timing, HTTP overhead and scheduling jitter remain properties of the measured reference. No fixture timings were used to choose simulator behavior.

## Estimator information regimes

Future estimators should receive selected inputs directly. The experiment
driver owns file access and records the regime and permitted fields.

| Regime | Permitted inputs |
|---|---|
| Black box | Observable traces only. For the fixture, supply `observations.json` alone. Exclude the run directory, configuration hash, topology, manifest, diagnostics and measured summary. |
| Gray box | The same traces plus an explicit allowlist of independently supplied infrastructure metadata, such as documented worker counts or queue limits. Keep unspecified limits unknown. |
| White box | For controlled simulation validation, supply all relevant declared scenario parameters, including topology, demands, policies, windows and overrides. Keep realized future events and held-out outcomes out of prediction inputs. |

All three regimes exclude privileged empirical fixture diagnostics. Release B6 reference outcomes only after predictions are frozen. File separation supports explicit data selection and assumes trusted local experiment code.

Shared graph specifications, verifier assumptions, seed addressing and metric definitions can induce correlated mistakes even with independent implementations. Test analytical queue cases, split by workflow/backend configuration and preserve failures and censored crossings. Timer-based work and same-host contention limit external validity.

The simulated client has its own topological traversal, synthetic evidence,
virtual deadlines, FIFO slots, admission driver and verifier. The CLI loads the empirical driver only
for fixture commands. Offline integration tests
install a Python socket audit hook and check module isolation on all three
pilot topologies. Supply only the two observable JSONL streams for trace-only
simulation analysis. Comparisons with measured runs require matching admission
mode, window boundaries, timeout policy and observation cohorts.
