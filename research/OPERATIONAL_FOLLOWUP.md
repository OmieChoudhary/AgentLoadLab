# Operational invoice follow-up

**Pre-freeze proposal.** See the [approved freeze](OPERATIONAL_FOLLOWUP_FREEZE.md)
and [completed results](OPERATIONAL_FOLLOWUP_RESULTS.md).

Can frozen B3 and B4 identify the first
tested SLO violation as closed-loop concurrency rises? The [original pilot](PILOT_RESULTS.md)
passed numerical utility and had zero resolved failures. This separate
study supplies additional operating-point evidence. It leaves the
original raw run, seal, scoring and receipt in place.

## Proposed design

Use the three existing invoice configurations and their unchanged digests.
The declared client and backend use the existing HTTP fixture and loops,
independently of the simulator. Use the opt-in closed-loop fixture cap of
32, further bounded by each configuration. The original cap of 10, service
permits, attempt limits, and routing are preserved. The cap was a check
introduced with the bounded local fixture, without evidence of a measured
ten-agent performance ceiling. The opt-in mode provides no guarantee at
32. A development check at that boundary tests measurement viability.
One asyncio loop still hosts both the client and server, which can amplify
host scheduling effects. No OS or VM limit is raised.

Use N=2, 4, 8, 12, 16, 20, 24, 32 fixed before the development checks.
Each topology/load cell gets three fresh independent reference slots.
Use three independent N=1 calibration batches per topology and the
25-workflow B3/B4 controlled arm. B0 uses the exhaustive public exposure.
The runner retains nested calibration projections and source selection
records. Only B0, controlled B3 and controlled B4 are requested for scoring.
The declarations, branch projection and predictor settings follow the
original freeze. B4 uses ten repetitions. Comparison of B3 and B4 is
descriptive, with B4 the registered operational decision arm.

The protocol JSON has an independent version and seed root. Slots are
randomized within each repetition block, calibration and prediction
validation precede a new seal, and references and registered audits follow
serially. The development namespace and original experiment are disjoint
from this schedule. The approved benchmark must bind these definitions,
the exact analysis revision, the topology and declaration identities,
and the schedule. New measurement evidence permits revisiting shared
grid points while keeping their original results separate.

## Measurement and decision rules

Preserve five seconds cold, up to one second drain, one-second attempt
deadline, the 12-second guard and closed population with no think time.
Normalize from the public workflow and request records. A reference
window requires complete eligibility and at least 50 terminals. Admission
rejections and workflow failures retain their own denominators. Attempt
timeout rate is diagnostic. Retain valid slots with loop lag above 50 ms.
Record dual-clock readings around each fixture subprocess. Require both
elapsed clocks to be positive, each within 12 s, and absolute disagreement
at most 100 ms. This is a clock-coherence bound with headroom for endpoint
sampling, unrelated to the business latency target. Discontinuous slots
remain in the ledger as invalid and receive no replacement. The elapsed
collection guard charges the larger recorded span where available.
Two endpoint clocks can detect a disagreement without attributing its
origin or revealing all within-slot disturbances.

The SLO is P95 ≤250 ms, observed workflow failures ≤1%, zero admission
rejection. B6 requires unanimous decisions from three eligible runs.
B3 uses its single eligible replay per batch. B4 needs ten eligible
realizations and at most 10% joint any-criterion exceedance. Keep marginal
rates as diagnostics. Emit one prediction verdict per topology/load when
all three calibration batches agree. Report observed and predicted first
tested failure, preceding tested pass, brackets, left and right censoring,
unknowns and non-monotonic grids. Compare first failing points on resolved
grids. An unknown or non-monotonic grid cannot establish a crossing match.
Report pointwise false-safe (predicted pass and resolved reference fail)
and false-alarm (predicted fail and resolved reference pass), with known
reference and predicted-pass denominators. Preserve cells categorised
unknown and all individual repetitions.

The original operational acceptance requirements apply to the new
B4 cells: ≥6 resolved reference passes and ≥6 resolved failures, ≥6
evaluable predicted-pass cells, ≥80% decision coverage and zero false-safe
cells. Preserve the eligibility requirement of four resolved reference
points per topology and separately report clock issues and integrity.
Insufficient decision support leaves an inconclusive outcome. Report
B3 under identical decision accounting as a comparator. Leave the
original numerical utility verdict untouched. A follow-up that satisfies
the operational and measurement gates supplies the missing evidence for
a broader-workload decision under the original roadmap.

## Boundaries and commands

The proposed maximum is 72 scored references, nine calibrations, eight
audits and 216 prediction queries. There are 72 B3 replays and at most
720 B4 realizations. At the existing five-second duration, one-second
drain and one-second setup allowance the fixture reservation is 623 s.
The guard remains 900 s. The existing 8 MB fixture, 0.2 MB prediction
and 50 MB report reservations total 805.2 MB, below 1 GB compressed.
The virtual ceilings are 23.76 million events and 1.188 million offers.
Nine calibration collections, 72 references and eight audits consume
89 distinct fixture slots. The local gate prevents over-budget dispatch.
Run loopback only, serially, with no paid or external services. On
interruption or invalid data preserve artifacts and the registered
resolution rules. No replacement or tuning is authorized.

```sh
uv run --offline python -m agentloadlab.pilot_run manifest \
  --protocol research/operational_followup.json
uv run --offline python -m agentloadlab.pilot_run inspect \
  --protocol research/operational_followup.json \
  --root runs/operational-followup-development
```

Formal collection requires explicit approval and an exact freeze receipt.
The approval binds design, measurement, information, SLO, acceptance
and operations as defined here and in the machine-readable protocol.

## Evidence review and development verification

The original offline inspection reproduced the archived findings. The
original prediction seal SHA-256 remains
`7868b00853da81ac0afdbabfa1e5dea0556c304505c8fa4707802d1652a850bd`.
The original findings file SHA-256 remains
`a14d29587c2508d637880c0bfe45178cc17903870f36dfdc441f5703c87db175`.

### Black-box B4

Each table row counts 15 queries, from three nested samples queried at
five operating points. Graph eligibility is decided on the calibration
sample, so these counts are not 15 independent graph tests.

| Topology | Workflows | Incomplete path | Inconsistent dependencies | Predicted |
|---|---:|---:|---:|---:|
| ERP | 5 | 0 | 10 | 5 |
| ERP | 10 | 5 | 10 | 0 |
| ERP | 25 | 10 | 5 | 0 |
| Inference | 5 | 10 | 5 | 0 |
| Inference | 10 | 10 | 5 | 0 |
| Inference | 25 | 5 | 10 | 0 |
| Shared API | 5 | 5 | 5 | 5 |
| Shared API | 10 | 10 | 5 | 0 |
| Shared API | 25 | 10 | 5 | 0 |
| **Total** | | **65** | **60** | **10** |

The public fixture records one predecessor per attempt and emits no
explicit branch decisions. When the optional receipt call appears, the
observed main API predecessor can change. The black-box fitter requires a
consistent operation set and predecessor set after explicit skips. It
can encounter either mismatch first, depending on sample order. The
two five-workflow successes (ERP and shared batch 3) each covered only
one route. At ten workflows the same nested samples contained both
routes (6/4 and 9/1 split). All nine size-25 datasets contained both.
More observations exposed incompatibility with the restricted fitted
graph instead of identifying the unobserved conditional dependencies.
This is an observability limitation and a deliberate abstention rather
than a solver failure. It does not justify inferring multiple parents
or an unobserved branch from timestamps.

### Timing audit

The original run had 11 >50 ms lag flags: three calibration slots,
seven reference repetitions across five cells, and one audit. Nine slots
had UTC durations over 12 s (three calibration and six reference).
All nine also exceeded the lag review threshold. They spanned 370–5,160
calendar seconds, versus about 5.2–6.0 s according to the monotonic slot
clock. The archived sampling cannot distinguish clock adjustment, host
suspension or another host disturbance. Loop-lag flags measure observed
scheduler delay and do not independently measure UTC drift. Shared API at
N=10 flagged all three repetitions, which returned two failures and one
pass. Host effects may contribute to their P95 spread. These data cannot
attribute the spread or the throughput bias causally to scheduling lag.

An exploratory complete-cell sensitivity omits batches whose calibration
flagged and cells with any flagged reference repetition, retaining 17
matched pairs across the three topologies. On this different subset, B0,
controlled B3 and controlled B4 macro MAEs were 36.25, 11.98 and 12.90
workflows/s. B3 and B4 P95 MAEs were 20.63 and 21.78 ms. The ordering
persisted on the subset, but its coverage and load mix changed. The
registered 45-pair results retain every valid measurement and determine
the original verdict.

### Extended fixture development check

Used one N=1 calibration and one N=32 development slot per topology, all
with separate development seeds. These are feasibility measurements, with
formal prediction accuracy and SLO contrast pending approval.

| Topology | Distinct agents at N=32 | Terminal workflows | Backend visits with terminal records | Drain s | Max loop lag ms |
|---|---:|---:|---:|---:|---:|
| ERP | 32 | 485 | 3,645 | 0.350 | 8.81 |
| Inference | 32 | 489 | 3,658 | 0.355 | 5.94 |
| Shared API | 32 | 330 | 2,484 | 0.501 | 1.55 |

All six fixture subprocesses completed and all dual-clock guards passed.
Absolute clock disagreement was at most 0.020 ms. There were zero
unresolved workflows or spills past cutoff at N=32. Client slot wait
peaks were 3.03–3.67 ms, with the existing request limit. The fixture
listener binds only on loopback and closes the listener and joins outstanding
handlers. The subprocesses exited. These checks support measurable bounded
closed-loop execution on this host. They do not isolate client/server CPU
competition. Fixture time was 32.90 s, nine forecast queries with 30 B4
realizations took 3.39 s, and artifacts occupied 9.25 MB raw or 1.02 MB
compressed before final report metadata. Independent offline inspection
reproduced the cohort ledger and sealed predictions. Extrapolating this
rehearsal gives roughly 8–9 minutes of fixture time and 1–2 minutes of
prediction work, with considerable host and scheduling variation. Use
the registered budget guards.
