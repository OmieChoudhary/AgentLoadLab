# AgentLoadLab

**Forecast throughput and latency for AI agent workflows.**

**[Try AgentLoadLab in your browser](https://omiechoudhary.github.io/AgentLoadLab/#playground)** · [Watch the 85-second demonstration](https://omiechoudhary.github.io/AgentLoadLab/#demo) · [Explore the research on GitHub](https://github.com/OmieChoudhary/AgentLoadLab/blob/main/docs/RESEARCH.md)

The browser playground compares precomputed forecasts from synthetic workflows. No installation or API key is required.

More concurrent agents can make workflows wait on the same inference worker,
tool, or API. AgentLoadLab is an experimental research toolkit for local
performance forecasting and simulation. Change a worker count in the
dashboard, compare throughput and tail latency, and inspect the assumptions
behind the forecast before running a full load test.

In independent synthetic localhost tests, resource-aware replay had lower
throughput error than linear extrapolation on the tested grids. The invoice
operational SLO evaluation returned **NO-GO**.

[Quick start](#quick-start) · [Worked example](#explore-a-capacity-change) · [Dashboard guide](docs/DASHBOARD.md) · [Research findings](https://omiechoudhary.github.io/AgentLoadLab/#research) · [Contribute](CONTRIBUTING.md)

## Quick start

Use Python 3.12, [uv](https://docs.astral.sh/uv/getting-started/installation/)
and a browser. Node.js is only needed for frontend development.

```sh
git clone https://github.com/OmieChoudhary/AgentLoadLab.git
cd AgentLoadLab
uv sync --locked
uv run agentloadlab dashboard
```

The dashboard opens on loopback with bundled examples. Use Ctrl+C to stop it.
After installing dependencies, the examples run offline without API keys or
historical run directories.

## Explore a capacity change

**[Watch the 85-second demo](https://github.com/OmieChoudhary/AgentLoadLab/raw/refs/heads/main/docs/videos/AgentLoadLab-demo-captioned.mp4)** · Captioned MP4, 2.9 MB, no audio

See how eight agents share one inference worker. Then follow a separate
localhost test where both models missed the first latency violation.

[![Dashboard demo showing how raising inference workers from one to three changes the conditional throughput and P95 forecasts](docs/images/dashboard-demo.gif)](https://github.com/OmieChoudhary/AgentLoadLab/raw/refs/heads/main/docs/videos/AgentLoadLab-demo-captioned.mp4)

Choose **Invoice processing → Inference bottleneck**, open **Scale
Playground**, and select **8 agents**. Choose the **Llm** service, change its
workers from **1 to 3**, and run the forecast. In this bundled example,
controlled replay predicts throughput rising from **96 to 155 workflows/s**
and P95 falling from **80 to 50 ms**. These are conditional forecasts for a
synthetic workload. You can reset the scenario or export the baseline,
modified forecast and settings as JSON.
[Static overview](docs/images/dashboard-overview.png) · [Scenario screenshot](docs/images/dashboard-scenario.png)

The dashboard also includes Customer Support RAG and Software Engineering.
Inspect the workflow graph and resource declarations, compare discrete
operating points, or use the Scaling Advisor to examine proposed actions,
constraints and abstentions. The experimental advisor never changes
infrastructure.

**Forecast inputs in v0.1.0** — Interactive forecasts use bundled synthetic
calibration data. Resource-aware forecasts require explicit infrastructure
declarations, which the examples supply. The inspector validates supported
AgentLoadLab JSON artifacts. General-purpose ingestion of third-party
traces is unsupported in this release.

**Future direction** — Vendor-neutral trace ingestion would let developers
bring observations from their own applications into local forecasts.
[Dashboard and import formats](docs/DASHBOARD.md) · [Scaling Advisor](docs/SCALING_ADVISOR.md)

## What the studies found

Each row is a separately designed experiment. Figures are mean absolute
throughput error in workflows/s on synthetic workloads measured on localhost.
B0 extrapolates from observed throughput. B3 and B4 also received controlled
resource declarations. Comparisons with B0 therefore reflect both the
forecasting method and the information available to it.

| Study | B0 linear | B3 replay | B4 stochastic |
| --- | ---: | ---: | ---: |
| [Invoice pilot](research/PILOT_RESULTS.md) | 31.63 | 12.71 | 13.96 |
| [Invoice operational follow-up](research/OPERATIONAL_FOLLOWUP_RESULTS.md) | 164.23 | 7.42 | 7.88 |
| [Support and Engineering generalization](research/GENERALIZATION_RESULTS.md) | 100.28 | 7.22 | 7.46 |

- **Invoice operational verdict: NO-GO.** Both controlled methods called
  the first observed SLO violation one tested step late in each of the
  three invoice topologies.
- In the generalization study, B3 reduced matched throughput MAE by 92.8%
  relative to B0. B3 and B4 underestimated P95 in 71/72 and 69/72 matched
  comparisons, respectively. Summed estimator computation on that study was
  3.48 s for B3 and 70.09 s for B4. This comparison applies to the tested
  grid, host, and simulation settings.
- In the independent controller evaluation, fixed concurrency delivered
  the most work. B3 and B4 advice achieved similar throughput to reactive
  control, each with eight versus ten violating windows out of 24 and
  about 4.8% fewer configured agents on average. B3 and B4 chose identical
  actions across the 24 paired decisions.
  [Controller evaluation](research/CONTROLLER_EVALUATION_RESULTS.md)

The results support conditional throughput forecasting on the tested grids.
In the generalization study’s black-box B4 arm, all sparse-trace cases
abstained because the paths were incomplete. Tail bias limits operational
advice. Production capacity accuracy, predictive interval coverage and
autonomous scaling safety remain unestablished.
[Evidence and reproduction guide](docs/RESEARCH.md)

## How it fits together

The Python engine evaluates explicit workload and resource assumptions.
It compares linear extrapolation, analytical bounds and queueing
approximations, whole-workflow replay, and stochastic simulation.
Evidence qualification accompanies the forecast and advisory output.
Independent loopback measurements are assessed separately. The dashboard
uses the same Python engine as the CLI.
[Architecture and documentation index](docs/INDEX.md)

To try forecasting from the checkout without the dashboard:

```sh
uv run --offline agentloadlab predict list
uv run --offline bash examples/prediction_quickstart.sh
```

## Contributing and citing

See the [contribution guide](CONTRIBUTING.md), [maintenance priorities](ROADMAP.md)
and [v0.1.0 changelog](CHANGELOG.md). Use [CITATION.cff](CITATION.cff)
to cite the software and the relevant individual report for empirical claims.
Project-owned source code is licensed under [Apache-2.0](LICENSE). Bundled
components retain their upstream licenses and notices.
[Licensing and attribution](docs/THIRD_PARTY_NOTICES.md)
