# Calibration datasets

Build inputs only from versioned observable artifacts. The CLI requires an explicit origin, source clock window, observation cutoff, sample size and sampling seed. Calibration units are distinct admitted workflow instances. Requests and retries remain nested within each selected workflow.

```sh
uv run --offline agentloadlab calibrate build runs/<run>/observations.json --origin measured_local --size 5 --sampling-seed 7 --start-ns 0 --end-ns 1000000000 --cutoff-ns 1000000000 --output runs/calibration/example
uv run --offline agentloadlab calibrate build runs/simulation/<hash>/<run>/observable/workflows.jsonl --requests runs/simulation/<hash>/<run>/observable/requests.jsonl --origin simulated --size 10 --sampling-seed 7 --start-ns 0 --end-ns 1000000000 --cutoff-ns 1000000000 --output runs/calibration/simulation-example
uv run --offline agentloadlab calibrate inspect runs/calibration/example/features.json --json
```

The supported sizes 5, 10 and 25 use nested sampling. An independent addressable stream shuffles eligible workflow IDs without replacement. A sidecar records source run, seed, window and sampled IDs. Features renumber workflows and observed agents by admission order, shift timestamps to the declared window, and omit run IDs, paths, source hashes, seeds and selection order. A workflow is eligible by admission time, regardless of eventual success, failure, timeout or censoring. If the cutoff precedes terminal events, those events remain unavailable. Attempt identity, retries, known parent operations, branch decisions and terminal observations through the cutoff are preserved. Insufficient distinct admissions return an explicit result.

Measured-local input uses the public fixture trace contract. Simulator input requires client-facing workflow and request JSONL. Private service retirements, summaries, configuration, manifests, resource counters and future events are excluded. The builder cannot prove a cutoff was set before inspecting its source. Protocol drivers must register cutoffs and groups before opening reference outcomes.

## Information regimes

| Regime | Feature fields |
|---|---|
| Black | Workflow cases, client-facing attempts, dependencies when observed, branches and outcomes available by cutoff, and observation window. No infrastructure declarations or white-box model. |
| Gray | Black features plus individually supplied service worker, queue, rate, pool or fixed holding-time declarations, each with operator or deployment provenance. Unknown fields remain unknown. |
| White | Simulated cases plus declared simulation workflow, services, limits and workload. Measured-local traces are rejected. |

All feature contracts reject unknown fields. Only `features.json` is the estimator interface. Selection, split assignment, manifests, source artifacts, effective configuration and empirical reference remain administrative or evaluation data. This is an API boundary, not a sandbox for arbitrary code with filesystem access. Orchestration must restrict file access if predictors are untrusted.

## Grouped splits

Register run groups before outcomes are inspected. Group identifiers include source run, scenario, branch family, infrastructure family, seed family and correlated batch. Connected groups are assigned together by a seeded component shuffle to calibration, development, validation or heldout. Low-load support and measured references may pair on scenario but must use separate seed and batch families. This permits within-scenario extrapolation while holding run, seed, batch, branch and infrastructure families together. Report unseen-configuration generalization separately. The split is only scientifically valid when the inventory encodes actual dependence.

## Identifiability controls

Under the idealized deterministic single-service model with no queueing, network cost, failures or batching, one request takes 10 ms on either backend. One worker can complete at most 100 requests/s. Ten workers can complete at most 1000 requests/s. Non-overlapping low-load observations can have identical black-box features. Worker capacity is not identifiable from those observations alone. Similar client times do not identify queue/service decomposition when only total duration is exposed. An unobserved rare branch probability cannot be estimated from absent branch records. A hidden shared pool may appear only under later load. Five traces do not establish a tail distribution. These synthetic cases test withheld information, not stochastic evidence of equivalence.
