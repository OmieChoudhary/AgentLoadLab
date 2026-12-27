# Contributing to AgentLoadLab

Use Python 3.12 and uv. Run the following commands from the repository root.

```sh
uv sync --locked
uv run --offline pytest
uv run --offline ruff check .
uv run --offline ruff format --check .
uv run --offline mypy src
```

For dashboard changes, use Node 22.13 or newer. Install pinned dependencies
with `npm ci --prefix frontend`, then run `npm --prefix frontend run typecheck`,
`npm --prefix frontend run lint`, `npm --prefix frontend test` and
`npm --prefix frontend run build`. The
[dashboard guide](docs/DASHBOARD.md#develop-and-rebuild) explains browser
tests and regeneration of the tracked build and demo assets.

Keep pull requests focused. Include the behavior changed, the verification
commands and their results. For a visual change, attach a screenshot or
short recording from synthetic evidence. For a forecasting discrepancy,
include the workload, configuration identity, estimator and version,
information regime, operating points, seeds, and expected and observed
behavior. Share only public-safe artifacts.

Separate calibration from held-out measurements. Keep simulated and
measured results labeled and preserve abstentions and failed runs. Claims
about accuracy should identify matching, units, denominators and limits.
Keep formal protocols, results and seals intact. For a new workload,
propose its DAG and resources, the synthetic test case, and what it adds
to the existing workload families.

Use the [security policy](SECURITY.md) for vulnerability reports and the
[code of conduct](CODE_OF_CONDUCT.md) for community expectations.
By submitting a contribution for inclusion, you agree to the contribution
terms in the [Apache-2.0 license](LICENSE). Identify any independently
licensed material and include its attribution.
