# Invoice pilot execution and approval record

The [6D draft](PILOT_PREREGISTRATION.md) is amended before freeze. Design A,
the three topology digests, the fixture cap, nine calibration batches, 45
scored references, five audits, 1,125 requested queries and resource ceilings
are retained. The current protocol has draft status and the original
predictor/fixture revision as its audited base.

* The operational B4 statistic is the fraction of ten eligible realizations
  with **any** required violation. It must be at most 10%. Marginal
  exceedances are kept by criterion. One latency failure and one separate
  workflow failure produce 20% joint exceedance. Missing/censored windows
  yield unknown. B3 uses its eligible single replay and the same limits.
* Reference SLO scoring requires the complete five-second measurement,
  50 terminals and no unresolved workflows. Three eligible B6 repetitions
  must agree. The draft failure lower bound remains useful as a diagnostic.
  Unresolved B6 cells remain unknown throughout decision scoring. B4 gray
  size-25 cell verdicts require agreement across all three batches. Reuse
  the same 15 reference cells for all paired comparisons.
* Extrapolate B0 from exhaustive public successful completions at N=1:
  count successes at or before measurement stop and divide by five seconds,
  then scale by target population. Sample sizes have zero effect on this
  calculation. Preserve zero observed successes and missing exposures.
* Controlled declarations copy worker counts, nominal holding times and the
  task graph and retry settings from the exact registered configurations.
  They exclude runtime diagnostics, true failure and branch probabilities,
  queue metadata and pool capacities. Graph node names are mapped to the
  fixture public operation indices. In this arm a receipt attempt following
  a successful document call or a successful terminal path without the
  receipt visit provides branch evidence. The projection leaves other
  decisions and incomplete paths unresolved. Black projections use the
  measured public attempt and workflow schema directly.
* Existing predictor inputs share a minimum between calibration and window
  support. The pilot calls predictors with one source as that minimum,
  then independently applies the registered 50-terminal rule to replay and
  realization records. The workflow failure denominator is admitted
  workflows. The attempt timeout diagnostic uses public attempt offers
  through cutoff. Neither B4 nor B3 use it as a workflow SLO criterion.
  B1 remains a response-proxy diagnostic where its existing formula
  cannot use intrinsic holds. The adapters leave the numerical formulas
  unchanged.
* The canonical protocol version changes before freeze, moving the
  addressable formal and rehearsal seed roots to the new version domain.
  The rehearsal additionally uses the development namespace and one
  calibration N=1 and reference N=8 slot per topology. Its measurements
  stay outside the primary evidence and gate denominators.
* At scored reference cells three valid runs are needed for numerical
  medians. Model and empirical tail comparisons require complete supported
  cohorts. Inadequate operational diversity remains inconclusive even
  when numerical scoring is possible. Inadmissible, failed and guard
  outputs are retained with reason codes.

## Commands and artifacts

```sh
uv run --offline python -m agentloadlab.pilot_run rehearse --root runs/pilot-development
uv run --offline python -m agentloadlab.pilot_run inspect --root runs/pilot-development
uv run --offline python -m agentloadlab.pilot_run manifest > runs/pilot-benchmark.json
```

The runner confines network traffic to the existing loopback fixture.
Each planned slot uses a bounded subprocess and fresh listener. A started
slot consumes its identity even after interruption. On resumption a missing
terminal record is marked interrupted. Slot evidence, normalizations,
projected features, selection sidecars, predictions, seal, figures and
ledgers stay in the experiment root. Preserve the host/runtime, source
revision and fixture/metadata/protocol digests with those artifacts.
Approvals and freeze receipts belong with the registered benchmark.

After explicit scientific approval, record a receipt with the exact
protocol digest, audited base revision, clean analysis revision, approved
benchmark digest, approval record and all six gates. Formal execution
requires this receipt and matches it against the complete planned
schedule, evidence definitions and allowlisted declarations. The runner
validates all pre-reference prediction records and writes their seal before
opening the reference or audit phase. On resumption it checks the seal
again. Inspection rescores fixed artifacts offline. It reads no network
services and dispatches no estimators. Artifacts remain within the trusted
local filesystem boundary. A person who can rewrite the whole directory
can also rewrite a local seal, so archive the seal digest independently
before B6 collection.

```sh
uv run --offline python -m agentloadlab.pilot_run formal \
  --root runs/pilot-formal --receipt runs/approved-freeze.json
uv run --offline python -m agentloadlab.pilot_run inspect --root runs/pilot-formal
```

Assess engineering and experimental integrity and explicitly approve any
CONDITIONAL GO after the registered results. Missing groups, shared host
effects, measurement uncertainty beyond the sampled topology cells,
unobserved branch outcomes and predictor structural differences constrain
the inference. Keep cross-topology and case-level tables disaggregated.
