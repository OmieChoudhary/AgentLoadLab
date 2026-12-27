"""Isolated prediction execution and offline, digest-checked readback."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Literal, Self

from pydantic import (
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveInt,
    model_validator,
)

from .config import config_hash
from .estimators import METHODS, run
from .estimators.demand import estimate as demand_estimate
from .estimators.observations import extract
from .estimators.queueing import estimate as queue_estimate
from .estimators.replay import estimate as b3
from .estimators.stochastic import Options
from .estimators.stochastic import estimate as b4
from .evaluation import (
    Criteria,
    EstimatorInput,
    Features,
    Load,
    Origin,
    Prediction,
    Regime,
)
from .manifests import RunManifest, create_record, transition, write_record
from .scenarios import Design, apply
from .schemas import Contract, Id, SLODefinition
from .structural import Findings, findings
from .uncertainty import Bootstrap, Plan, Sensitivity, bootstrap

# Existing estimators require a Criteria object even for descriptive queries.
# Never publish or evaluate these neutral adapter values as experimental SLOs.
DESCRIPTIVE = Criteria(
    slo=SLODefinition(latency_limit_ms=1, error_rate_limit=1, quality_floor=0),
    timeout_limit=1,
    admission_rejection_limit=1,
    violation_probability=1,
    min_window_ns=1,
    min_completed=1,
    min_repetitions=1,
    max_backlog_growth_per_s=None,
)


class Request(Contract):
    action: Literal["run", "compare", "sweep", "uncertainty"]
    methods: tuple[Id, ...]
    targets: tuple[Load, ...]
    features_digest: Id
    origin: Origin
    regime: Regime
    sources: PositiveInt
    censored: NonNegativeInt
    reference_concurrency: NonNegativeFloat | None
    window_ns: PositiveInt
    cutoff_ns: NonNegativeInt
    declarations: tuple[str, ...]
    criteria: Criteria | None
    simulation: Options | None
    replay_timing: Literal["observed", "declared"]
    seed_scheme: Literal["agentloadlab.v1.paired"] = "agentloadlab.v1.paired"
    source_regime: Literal["black"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    design: Design | None = Field(default=None, exclude_if=lambda v: v is None)
    holds: tuple[str, ...] = Field(default=(), exclude_if=lambda v: not v)

    def scenario_plan(self) -> dict[str, int]:
        s = self.simulation
        if not self.design:
            raise ValueError("missing design")
        return self.design.plan(
            len(self.targets),
            s.repetitions if s else 1,
            s.max_events if s else 0,
            s.max_workflows if s else 0,
        )

    uncertainty: Bootstrap | None = Field(default=None, exclude_if=lambda v: v is None)

    @property
    def root_seed(self) -> int:
        return (
            self.uncertainty.seed
            if self.uncertainty
            else self.simulation.seed
            if self.simulation
            else 0
        )

    def plan(self) -> Plan:
        if not self.uncertainty:
            raise ValueError("missing bootstrap settings")
        s = self.simulation
        return self.uncertainty.plan(
            self.sources,
            s.repetitions if s else 1,
            s.max_events if s else 0,
            s.max_workflows if s else 0,
        )

    @model_validator(mode="after")
    def bounds(self) -> Self:
        if self.source_regime and self.regime == "black":
            raise ValueError("source regime override requires explicit metadata")
        if self.design:
            if self.action != "sweep" or len(self.methods) != 1 or self.holds:
                raise ValueError("expected one scenario sweep")
            self.scenario_plan()
        if bool(self.uncertainty) != (self.action == "uncertainty"):
            raise ValueError("inconsistent uncertainty settings")
        if self.uncertainty:
            self.plan()
            if self.simulation and (
                self.simulation.seed != self.root_seed
                or "B4" not in self.methods
                and self.simulation.repetitions != 1
            ):
                raise ValueError("inconsistent nested settings")
        if (
            not self.methods
            or set(self.methods) - METHODS.keys()
            or len(set(self.methods)) != len(self.methods)
            or self.action in ("run", "uncertainty")
            and len(self.methods) != 1
        ):
            raise ValueError("select distinct registered estimators B0 through B4")
        if (
            not 1 <= len(self.targets) <= 20
            or self.action != "sweep"
            and len(self.targets) != 1
        ):
            raise ValueError("use 1 to 20 points for a sweep or one target")
        closed = self.targets[0].concurrency is not None
        axis = [t.concurrency or t.arrival_rate_per_s or 0 for t in self.targets]
        if (
            any((t.concurrency is not None) != closed for t in self.targets)
            or axis != sorted(set(axis))
            or max(axis) > (1_000_000 if closed else 1e9)
        ):
            raise ValueError(
                "use distinct increasing positive targets on one axis within execution limits"
            )
        s = self.simulation
        if bool(s) != any(METHODS[m].options for m in self.methods):
            raise ValueError("inconsistent simulation options")
        if s:
            if closed and s.arrivals != "fixed" or not closed and s.think_ns:
                raise ValueError("incompatible arrival process or think time")
            runs = len(self.targets) * (
                int("B3" in self.methods)
                + (s.repetitions if "B4" in self.methods else 0)
            )
            if runs * s.max_events > 20_000_000 or runs * s.max_workflows > 2_000_000:
                raise ValueError(
                    "sweep budget exceeded, reduce points, repetitions, max-events or max-workflows"
                )
        return self


class Entry(Contract):
    throughput_kind: Literal["bound", "forecast"]
    prediction: Prediction
    seconds: NonNegativeFloat
    error: str | None = None

    sensitivity: Sensitivity | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @property
    def guarded(self) -> bool:
        p = self.prediction
        return not self.error and bool(
            p.status == "failed"
            or p.replay
            and p.status == "abstained"
            and p.reasons != ("unobserved_backend_rejection",)
        )

    def verdict(self, req: Request) -> str:
        c = req.criteria
        p = self.prediction
        if not c:
            return "no_slo"
        if p.status != "predicted":
            return "insufficient"
        if req.simulation:
            limit = req.simulation.max_workflows
            if (
                p.replay
                and p.replay.offered >= limit
                or p.monte_carlo
                and any(r.counts["offered"] >= limit for r in p.monte_carlo.repetitions)
            ):
                return "insufficient"
        if p.replay:
            if c.min_repetitions > 1:
                return "insufficient"
            expected = {
                "workflow.latency_ms",
                "workflow.failure_rate",
                "workflow.timeout_rate",
                "admission.rejection_rate",
            }
            expected.update(
                f"service.{s.service}.p{s.percentile}_ms" for s in c.service_slos
            )
            if {x.metric for x in p.replay.comparisons} != expected:
                return "insufficient"
            flags = [
                None
                if x.exceeded is None
                else int(x.exceeded) > c.violation_probability
                for x in p.replay.comparisons
            ]
        elif p.monte_carlo:
            mc = p.monte_carlo
            if mc.completed < c.min_repetitions:
                return "insufficient"
            expected = {
                "p95_ms" if c.slo.latency_percentile == 0.95 else "p99_ms",
                "failure_rate",
                "timeout_rate",
                "rejection_rate",
            }
            expected.update(
                f"service.{s.service}.p{s.percentile}" for s in c.service_slos
            )
            if mc.violation_frequency.keys() != expected:
                return "insufficient"
            flags = [
                None if x is None else x > c.violation_probability
                for x in mc.violation_frequency.values()
            ]
        else:
            return "unsupported"
        if any(flags):
            return "predicted_failure"
        if c.slo.quality_floor or c.max_backlog_growth_per_s is not None:
            return "unsupported"
        if len(flags) != 4 + len(c.service_slos) or None in flags:
            return "insufficient"
        return "predicted_pass"


class Report(Contract):
    request: Request
    entries: tuple[Entry, ...]
    scenarios: tuple[Report, ...] = Field(default=(), exclude_if=lambda v: not v)
    structural: Findings | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def matching(self) -> Self:
        req = self.request
        if req.design:
            if (
                len(self.entries) != len(req.targets)
                or len(self.scenarios) != req.design.space.count
                or any(
                    r.request.design
                    or r.request.methods != req.methods
                    or r.request.targets != req.targets
                    or r.request.criteria != req.criteria
                    or r.request.action != "sweep"
                    or r.request.origin != req.origin
                    or r.request.window_ns != req.window_ns
                    or r.request.cutoff_ns != req.cutoff_ns
                    or r.request.replay_timing != req.replay_timing
                    or r.request.sources != req.sources
                    or r.request.root_seed != req.root_seed
                    for r in self.scenarios
                )
                or self.structural
                != findings(req.design.space, self.entries, self.scenarios)
            ):
                raise ValueError("inconsistent structural results")
        elif self.scenarios or self.structural:
            raise ValueError("unexpected scenarios")
        expected = [(t, m) for t in req.targets for m in req.methods]
        if len(expected) != len(self.entries):
            raise ValueError("incomplete prediction grid")
        for (t, m), e in zip(expected, self.entries, strict=True):
            p = e.prediction
            if (
                p.target != t
                or p.estimator != m
                or p.version != METHODS[m].version
                or p.regime != req.regime
                or (e.throughput_kind == "bound") != (m == "B1")
                or e.error
                and p.status != "failed"
            ):
                raise ValueError("prediction identity, version or target mismatch")
            u = e.sensitivity
            cfg = req.uncertainty
            if (
                bool(u) != bool(cfg)
                or u
                and cfg
                and (
                    u.sources != req.sources
                    or u.requested != cfg.replicates
                    or u.plan != req.plan()
                    or (u.rows is not None) != cfg.retain
                )
            ):
                raise ValueError("inconsistent uncertainty report")
            a = p.replay
            s = req.simulation
            if a and (
                not s
                or m != "B3"
                or a.replay_seed != s.seed
                or a.source_workflows != req.sources
                or a.timing != req.replay_timing
                or a.measurement_ns != s.duration_ns
                or a.warmup_ns != s.warmup_ns
                or a.drain_ns != s.drain_ns
                or a.events > s.max_events
                or a.offered > s.max_workflows
                or (
                    p.status == "predicted"
                    and (
                        a.termination != "horizon"
                        or p.throughput_per_s
                        != a.measurement_successes * 1_000_000_000 / s.duration_ns
                    )
                )
            ):
                raise ValueError("inconsistent replay settings")
            mc = p.monte_carlo
            if mc:
                if (
                    not s
                    or m != "B4"
                    or mc.root_seed != s.seed
                    or mc.source_workflows != req.sources
                    or mc.requested != s.repetitions
                    or len(mc.repetitions) != mc.requested
                    or mc.completed + mc.failed != mc.requested
                    or len({r.seed for r in mc.repetitions}) != mc.requested
                    or bool(mc.failed) != (p.status == "failed")
                    or mc.failed
                    != sum(r.termination != "horizon" for r in mc.repetitions)
                ):
                    raise ValueError("inconsistent Monte Carlo counts")
                for i, r in enumerate(mc.repetitions):
                    c = r.counts
                    if (
                        r.index != i
                        or r.events > s.max_events
                        or c.get("offered", -1) > s.max_workflows
                        or not {
                            "offered",
                            "admitted",
                            "rejected",
                            "successful",
                            "failed",
                            "timed_out",
                            "incomplete",
                            "cancelled",
                            "measurement_successes",
                        }
                        <= c.keys()
                        or r.termination == "horizon"
                        and r.metrics.get("throughput_per_s")
                        != c["measurement_successes"] * 1e9 / s.duration_ns
                        or c.get("offered")
                        != c.get("admitted", -1) + c.get("rejected", -1)
                        or c.get("admitted")
                        != sum(
                            c.get(k, -1)
                            for k in (
                                "successful",
                                "failed",
                                "timed_out",
                                "incomplete",
                                "cancelled",
                            )
                        )
                        or r.termination == "horizon"
                        and r.measurement_ns != s.duration_ns
                    ):
                        raise ValueError("invalid repetition accounting")
            if p.status == "predicted" and (
                (m == "B3" and not a) or (m == "B4" and not mc)
            ):
                raise ValueError("missing prediction diagnostics")
        return self

    @property
    def outcome(self) -> str:
        states = {r.outcome for r in self.scenarios}
        if "execution_error" in states or any(
            e.error or e.sensitivity and e.sensitivity.failures for e in self.entries
        ):
            return "execution_error"
        if "guard_stop" in states or any(
            e.guarded or e.sensitivity and e.sensitivity.guards for e in self.entries
        ):
            return "guard_stop"
        if self.structural:
            if states == {"success"} and all(
                e.prediction.status == "predicted" for e in self.entries
            ):
                return "success"
            return (
                "partial"
                if any(p.valid for p in self.structural.points)
                or any(e.prediction.status == "predicted" for e in self.entries)
                else "abstained"
            )
        for entry in self.entries:
            u = entry.sensitivity
            if u and (
                u.abstentions == u.requested
                or not any(x.valid >= 2 for x in u.metrics.values())
            ):
                return "abstained"
            if u and (u.abstentions or entry.prediction.status != "predicted"):
                return "partial"
        n = sum(e.prediction.status == "predicted" for e in self.entries)
        return "success" if n == len(self.entries) else "partial" if n else "abstained"


def _estimate(req: Request, m: str, inp: EstimatorInput) -> Prediction:
    s = req.simulation
    if m == "B3" and s:
        p = b3(
            inp,
            seed=s.seed,
            duration_ns=s.duration_ns,
            drain_ns=s.drain_ns,
            warmup_ns=s.warmup_ns,
            think_ns=s.think_ns,
            admission_limit=s.admission_limit,
            arrivals=s.arrivals,
            deadline_ns=s.deadline_ns,
            max_workflows=s.max_workflows,
            max_events=s.max_events,
            timing=req.replay_timing,
        )
        if not req.criteria and p.replay:
            return p.model_copy(
                update={"replay": p.replay.model_copy(update={"comparisons": ()})}
            )
        return p
    if m == "B4" and s:
        p = b4(inp, options=s)
        if not req.criteria and p.monte_carlo:
            mc = p.monte_carlo
            rows = tuple(
                r.model_copy(update={"violations": {}}) for r in mc.repetitions
            )
            return p.model_copy(
                update={
                    "monte_carlo": mc.model_copy(
                        update={"violation_frequency": {}, "repetitions": rows}
                    )
                }
            )
        return p
    if req.holds:
        if m == "B1":
            return demand_estimate(inp, holds=req.holds)
        return queue_estimate(inp, holds=req.holds)
    return run(m, inp)


def sensitivity(req: Request, inp: EstimatorInput, point: Prediction) -> Sensitivity:
    cfg = req.uncertainty
    if cfg is None or inp.features.dataset.size != req.sources:
        raise ValueError("expected approved bootstrap source")
    m = point.estimator
    think = (extract(inp).think_time_mean_s or 0.0) if m == "B2" else 0.0

    def refit(sample: EstimatorInput) -> Prediction:
        if m == "B2":
            return queue_estimate(sample, fixed_think_s=think)
        return _estimate(req, m, sample)

    def verdict(p: Prediction) -> str:
        return Entry(
            prediction=p,
            throughput_kind="bound" if m == "B1" else "forecast",
            seconds=0,
        ).verdict(req)

    return bootstrap(cfg, req.plan(), inp, point, refit, verdict)


def alternatives(req: Request, features: Features) -> list[tuple[Request, Features]]:
    design = req.design
    if not design:
        return []
    req.scenario_plan()
    m = req.methods[0]
    space = design.space
    s = req.simulation
    result = []
    workers = sum(d.workers or 0 for d in features.declared) + sum(
        d.worker_count for d in (features.model.services if features.model else ())
    )
    for row in space.generate():
        f, options = apply(features, space, row, m)
        if "think_ns" in options and req.targets[0].arrival_rate_per_s is not None:
            raise ValueError("think time requires closed population")
        if (
            m == "B3"
            and req.replay_timing != "declared"
            and any(k.kind != "think_ns" for k in space.factors)
        ):
            raise ValueError("resource scenarios require --replay-timing declared")
        if (
            m == "B4"
            and s
            and s.timing == "delay"
            and any(
                k.kind not in ("think_ns", "missing_probability") for k in space.factors
            )
        ):
            raise ValueError("resource scenarios require auto or resource timing")
        if m == "B2":
            workers += sum(d.workers or 0 for d in f.declared) + sum(
                d.worker_count for d in (f.model.services if f.model else ())
            )
            if workers * len(req.targets) > 100000:
                raise ValueError("aggregate B2 worker budget exceeded")
        changes = {
            "design": None,
            "regime": f.regime,
            "features_digest": config_hash(f),
            "simulation": s.model_copy(update=options) if s else None,
            "holds": tuple(
                k.target for k in space.factors if k.kind == "holding_time_ns"
            )
            if m in ("B1", "B2") and not f.model
            else (),
        }
        result.append((Request.model_validate({**req.model_dump(), **changes}), f))
    return result


def compute(req: Request, features: Features) -> Report:
    children = alternatives(req, features)
    entries = []
    for t in req.targets:
        for m in req.methods:
            inp = EstimatorInput(
                features=features, target=t, criteria=req.criteria or DESCRIPTIVE
            ).model_copy(deep=True)
            start = perf_counter()
            error = None
            try:
                p = _estimate(req, m, inp)
            except (
                ValueError,
                TypeError,
                ArithmeticError,
                RuntimeError,
                LookupError,
                AssertionError,
            ) as exc:
                error = f"{type(exc).__name__}: {exc}"
                p = Prediction(
                    estimator=m,
                    version=METHODS[m].version,
                    regime=req.regime,
                    target=t,
                    status="failed",
                    reasons=("execution_error",),
                    assumptions=(),
                    validity_limits=(),
                )
            result = sensitivity(req, inp, p) if req.uncertainty else None
            entries.append(
                Entry(
                    prediction=p,
                    sensitivity=result,
                    throughput_kind="bound" if m == "B1" else "forecast",
                    seconds=perf_counter() - start,
                    error=error,
                )
            )

    runs = tuple(compute(r, f) for r, f in children)
    summary = findings(req.design.space, tuple(entries), runs) if req.design else None
    return Report(
        request=req, entries=tuple(entries), scenarios=runs, structural=summary
    )


def execute(req: Request, features: Features, root: Path) -> tuple[Report, Path]:
    if (
        req.sources != features.dataset.size
        or config_hash(features) != req.features_digest
    ):
        raise ValueError("calibration digest mismatch")
    digest = config_hash(req)
    manifest = create_record(root, digest, req.root_seed, Path.cwd())
    folder = root / digest / str(manifest.run_id)
    transition(folder, "running")
    try:
        write_record(folder / "request.json", req)
        report = compute(req, features)
        write_record(folder / "predictions.json", report)
        paths = ("request.json", "predictions.json")
        hashes = {
            name: sha256((folder / name).read_bytes()).hexdigest() for name in paths
        }
        failure = (
            report.outcome
            if report.outcome in ("execution_error", "guard_stop")
            else None
        )
        transition(
            folder,
            "failed" if failure else "completed",
            artifacts=paths,
            digests=hashes,
            failure_code=failure,
        )
        return report, folder
    except BaseException as exc:
        interrupted = isinstance(exc, KeyboardInterrupt)
        transition(
            folder,
            "interrupted" if interrupted else "failed",
            failure_code=None if interrupted else "write_error",
        )
        raise


def inspect(folder: Path) -> Report:
    m = RunManifest.model_validate_json((folder / "manifest.json").read_bytes())
    paths = ("request.json", "predictions.json")
    if m.status not in ("completed", "failed") or m.artifact_paths != paths:
        raise ValueError(f"unfinalized prediction run ({m.status})")
    blobs = {name: (folder / name).read_bytes() for name in paths}
    if {k: sha256(v).hexdigest() for k, v in blobs.items()} != m.artifact_digests:
        raise ValueError("prediction artifact digest mismatch")
    req = Request.model_validate_json(blobs["request.json"])
    report = Report.model_validate_json(blobs["predictions.json"])
    failure = (
        report.outcome if report.outcome in ("execution_error", "guard_stop") else None
    )
    if (
        str(m.run_id) != folder.resolve().name
        or config_hash(req) != m.configuration_hash
        or m.configuration_hash != m.experiment_id
        or req != report.request
        or m.failure_code != failure
        or m.root_seed != (req.root_seed)
    ):
        raise ValueError("prediction manifest identity or status mismatch")
    return report
