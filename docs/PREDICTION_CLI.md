# Prediction CLI

Use Python 3.12 and `uv sync` from the repository root. With dependencies
cached, run the complete offline example.

```sh
uv run --offline bash examples/prediction_quickstart.sh
```

The [script](../examples/prediction_quickstart.sh) validates invoice ERP,
simulates 0.25 seconds at one agent, calibrates all five cases, demonstrates
black-box B1 abstention, runs gray B4, compares B0–B4, sweeps B3/B4 and verifies
that offline inspection reproduces the JSON. Each run gets a fresh directory.
Set `D` to its printed calibration directory and `R` to any printed prediction
directory for these commands.

```sh
uv run --offline agentloadlab predict list
uv run --offline agentloadlab predict run "$D" --estimator B4 --concurrency 2 --seed 42 --repetitions 3 --duration 0.2
uv run --offline agentloadlab predict compare "$D" --concurrency 2 --regime gray --metadata examples/prediction_limits.json --replay-timing declared --duration 0.2 --repetitions 3 --seed 42 --slo examples/prediction_criteria.json
uv run --offline agentloadlab predict sweep "$D" --arrival-rate-grid 5,10,20 --arrival-mode poisson --estimators B3,B4 --seed 42 --json
uv run --offline agentloadlab predict inspect "$R" --json
```

## Evidence and assumptions

Supply a strict `Features` JSON file or its containing calibration directory.
Only the projected data and criteria reach estimators. Each call receives a
deep copy. Administrative sidecars, configuration and source locations are
excluded. Use `calibrate build --reference-concurrency N` only for a known
constant closed population with exhaustive admissions and complete in-window
follow-up. Omit it for subsamples. A file supplied independently must uphold
that same exposure contract. CLI validation cannot establish provenance.

Black features support explicit additions via `--regime gray --metadata FILE`
(array of DeclaredLimit records) or `--regime white --metadata FILE`
(WhiteModel for simulated sources only). Embedded declarations remain in
their regime. White always requires explicit selection. Example gray limits
are hypothetical operator declarations with one ERP worker, four workers
elsewhere and 10 ms holds. They do not describe measured infrastructure.
No estimator may use the originating configuration for lookup.

| ID | Quantity | Requirements and assumptions |
|---|---|---|
| B0 | Linear forecast | Known reference population and exposure for closed load, no-loss rate for open |
| B1 | Theoretical bound | Declared capacities, response proxy outside white, mean column is observed |
| B2 | Approximate forecast | Independent M/M/c and closed fixed point, service means can overstate fork latency |
| B3 | Replay forecast | Whole paths with historical retries, observed timing by default, optional declared fixed holds |
| B4 | Monte Carlo forecast | Fresh executions, delay-only or declared resources and generated policies |

The verified gray quick start at two agents gave 40, 100 (bound), 26.45,
35 and 35 workflows/s respectively. Values use different mathematical
assumptions and provide no ranking. See [diagnostics](../research/PREDICTOR_DIAGNOSTICS.md).

## Controls and sweeps

Use exactly one positive concurrency (agents) or arrival rate (workflows/s).
Sweeps accept one strictly increasing comma-separated grid of up to 20 points.
Execution limits are one million agents, 10⁹ offers/s, and for B2 at most
100,000 declared workers summed across points. Targets are never clipped to a
pilot limit. B3 and B4 reuse the same root seed at every point for paired
draws within each method. Scheduling can change which draws are used.

Simulation-only settings include `--duration`, `--warm-up`, `--drain`,
`--deadline` and closed `--think-time` in seconds, open `--arrival-mode`
(fixed or poisson), `--admission-limit`, `--seed`, `--max-workflows` and
`--max-events`. B3 takes `--replay-timing observed|declared`. B4 takes
`--model-timing auto|delay|resource` and `--repetitions`. Options require
at least one compatible method and apply only to those methods. Analytical
baselines retain their original steady or reference assumptions, including
B2's own think-time estimate. B3 alone defaults to the observed duration.
With B4 the shared default is one second. Both default to one second drain,
no warm-up, 10,000 offers and 100,000 events per execution. B4 defaults to
five repetitions. The CLI rejects budgets above 20 million total events or
two million offers including repetitions and the B3 run per point. B4's
own [bounds](STOCHASTIC_PREDICTION.md) also apply.

Only successes through the measurement end enter simulated throughput.
Through-drain terminal latencies are milliseconds. Missing values print as
a dash and serialize as null. B4 SD and MCSE are within-model diagnostics.
They exclude parameter and structural uncertainty.

## SLO interpretation

`--slo` takes a complete Criteria record. The example values are illustrative,
with quality and backlog checks disabled. Without criteria the adapter uses
minimal observation requirements for descriptive prediction, discards internal
comparison fields and reports no SLO. B0–B2 cannot determine complete passes.
B3 supplies one realization and B4 supplies modeled exceedance frequencies.
A supported violation above the supplied epsilon gives predicted failure.
Passing requires every required check, eligible windows, uncensored evidence,
enough repetitions and an unreached offer cap. Nonzero quality requirements
and enabled backlog limits prevent a complete pass. No deployment risk is
calibrated here.

Sweeps record first failure and highest predicted pass, preserve non-monotone
and indeterminate grids, and distinguish left censoring, brackets and right
censoring. All-pass means no crossing through the tested range. No interpolation
or safe capacity is reported.

## Output and inspection

`--json` writes one versioned report with request, typed entries, labeled summary,
warnings and crossings. `--detailed` adds those typed diagnostics to human output.
`--output` sets the root, default `runs/prediction`. Request digest and UUID
subdirectories contain an atomic lifecycle `manifest.json`, projected request
metadata in `request.json`, and a self-contained `predictions.json`. The latter
holds the request, estimator versions, bound labels, statuses, timings and
diagnostics. Raw workflows are omitted. Inspection checks digests, identity,
status and accounting without sampling. Retain original features and declarations
separately to reproduce computation. Digests detect accidental damage and
provide no signature against intentional rewriting.

Exit 0 covers success, partial results and scientific abstention, distinguished
by `outcome`. Exit 2 indicates invalid input or damaged artifacts, 3 execution
failure, 4 guard termination. Errors go to stderr. Interrupted or unfinalized
directories cannot be inspected as completed results. Never compare volatile
UUIDs, paths or elapsed times for deterministic replay.

## Opt-in uncertainty

From the repository root run the quick start and use its verified directory.

```sh
verified=$(uv run --offline bash examples/prediction_quickstart.sh | tail -1)
D=$(dirname "${verified#Verified }")/calibration
uv run --offline agentloadlab predict uncertainty "$D" --estimator B1 --concurrency 2 --regime gray --metadata examples/prediction_limits.json --bootstrap-replicates 100 --level 0.90 --seed 42
uv run --offline agentloadlab predict uncertainty "$D" --estimator B4 --concurrency 2 --regime gray --metadata examples/prediction_limits.json --duration 0.1 --bootstrap-replicates 20 --inner-repetitions 3 --seed 42
```

Use `--dry-run` to validate and print the upper execution budget without
creating files. Add `--retain-replicates` for positions and compact summaries,
`--json` for machine output, and use the usual `predict inspect DIRECTORY`.
The default level is 0.90 with 20 outer draws (1–500), five repetitions per
B4 fit (1–100) or one B3 replay. Common limits include the original fit,
1,000 executions, 20 million events and two million offered workflows.
Reduce `--max-events` and `--max-workflows` or counts if needed. The B2
worker budget includes every fit. Existing exit codes apply, with outer
failures and guard stops visible even when other draws succeed.

Use `--method workflow` (default) only under exchangeability. For known
independent groups use `--method cluster --groups map.json` or
`--method hierarchical --groups map.json`. The map requires partition
`calibration`, dataset_digest equal to `config_hash(features.dataset)`
and labels, an array of group ID strings aligned to the original local
workflow positions. Labels are converted to local integer positions before
request persistence. The digest binds order and content. Independence
and split provenance require external verification. See
[statistical assumptions](UNCERTAINTY.md) and the executable
[synthetic example](../examples/uncertainty.py) for map construction.

## Structural sensitivity

Use a verified calibration directory D as above or run the entire local
example with `uv run --offline python examples/structural.py`.

```sh
verified=$(uv run --offline bash examples/prediction_quickstart.sh | tail -1)
D=$(dirname "${verified#Verified }")/calibration
uv run --offline agentloadlab predict sensitivity "$D" --estimator B1 --scenarios examples/scenarios.json --concurrency 2
uv run --offline agentloadlab predict sensitivity "$D" --estimator B4 \
  --scenarios examples/scenarios.json --regime gray --metadata examples/prediction_limits.json \
  --concurrency-grid 2,8,12 --duration 0.2 --repetitions 3 --seed 42 \
  --slo examples/prediction_criteria.json
```

Choose one estimator and one axis. Open workloads use `--arrival-rate`
or `--arrival-rate-grid`. The JSON method selects explicit, ofat or factorial
[designs](STRUCTURAL_UNCERTAINTY.md). Use `--dry-run` to validate without
predicting. Defaults allow 64 scenarios (128 hard maximum), 20 points,
1,000 executions, 20 million events and two million generated workflows
including the baseline. Adjust `--max-scenarios`, `--event-budget` and
per-simulation limits. B2 additionally caps aggregate worker work at 100,000.

Use `--bootstrap-run DIRECTORY` to link a verified uncertainty report with
matching single query, criteria and execution settings. No bootstrap runs
automatically. Use `--json`, `--output` and `predict inspect` as above.
Conditional scenarios can succeed while the original abstains. Partial
results remain readable. Existing execution and guard exit codes apply.

## Evidence report

Run `uv run --offline agentloadlab predict report RUN_DIRECTORY --json`
for versioned evidence and decision qualifications. Omit `--json` for a
terminal summary. Add `--with-bootstrap BOOTSTRAP_DIRECTORY` for a compatible
saved bootstrap run at a primary operating point. See
[compatibility and interpretation](EVIDENCE_AND_DECISION_QUALIFICATION.md).
