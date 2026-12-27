"""Qualify verified predictions without loading estimator inputs or reference data."""

from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from .config import config_hash
from .estimators.stochastic import Options
from .evaluation import Criteria, Load, Origin, Prediction, Regime
from .monte_carlo import Variation
from .prediction_runs import Entry, Report, Request, inspect
from .scenarios import Design, Evidence, Number
from .schemas import Contract
from .structural import Point, quantities
from .uncertainty import Bootstrap, Metric


class BootstrapEvidence(Contract):
    settings: Bootstrap
    groups: int | None
    requested: int
    abstentions: int
    abstention_fraction: float
    failures: int
    guards: int
    metrics: dict[str, Metric]
    valid_fractions: dict[str, float]
    mean_inner_mcse: float | None
    mean_inner_sd: float | None
    warnings: tuple[str, ...]
    reasons: dict[str, int]


class SimulationEvidence(Contract):
    requested: int
    completed: int
    failed: int
    variation: dict[str, Variation | None]


class ScenarioEvidence(Contract):
    identity: str
    overrides: dict[str, Number]
    regime: Regime
    status: str
    execution: str
    reasons: tuple[str, ...]
    assumptions: tuple[str, ...]
    validity_limits: tuple[str, ...]
    values: dict[str, float]
    simulation: Options | None
    monte_carlo: SimulationEvidence | None
    unavailable_slo_metrics: tuple[str, ...]


class Assessment(Contract):
    prediction: Prediction
    throughput_kind: Literal["bound", "forecast"]
    execution: str
    error: str | None
    slo: str
    unavailable_slo_metrics: tuple[str, ...]
    bootstrap: BootstrapEvidence | None
    monte_carlo: SimulationEvidence | None
    structural: Point | None
    scenarios: tuple[ScenarioEvidence, ...]
    qualifications: tuple[str, ...]
    measurements: tuple[str, ...]


class GridEvidence(Contract):
    estimator: str
    basis: Literal["baseline", "finite_scenarios"]
    state: str
    passing: tuple[Load, ...]
    failing: tuple[Load, ...]
    unknown: tuple[Load, ...]
    highest_passing: Load | None
    first_failure: Load | None
    bracket: tuple[Load, Load] | None


class EvidenceReport(Contract):
    artifact_digests: tuple[str, ...]
    calibration_digest: str
    origin: Origin
    source_workflows: int
    distinct_sources: int
    censored_sources: int
    original_regime: Regime
    baseline_regime: Regime
    declarations: tuple[str, ...]
    reference_concurrency: float | None
    observation_window_ns: int
    cutoff_ns: int
    simulation: Options | None
    replay_timing: str
    seed_scheme: str
    criteria: Criteria | None
    design: Design | None
    assessments: tuple[Assessment, ...]
    grids: tuple[GridEvidence, ...]
    empirical_discrepancy: None = None
    empirical_predictive_coverage: None = None
    sustainable_capacity: None = None
    deployment_recommendation: None = None

    @property
    def exit_code(self) -> int:
        codes = {a.execution for a in self.assessments}
        codes.update(s.execution for a in self.assessments for s in a.scenarios)
        if "execution_failure" in codes or any(
            a.bootstrap and a.bootstrap.failures for a in self.assessments
        ):
            return 3
        if "guard_termination" in codes or any(
            a.bootstrap and a.bootstrap.guards for a in self.assessments
        ):
            return 4
        return 0


def axis(target: Load) -> float:
    return target.concurrency or target.arrival_rate_per_s or 0


def grid(
    estimator: str, rows: list[tuple[Load, str]], *, structural: bool = False
) -> GridEvidence:
    passing = tuple(t for t, s in rows if s == "predicted_pass")
    failing = tuple(t for t, s in rows if s == "predicted_failure")
    unknown = tuple(
        t for t, s in rows if s not in ("predicted_pass", "predicted_failure")
    )
    highest = max(passing, key=axis, default=None)
    first = min(failing, key=axis, default=None)
    observed_inversion = (
        highest is not None and first is not None and axis(highest) > axis(first)
    )
    state = (
        "non_monotonic"
        if observed_inversion
        else "indeterminate"
        if unknown or not rows
        else "right_censored"
        if not failing
        else "left_censored"
        if not passing
        else "bracketed"
    )
    bracket = (
        (highest, first)
        if state == "bracketed" and highest is not None and first is not None
        else None
    )
    return GridEvidence(
        estimator=estimator,
        basis="finite_scenarios" if structural else "baseline",
        state=state,
        passing=passing,
        failing=failing,
        unknown=unknown,
        highest_passing=highest,
        first_failure=first,
        bracket=bracket,
    )


def execution(entry: Entry) -> str:
    if entry.error or entry.prediction.status == "failed" and not entry.guarded:
        return "execution_failure"
    if entry.guarded:
        return "guard_termination"
    return entry.prediction.status


def simulation(entry: Entry) -> SimulationEvidence | None:
    mc = entry.prediction.monte_carlo
    return (
        SimulationEvidence(
            requested=mc.requested,
            completed=mc.completed,
            failed=mc.failed,
            variation=mc.variation,
        )
        if mc
        else None
    )


def missing_slos(entry: Entry, req: Request) -> tuple[str, ...]:
    c = req.criteria
    if c is None:
        return ()
    p = entry.prediction
    percentile = int(c.slo.latency_percentile * 100)
    names = {
        "workflow.latency_ms": "p" + str(percentile) + "_ms",
        "workflow.failure_rate": "failure_rate",
        "workflow.timeout_rate": "timeout_rate",
        "admission.rejection_rate": "rejection_rate",
    }
    for slo in c.service_slos:
        key = f"service.{slo.service}.p{slo.percentile}"
        names[key + "_ms"] = key
    replay = {x.metric: x.observed for x in p.replay.comparisons} if p.replay else {}
    mc = p.monte_carlo.violation_frequency if p.monte_carlo else {}
    missing = [
        key
        for key, name in names.items()
        if replay.get(key) is None and mc.get(name) is None
    ]
    if c.slo.quality_floor:
        missing.append("quality")
    if c.max_backlog_growth_per_s is not None:
        missing.append("backlog_growth")
    return tuple(missing)


def bootstrap_evidence(entry: Entry, request: Request) -> BootstrapEvidence | None:
    u = entry.sensitivity
    cfg = request.uncertainty
    if not u or not cfg:
        return None
    return BootstrapEvidence(
        settings=cfg,
        groups=len(u.group_sizes) or None,
        requested=u.requested,
        abstentions=u.abstentions,
        abstention_fraction=u.abstention_rate,
        failures=u.failures,
        guards=u.guards,
        metrics=u.metrics,
        valid_fractions={
            key: metric.valid / u.requested for key, metric in u.metrics.items()
        },
        mean_inner_mcse=u.mean_inner_mcse,
        mean_inner_sd=u.mean_inner_sd,
        warnings=u.warnings,
        reasons=u.reasons,
    )


def qualify(
    entry: Entry,
    req: Request,
    bootstrap: BootstrapEvidence | None,
    linked: Evidence | None,
    point: Point | None,
    scenarios: tuple[ScenarioEvidence, ...],
) -> Assessment:
    p = entry.prediction
    status = execution(entry)
    flags = ["conditional_prediction" if status == "predicted" else status]
    measurements = []
    reasons = " ".join(
        (
            *p.reasons,
            *(r for s in scenarios for r in s.reasons),
            *(bootstrap.reasons if bootstrap else ()),
        )
    ).lower()
    for needles, advice in (
        (
            ("worker", "capacity_not_identified"),
            "Obtain the explicit worker or effective connection capacity for each affected service.",
        ),
        (
            ("holding", "intrinsic", "capacity_not_identified"),
            "Measure intrinsic service holding time separately from waiting.",
        ),
        (("shared", "pool"), "Check shared pool membership and permit limits."),
        (
            ("branch", "operation_evidence", "dependenc"),
            "Collect branch-specific observations with complete operation dependencies.",
        ),
        (("retry",), "Record retry policy and outcome-specific attempt histories."),
        (
            ("exposure", "reference"),
            "Establish the observed concurrency and exhaustive reference exposure.",
        ),
        (
            ("censor", "insufficient"),
            "Collect additional complete workflows through the registered cutoff.",
        ),
    ):
        if any(needle in reasons for needle in needles):
            measurements.append(advice)
    missing = missing_slos(entry, req)
    slo = entry.verdict(req)
    if slo == "predicted_pass" and missing:
        slo = "insufficient"
    if missing or any(s.unavailable_slo_metrics for s in scenarios):
        flags.append("incomplete_slo_evidence")
        measurements.append(
            "Observe the missing SLO metrics at eligible operating points."
        )
    if req.criteria is None:
        flags.append("slo_criteria_unspecified")
    if bootstrap:
        metric_values = tuple(bootstrap.metrics.values())
        degenerate = any(m.status == "degenerate" for m in metric_values)
        incomplete = (
            any(0 < m.valid < bootstrap.requested for m in metric_values)
            or bootstrap.abstentions + bootstrap.guards + bootstrap.failures > 0
        )
        if not any(m.valid for m in metric_values):
            flags.append("no_valid_bootstrap_estimates")
        groups = bootstrap.groups
    else:
        degenerate = bool(linked and linked.degenerate)
        incomplete = bool(linked and linked.valid_fraction < 1)
        groups = linked.groups if linked else None
    if degenerate:
        flags.append("degenerate_bootstrap_range")
    if incomplete:
        flags.append("incomplete_bootstrap_support")
    if (bootstrap or linked) and (groups is None or groups < 2):
        flags.append("independent_group_support_unestablished")
        measurements.append(
            "Collect independent calibration groups to assess between-group variation."
        )
    if point:
        if point.abstentions or point.guards or point.failures or point.slo.unknown:
            flags.append("incomplete_scenario_evidence")
        if point.slo.passes and point.slo.failures:
            flags.append("mixed_structural_outcomes")
        throughput = (
            "bound_per_s" if entry.throughput_kind == "bound" else "throughput_per_s"
        )
        keys = sorted(point.responses, key=lambda key: (key != throughput, key))
        for key in keys:
            result = point.responses[key]
            if result.interaction:
                names = ", ".join(result.fixing)
                measurements.append(
                    f"Observe {names} jointly for {key}. The tested interaction was {result.interaction:.6g}."
                )
            for name, fix in result.fixing.items():
                if result.scenarios.width:
                    measurements.append(
                        f"Fixing {name} leaves worst-case {key} width {fix.worst:.6g} (observed reduction {fix.reduction:.6g})."
                    )
    return Assessment(
        prediction=p,
        throughput_kind=entry.throughput_kind,
        execution=status,
        error=entry.error,
        slo=slo,
        unavailable_slo_metrics=missing,
        bootstrap=bootstrap,
        monte_carlo=simulation(entry),
        structural=point,
        scenarios=scenarios,
        qualifications=tuple(flags),
        measurements=tuple(dict.fromkeys(measurements)),
    )


def compatibility(base: Request, other: Request) -> None:
    fields = (
        "features_digest",
        "origin",
        "regime",
        "source_regime",
        "sources",
        "censored",
        "reference_concurrency",
        "window_ns",
        "cutoff_ns",
        "declarations",
        "criteria",
        "simulation",
        "replay_timing",
        "seed_scheme",
        "holds",
    )
    for name in fields:
        if getattr(base, name) != getattr(other, name):
            raise ValueError(f"incompatible evidence field {name}")


def assemble(primary: Report, supplements: Iterable[Report] = ()) -> EvidenceReport:
    req = primary.request
    entries = {
        (e.prediction.estimator, e.prediction.target): e for e in primary.entries
    }
    bootstraps = {k: bootstrap_evidence(e, req) for k, e in entries.items()}
    digests = [config_hash(primary)]
    for report in supplements:
        compatibility(req, report.request)
        if not report.request.uncertainty:
            raise ValueError("supplements must be bootstrap artifacts")
        digest = config_hash(report)
        if digest in digests:
            raise ValueError("duplicate evidence artifact")
        for e in report.entries:
            key = e.prediction.estimator, e.prediction.target
            baseline = entries.get(key)
            if (
                baseline is None
                or baseline.prediction != e.prediction
                or baseline.throughput_kind != e.throughput_kind
            ):
                raise ValueError(
                    "incompatible estimator, operating point or baseline prediction"
                )
            linked = req.design.evidence if req.design else None
            if bootstraps[key] or linked and linked.digest != digest:
                raise ValueError("duplicate or conflicting bootstrap evidence")
            bootstraps[key] = bootstrap_evidence(e, report.request)
        digests.append(digest)
    evaluations = []
    design = req.design
    structure = primary.structural
    for index, (key, e) in enumerate(entries.items()):
        point = structure.points[index] if structure else None
        scenarios = []
        if point and structure:
            for number, report in enumerate(primary.scenarios):
                identity = f"s{number:03}"
                child = report.entries[index]
                p = child.prediction
                scenarios.append(
                    ScenarioEvidence(
                        identity=identity,
                        overrides=structure.assignments[identity],
                        regime=p.regime,
                        status=p.status,
                        execution=execution(child),
                        reasons=p.reasons,
                        assumptions=p.assumptions,
                        validity_limits=p.validity_limits,
                        values=quantities(child),
                        simulation=report.request.simulation,
                        monte_carlo=simulation(child),
                        unavailable_slo_metrics=missing_slos(child, report.request),
                    )
                )
        evaluations.append(
            qualify(
                e,
                req,
                bootstraps[key],
                design.evidence if design else None,
                point,
                tuple(scenarios),
            )
        )
    grids = [
        grid(
            m,
            [
                (a.prediction.target, a.slo)
                for a in evaluations
                if a.prediction.estimator == m
            ],
        )
        for m in req.methods
    ]
    if structure:
        rows = []
        for a in evaluations:
            assert a.structural
            s = a.structural.slo
            unresolved = any(x.unavailable_slo_metrics for x in a.scenarios)
            verdict = (
                "predicted_pass"
                if s.state == "all_pass" and not unresolved
                else "predicted_failure"
                if s.failures and not s.unknown
                else "unknown"
            )
            rows.append((a.prediction.target, verdict))
        grids.append(grid(req.methods[0], rows, structural=True))
    return EvidenceReport(
        artifact_digests=tuple(sorted(digests)),
        calibration_digest=req.features_digest,
        origin=req.origin,
        source_workflows=req.sources,
        distinct_sources=req.sources,
        censored_sources=req.censored,
        original_regime=(design.original_regime if design else None)
        or req.source_regime
        or req.regime,
        baseline_regime=req.regime,
        declarations=req.declarations,
        reference_concurrency=req.reference_concurrency,
        observation_window_ns=req.window_ns,
        cutoff_ns=req.cutoff_ns,
        simulation=req.simulation,
        replay_timing=req.replay_timing,
        seed_scheme=req.seed_scheme,
        criteria=req.criteria,
        design=design,
        assessments=tuple(evaluations),
        grids=tuple(grids),
    )


def read(primary: Path, supplements: list[Path]) -> EvidenceReport:
    if len(supplements) > 100:
        raise ValueError("at most 100 bootstrap supplements")
    return assemble(inspect(primary), (inspect(path) for path in supplements))


def display(report: EvidenceReport) -> str:
    lines = [
        f"{report.origin} evidence | {report.source_workflows} source workflows | {report.original_regime} original | {report.baseline_regime} baseline"
    ]
    linked = report.design.evidence if report.design else None
    if report.declarations:
        lines.append("Declarations | " + ", ".join(report.declarations))
    if report.design:
        lines.append(
            f"Hypothetical {report.design.space.method} | {report.design.space.count} alternatives"
        )
        lines.extend(
            f"  {f.target}.{f.kind} | {f.levels} {f.unit} | {f.assumption}"
            for f in report.design.space.factors
        )
    if linked:
        lines.append(
            f"Linked bootstrap [{linked.lower}, {linked.upper}] | {linked.valid_fraction:.0%} valid | {linked.abstention_fraction:.0%} abstained"
        )
    for a in report.assessments:
        p = a.prediction
        target = (
            f"N={p.target.concurrency}"
            if p.target.concurrency is not None
            else f"arrival rate={p.target.arrival_rate_per_s:g}/s"
        )
        throughput = (
            f"{p.throughput_per_s:g} workflows/s"
            if p.throughput_per_s is not None
            else "unavailable"
        )
        lines.append(
            f"{p.estimator} {target} | {a.throughput_kind} {throughput} | {a.execution} | SLO {a.slo}"
        )
        lines.extend(f"  Assumption | {x}" for x in p.assumptions)
        if p.reasons:
            lines.append("  Reasons | " + ", ".join(p.reasons))
        if a.unavailable_slo_metrics:
            lines.append(
                "  Missing SLO metrics | " + ", ".join(a.unavailable_slo_metrics)
            )
        if a.bootstrap:
            u = a.bootstrap
            m = u.metrics.get(
                "bound_per_s" if a.throughput_kind == "bound" else "throughput_per_s"
            )
            if m:
                lines.append(
                    f"  Bootstrap [{m.lower}, {m.upper}] | {m.valid}/{u.requested} valid | {u.abstentions}/{u.requested} abstained"
                )
        if a.monte_carlo and (v := a.monte_carlo.variation.get("throughput_per_s")):
            lines.append(f"  Simulation throughput SD {v.sd} | MCSE {v.mcse}")
        if a.structural:
            a_range = a.structural.responses[
                "bound_per_s" if a.throughput_kind == "bound" else "throughput_per_s"
            ].scenarios
            s = a.structural.slo
            regimes = ", ".join(sorted({case.regime for case in a.scenarios}))
            lines.append(f"  Conditional regimes | {regimes}")
            lines.append(
                f"  Scenario range [{a_range.low}, {a_range.high}] | {a_range.valid}/{a_range.requested} supported | {s.passes} pass, {s.failures} fail, {s.unknown} unknown"
            )
        lines.extend(f"  {x}" for x in a.qualifications)
        lines.extend(f"  Measure | {x}" for x in a.measurements[:4])
        if len(a.measurements) > 4:
            lines.append("  Additional metric-level observations available in JSON.")
    lines.extend(
        f"{g.estimator} {g.basis} grid | {g.state} | highest tested pass {axis(g.highest_passing) if g.highest_passing else 'unavailable'}"
        for g in report.grids
    )
    lines.append(
        "Empirical predictive coverage, model discrepancy and deployment recommendation unavailable."
    )
    return "\n".join(lines)
