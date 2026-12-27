# AgentLoadLab

**Forecast how your AI agents scale before you deploy them.**

AgentLoadLab is a local performance forecasting and simulation toolkit for AI
agent workflows. Compare throughput, latency and resource contention across
concurrency levels, infrastructure assumptions and scaling policies.

![Actual dashboard demonstration showing an invoice inference worker change and the resulting conditional throughput and P95 forecasts](docs/images/dashboard-demo.gif)

[Static overview](docs/images/dashboard-overview.png) · [Dashboard guide](docs/DASHBOARD.md) · [Research results](docs/RESEARCH.md)

## Quick start

Use Python 3.12, [uv](https://docs.astral.sh/uv/getting-started/installation/)
and a browser. The v0.1.0 candidate was verified on Apple Silicon macOS with
Chrome. Node.js is needed only to develop the frontend.

From a terminal, clone the repository and launch the dashboard.

```sh
git clone https://github.com/OmieChoudhary/AgentLoadLab.git
cd AgentLoadLab
uv sync --locked
uv run agentloadlab dashboard
```

From an existing checkout, run the last two commands. The dashboard opens on
loopback with examples ready to explore. Use Ctrl+C in the terminal to stop
it. The bundled examples need no API keys, historical run directories or
external inference. After installing dependencies, it also runs offline.

```sh
uv run --offline agentloadlab predict list
uv run --offline bash examples/prediction_quickstart.sh
```

## Explore a capacity change

Choose **Invoice processing → Inference bottleneck**, open **Scale
Playground**, and select **8 agents**. Choose the **Llm** service, change its
workers from **1 to 3**, and run the forecast. In this bundled example,
controlled replay predicts throughput rising from **96 to 155 workflows/s**
and P95 falling from **80 to 50 ms**. These are conditional forecasts for a
synthetic workload. You can reset the scenario or export the baseline,
modified forecast and settings as JSON.
[Scenario screenshot](docs/images/dashboard-scenario.png)

The dashboard also includes Customer Support RAG and Software Engineering.
Inspect the workflow graph and resource declarations, compare discrete
operating points, or use the Scaling Advisor to examine proposed actions,
constraints and abstentions. The advisor is experimental and has no
infrastructure actuation. The inspector validates supported AgentLoadLab
JSON artifacts. See the supported schemas before preparing your evidence.
[Dashboard and import formats](docs/DASHBOARD.md) · [Scaling Advisor](docs/SCALING_ADVISOR.md)

## What the studies found

Each row is a separately designed experiment. Figures are mean absolute
throughput error in workflows/s on synthetic workloads measured on localhost.
B3 and B4 received controlled resource declarations.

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
  comparisons, respectively.
- In the independent controller evaluation, fixed concurrency delivered
  the most work. B3 and B4 advice achieved similar throughput to reactive
  control, each with eight versus ten violating windows out of 24 and
  about 4.8% fewer configured agents on average. B3 and B4 chose identical
  actions across the 24 paired decisions.
  [Controller evaluation](research/CONTROLLER_EVALUATION_RESULTS.md)

These studies establish conditional forecasting utility on the tested
synthetic grids. Sparse traces may leave routes or resources unidentified.
Tail bias limits operational advice. Production reliability, predictive
interval coverage and autonomous scaling safety remain unestablished.
[Evidence and reproduction guide](docs/RESEARCH.md)

## How it fits together

The Python engine evaluates explicit workload and resource assumptions.
It compares linear extrapolation, analytical bounds and queueing
approximations, whole-workflow replay, and stochastic simulation.
Evidence qualification accompanies the forecast and advisory output.
Independent loopback measurements are assessed separately. The dashboard
uses the same Python engine as the CLI.
[Architecture and documentation index](docs/INDEX.md)

## Contributing and citing

See the [contribution guide](CONTRIBUTING.md), [maintenance priorities](ROADMAP.md)
and [v0.1.0 candidate changelog](CHANGELOG.md). Use [CITATION.cff](CITATION.cff)
to cite the software and the relevant individual report for empirical claims.
Project-owned source code is licensed under [Apache-2.0](LICENSE). Bundled
components retain their upstream licenses and notices.
[Licensing and attribution](docs/THIRD_PARTY_NOTICES.md)
