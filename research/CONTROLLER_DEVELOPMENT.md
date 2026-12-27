# Controller development verification

The synthetic shadow example runs B3 and B4 over calibration traces from
all three workflow families and scripted runtime observations. On invoice
inference, B3 predicted 96 workflows/s at N=6, 8 and 12 and selected
N=6 by the lower-population tie-break. The reactive policy advised
N=12 at the same initial N=8. On Support API/account, B3 predicted
94 workflows/s at N=8 and 93 at N=12 and held N=8. On Engineering
inference it held N=8 and rejected N=12 because the predicted P95 was
208 ms against the 165 ms upward candidate threshold. The evidence-aware
policy withheld invoice advice when the observed P95 conflicted with
the current forecast, and withheld advice on the missing-P95 window.

The separate localhost development run completed **16 fixture slots**,
including one calibration and 15 policy windows. All policies started
at N=8 on pooled Support API/account. Each observed three different
conditions, so no forecast-qualified proposal has a same-condition
matched follow-up. False-safe rate is unavailable.

| Policy | Nominal, reduced, restored proposals | Successful workflows/s | Violating windows | Abstentions | Forecast compute (s) |
|---|---|---:|---:|---:|---:|
| C0 | hold 8, hold 8, hold 8 | 75.90 | 1 | 0 | 0 |
| C1 | up 12, down 8, hold 8 | 74.36 | 1 | 0 | 0 |
| C3 | hold 8, down 4, hold 4 | 64.10 | 1 | 0 | 0.057 |
| C4 | hold 8, down 4, hold 4 | 64.62 | 1 | 0 | 0.382 |
| C5 | abstain, down 4, hold 4 | 65.13 | 1 | 1 | 0 |

C3 and C4 each made four forecast queries. Total decision computation was
0.058 s and 0.386 s, respectively. Reactive advice changed direction once.
Each reduced-capacity window violated at least one observed constraint.
The short cooldown prevented an immediate repeat action as the fixture
restored capacity. This is a one-topology, one-seed development check.
It exercises policy and fixture integration. Policy rankings, false-safe
rates and counterfactual regret remain unresolved. No development
outcome was used to fit a latency correction or tune the formal settings.

Fixture time was 19.26 s. Artifacts occupied 7.64 MB raw and 0.82 MB
gzip-equivalent. Deterministic inspection rederived the public
observations, checked artifact digests, replayed the sequence and
recomputed assessment metrics. [Compact data](controller_development.json)

```sh
uv run --offline python -m agentloadlab.controller_study rehearse --root runs/controller-dev-reproduction
uv run --offline python -m agentloadlab.controller_study inspect --root runs/controller-dev-reproduction
uv run --offline python -m agentloadlab.controller_study manifest > runs/controller-formal-manifest.json
```

The prospective formal study uses two topologies, two independent blocks,
five policies and six windows per trajectory. Its worst-case fixture
reservation is 868 s under the 900 s cap. Scaling from the development
slots, anticipate about 290–340 s of fixture collection and 10–25 MB
gzip-equivalent storage. The runner enforces a 1 GB cap. These are planning
estimates. [Protocol and approval scope](CONTROLLER_EVALUATION.md)
