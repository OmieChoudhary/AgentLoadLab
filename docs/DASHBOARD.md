# AgentLoadLab dashboard

Forecast how your AI agents scale. The dashboard provides a local
workspace for comparing concurrency and resource assumptions, examining
underlying workflow graphs, and inspecting the evidence behind forecasts
and advisory decisions.

## Install and launch

From a repository checkout with Python 3.12 and uv:

```sh
uv sync --locked
uv run agentloadlab dashboard
```

The launcher binds to an available IPv4 loopback port and opens your
browser. It prints the URL. Use Ctrl+C to shut it down.

```sh
uv run --offline agentloadlab dashboard --host 127.0.0.1 --port 8789 --no-browser
```

A fixed port in use produces a bind error. Omit the port to get an
available one. Node and extra Python web dependencies are unnecessary
for launch. Installed dependencies are sufficient for offline use.
The bundled application uses local JavaScript, CSS, a geometric vector
mark and system fonts.

## Try the bundled scenarios

1. Open Overview. Switch the Workflow selector among Invoice processing,
   Customer Support RAG, and Software Engineering. Each family has
   its registered synthetic topology choices.
2. Select Invoice processing and the Inference bottleneck. In Scale
   Playground, choose Llm as the service, change Service workers from
   1 to 3, and run the forecast. At eight agents the bundled B3 example
   compares 96 to 155 workflows/s and P95 of 80 to 50 ms. These are
   conditional forecasts under synthetic assumptions.
3. Compare explicit operating points. Use Reset to return to the bundled
   baseline. Save stores settings in the current browser. Restore
   reloads those settings into the form. Export JSON downloads the last
   completed forecast, its baseline and the exact settings used.
4. Open the workflow explorer and select a node with the mouse or by
   pressing Enter on a focused node. Drag or use the arrow keys on
   the focused graph to pan. Zoom, fit and reset use labeled buttons.
   Node details include configured resources, synthetic calibration
   visits and modeled pressure when available.
5. In Scaling Advisor evaluate B3 at eight agents. The default Invoice ERP
   example proposes six agents. Withhold observed P95 to see the reason
   for abstention. The recorded controller trajectories are separate
   measurements. A proposal at the final epoch has no subsequent outcome.
6. In Research & Benchmarks, open the four studies independently. The
   operational follow-up shows the registered NO-GO and false-safe matrix.
   Filters apply where the compact artifacts include matching values.
7. In the inspector, choose the structural abstention or an uncertainty
   example. Import an AgentLoadLab JSON artifact to see its schema
   validation and evidence summary.

## Forecasting and evidence

B3 declared-resource replay is the default. B4 uses up to four stochastic
realizations per candidate in the dashboard. B0 uses the bundled exhaustive
low-load exposure at size 25. B1 displays an analytical bound separately
from forecast throughput. B2 can abstain when the independent queueing
approximation does not support the topology. The app lists only resource
adjustments implemented by the chosen estimator and topology.

Controls support declared workers, intrinsic holding demand, shared-pool
capacity, queue or rate limits, and think time as applicable. Edits are
finite hypothetical alternatives. The scenario adapter uses the same
structural overlay logic as the Python sensitivity commands. Points use
the actual numeric concurrency axis. Connecting segments guide the eye
between evaluated points. Unsupported points remain gaps. The P95 overlay
is the user-selected constraint. The other dashboard checks use 1% failure,
timeout and rejection thresholds.

The inspector accepts single version 1.0 JSON files in the existing
`Features`, `Dataset`, prediction `Report`, bootstrap `Sensitivity`,
structural `Findings`, `EvidenceReport` and advisor `Result` formats.
For directory artifacts, select the inner JSON file, such as
`predictions.json`. Imports receive contract and evidence validation.
The dashboard does not authenticate a user's imported file against its
original run directory or use it as live calibration. Bundled calibration
is simulated. Historical compact reports contain independent measured-local
results. Resource candidates and modeled utilization are conditional
diagnostics. The historical invoice operational verdict remains NO-GO.

## Local safeguards

The server uses bounded concurrent handlers, a single active compute slot,
an eight-point grid capped at 32 agents, 25,000 events and 500 offered
workflows per realization, and at most eight overrides. Forecasts run for
one virtual measurement second with up to one second of drain.
Cancelling detaches the browser request and prevents a stale chart update.
Python may finish that bounded computation before accepting a new
request. A 429 response means the compute slot is busy.

The local JSON input limit is 1 MB, with a 900 KB browser import limit and
3 MB JSON response cap. Host and origin are checked. Supported paths
are allowlisted, and imports accept data only. The dashboard has no
telemetry, upload service, remote assets, infrastructure actuation,
or arbitrary filesystem browser. Save uses browser-local settings.
Frozen studies are served through bundled, read-only copies.

## Develop and rebuild

The frontend uses React, TypeScript and Vite with CSS variables, Lucide
icons, Recharts and a custom SVG DAG renderer. The package lock includes
ESLint and Playwright for verification.

```sh
npm ci --prefix frontend
uv run --offline python examples/build_dashboard_data.py
npm --prefix frontend run build
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run test:browser
```

Node 22.13 or newer is required for frontend development. Chrome is the
default Playwright channel. To use Playwright-managed Chromium, install it
with the Playwright CLI and set `AGENTLOADLAB_BROWSER=default`. Browser tests start the single Python
server on port 8789 and shut it down afterward.

For iterative UI work, run `npm exec -- vite build --watch` from the
frontend directory and refresh the Python-served browser tab. The build writes to
`src/agentloadlab/dashboard_web`. Data generation runs only the synthetic
calibration and preview computation and transforms checked-in compact
results. It requires no historical run directories and launches no
formal measurements.

Set `AGENTLOADLAB_SCREENSHOTS=runs/visual` when running the browser suite
to retain all 24 page and viewport screenshots under the frontend
directory. The repository includes the [overview](images/dashboard-overview.png) and
[resource scenario comparison](images/dashboard-scenario.png).

## Release captures

For all six pages, the capacity comparison and a silent animated demo,
start the dashboard on port 8791 and run
`node frontend/scripts/capture-release.mjs` from the repository root.
This uses installed Chrome, Playwright and FFmpeg. It verifies the eight
agent B3 example before creating the GIF from captured browser frames.
[Launch asset index](release/ASSETS.md)
