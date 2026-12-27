# Research results and reproduction

AgentLoadLab evaluates conditional predictions against independent localhost
runs of synthetic agent workflows. Matched forecasts sharing reference
cells are dependent. Each protocol, seed namespace and interpretation stays
separate.

| Study | Finding | Reproduction and data |
| --- | --- | --- |
| Invoice pilot | Controlled B3 and B4 lowered throughput MAE versus linear extrapolation. The tested grid provided no resolved SLO failures. | [Report and commands](../research/PILOT_RESULTS.md), [compact JSON](../research/pilot_results.json) |
| Invoice operational follow-up | Both controlled predictors missed all three first SLO crossings and gave three false-safe calls in 18 evaluable predicted passes. The registered operational verdict is **NO-GO**. | [Report and commands](../research/OPERATIONAL_FOLLOWUP_RESULTS.md), [compact JSON](../research/operational_followup_results.json) |
| Support and Engineering generalization | B3 and B4 lowered throughput MAE. B3 used 3.48 s of forecast computation versus 70.09 s for B4. P95 underprediction persisted. | [Report and commands](../research/GENERALIZATION_RESULTS.md), [compact JSON](../research/generalization_results.json) |
| Localhost controller evaluation | Fixed concurrency had the highest throughput. Predictive and reactive throughput were similar on the tested schedule. B3 and B4 chose identical actions across the 24 paired decisions. | [Report and commands](../research/CONTROLLER_EVALUATION_RESULTS.md), [compact JSON](../research/controller_evaluation_results.json) |

The [latency error analysis](../research/LATENCY_ERROR_ANALYSIS.md) compares
declared holding demand with measured occupancy. The discrepancy is a
plausible contributor to tail bias. Causality was not isolated.

See the [release provenance](RESEARCH_PROVENANCE.md) for the relationship
between historical study revisions and this repository.

## What you can reproduce from a checkout

- Open **Research & Benchmarks** to explore the checked-in compact
  reports. **Scaling Advisor** includes the recorded controller windows.
- Rebuild the bundled calibration and dashboard summaries from synthetic
  examples and compact records with
  `uv run --offline python examples/build_dashboard_data.py`.
- Run `uv run --offline bash examples/prediction_quickstart.sh` to generate
  a fresh synthetic CLI forecast. This uses demonstration calibration.
- Run the offline `inspect` commands in the relevant reports if you have
  that study's preserved raw run directory. Those raw data directories
  are absent from a clean checkout. Rebuilding the dashboard or reading
  the compact tables does not re-score the raw evidence.

B3 sometimes gave lower aggregate errors and consistently used less
compute in these comparisons. The studies do not establish that replay
universally outperforms stochastic simulation or that the advisor can
safely control production workloads.
