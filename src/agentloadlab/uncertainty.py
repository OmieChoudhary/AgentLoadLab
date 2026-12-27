"""Paired finite-support workflow sensitivity. No reference data or artifact access."""

from collections import Counter
from collections.abc import Callable
from fractions import Fraction
from math import ceil, isfinite
from statistics import fmean, stdev
from typing import Literal, Self

from pydantic import Field, NonNegativeInt, PositiveInt, model_validator

from .evaluation import EstimatorInput, Prediction
from .randomness import random_stream
from .schemas import Contract, Id


class GroupMap(Contract):
    partition: Literal["calibration"]
    dataset_digest: Id
    labels: tuple[Id, ...]

    def encode(self, digest: str) -> tuple[int, ...]:
        if digest != self.dataset_digest:
            raise ValueError("group map belongs to a different calibration dataset")
        codes: dict[str, int] = {}
        return tuple(codes.setdefault(k, len(codes)) for k in self.labels)


class Plan(Contract):
    executions: PositiveInt
    events: NonNegativeInt
    workflows: NonNegativeInt
    execution_limit: Literal[1000] = 1000
    event_limit: Literal[20000000] = 20000000
    workflow_limit: Literal[2000000] = 2000000


class Bootstrap(Contract):
    method: Literal["workflow", "cluster", "hierarchical"] = "workflow"
    groups: tuple[NonNegativeInt, ...] = ()
    replicates: int = Field(default=20, ge=1, le=500)
    level: float = Field(default=0.9, gt=0, lt=1)
    seed: NonNegativeInt = 0
    retain: bool = False

    @model_validator(mode="after")
    def grouping(self) -> Self:
        if (self.method == "workflow") == bool(self.groups):
            raise ValueError(
                "supply --groups only for cluster or hierarchical resampling"
            )
        if tuple(dict.fromkeys(self.groups)) != tuple(range(len(set(self.groups)))):
            raise ValueError("expected local group positions in first appearance order")
        return self

    def plan(self, n: int, inner: int = 1, events: int = 0, workflows: int = 0) -> Plan:
        if self.groups and len(self.groups) != n:
            raise ValueError("expected one group per source workflow")
        runs = (self.replicates + 1) * inner
        plan = Plan(executions=runs, events=runs * events, workflows=runs * workflows)
        if (
            runs > plan.execution_limit
            or plan.events > plan.event_limit
            or plan.workflows > plan.workflow_limit
        ):
            raise ValueError(
                "nested budget exceeded, reduce replicates, repetitions, max-events or max-workflows"
            )
        return plan


def draw(cfg: Bootstrap, n: int, index: int) -> tuple[int, ...]:
    """Draw whole records. Each selected cluster retains its native size."""
    if not cfg.groups:
        rng = random_stream(cfg.seed, "bootstrap_workflow", str(index))
        return tuple(rng.randrange(n) for _ in range(n))
    blocks: dict[int, list[int]] = {}
    for i, g in enumerate(cfg.groups):
        blocks.setdefault(g, []).append(i)
    select = random_stream(cfg.seed, "bootstrap_group", str(index))
    result = []
    for j in range(len(blocks)):
        members = blocks[select.randrange(len(blocks))]
        if cfg.method == "cluster":
            result.extend(members)
        else:
            within = random_stream(cfg.seed, "bootstrap_workflow", str(index), str(j))
            result.extend(within.choice(members) for _ in members)
    return tuple(result)


def project(inp: EstimatorInput, positions: tuple[int, ...]) -> EstimatorInput:
    """Private multiplicity view only. Never export as a calibration dataset."""
    f = inp.features
    ds = f.dataset
    if not positions or any(i < 0 or i >= ds.size for i in positions):
        raise ValueError("draw must index the approved calibration records")
    rows = tuple(
        ds.workflows[i].model_copy(update={"workflow": j})
        for j, i in enumerate(positions)
    )
    view = ds.model_copy(
        update={"workflows": rows, "size": len(rows), "reference_concurrency": None}
    )
    return inp.model_copy(update={"features": f.model_copy(update={"dataset": view})})


class Replicate(Contract):
    positions: tuple[NonNegativeInt, ...]
    status: Literal["predicted", "abstained", "failure", "guard"]
    reasons: tuple[str, ...] = ()
    values: dict[str, float] = Field(default_factory=dict)
    candidates: tuple[str, ...] = ()
    slo: str = "unavailable"
    inner_sd: float | None = None
    inner_mcse: float | None = None


class Metric(Contract):
    point: float | None
    valid: NonNegativeInt
    unsupported: NonNegativeInt
    unavailable: NonNegativeInt
    unavailable_rate: float
    support_size: NonNegativeInt
    status: Literal["insufficient", "degenerate", "conditional"]
    mean: float | None = None
    median: float | None = None
    sd: float | None = None
    lower: float | None = None
    upper: float | None = None

    @model_validator(mode="after")
    def supported_summary(self) -> Self:
        if (
            (self.mean is None) != (self.valid == 0)
            or (self.median is None) != (self.valid == 0)
            or (self.support_size == 0) != (self.valid == 0)
            or self.support_size > self.valid
        ):
            raise ValueError("inconsistent bootstrap metric support")
        if self.valid < 2:
            if self.status != "insufficient" or any(
                value is not None for value in (self.lower, self.upper, self.sd)
            ):
                raise ValueError("insufficient draws for a bootstrap range")
        elif (
            self.lower is None
            or self.upper is None
            or self.median is None
            or not self.lower <= self.median <= self.upper
            or self.sd is None
            or self.sd < 0
            or self.status
            != ("degenerate" if self.support_size == 1 else "conditional")
        ):
            raise ValueError("invalid bootstrap range")
        return self


class Sensitivity(Contract):
    sources: PositiveInt
    group_sizes: tuple[PositiveInt, ...]
    plan: Plan
    requested: PositiveInt
    abstentions: NonNegativeInt
    abstention_rate: float
    failures: NonNegativeInt
    guards: NonNegativeInt
    reasons: dict[str, int]
    slo_counts: dict[str, int]
    candidate_frequencies: dict[str, float]
    metrics: dict[str, Metric]
    distinct_sources: tuple[int, ...]
    draw_sizes: tuple[int, ...]
    mean_inner_mcse: float | None
    mean_inner_sd: float | None
    inner_mcse_count: NonNegativeInt
    warnings: tuple[str, ...]
    rows: tuple[Replicate, ...] | None
    interpretation: Literal["conditional percentile sensitivity, nearest rank"] = (
        "conditional percentile sensitivity, nearest rank"
    )

    @model_validator(mode="after")
    def reconcile(self) -> Self:
        b = self.requested
        invalid = self.abstentions + self.failures + self.guards
        if (
            invalid > b
            or self.abstention_rate != self.abstentions / b
            or sum(self.slo_counts.values()) != b
            or len(self.distinct_sources) != b
            or len(self.draw_sizes) != b
            or self.rows is not None
            and len(self.rows) != b
            or any(
                m.valid + m.unavailable != b
                or m.unavailable_rate != m.unavailable / b
                or m.support_size > m.valid
                or m.unsupported + invalid != m.unavailable
                for m in self.metrics.values()
            )
        ):
            raise ValueError("inconsistent bootstrap accounting")
        if self.rows is not None:
            counts = Counter(row.status for row in self.rows)
            if (
                counts["failure"] != self.failures
                or counts["guard"] != self.guards
                or counts["abstained"] != self.abstentions
            ):
                raise ValueError("replicate statuses differ from report")
            for r, size, distinct in zip(
                self.rows, self.draw_sizes, self.distinct_sources, strict=True
            ):
                if (
                    len(r.positions) != size
                    or len(set(r.positions)) != distinct
                    or any(i >= self.sources for i in r.positions)
                ):
                    raise ValueError("invalid bootstrap positions")
        return self


def summarize(
    point: float | None, values: list[float], b: int, invalid: int, level: float
) -> Metric:
    ordered = sorted(x for x in values if isfinite(x))
    n = len(ordered)
    tail = (1 - Fraction(str(level))) / 2
    return Metric(
        point=point,
        valid=n,
        unsupported=b - invalid - n,
        unavailable=b - n,
        unavailable_rate=(b - n) / b,
        support_size=len(set(ordered)),
        status="insufficient"
        if n < 2
        else "degenerate"
        if ordered[0] == ordered[-1]
        else "conditional",
        mean=fmean(ordered) if n else None,
        median=ordered[(n - 1) // 2] if n else None,
        sd=stdev(ordered) if n >= 2 else None,
        lower=ordered[ceil(n * tail) - 1] if n >= 2 else None,
        upper=ordered[ceil(n * (1 - tail)) - 1] if n >= 2 else None,
    )


FIELDS = (
    "throughput_per_s",
    "mean_ms",
    "p50_ms",
    "p95_ms",
    "p99_ms",
    "failure_rate",
    "timeout_rate",
    "rejection_rate",
    "retry_amplification",
    "capacity",
)


def metrics(p: Prediction) -> dict[str, float]:
    result = {}
    for k in FIELDS:
        v = getattr(p, k)
        if v is None or not isfinite(v) or k == "capacity" and p.capacity_interval:
            continue
        key = "bound_per_s" if k == "throughput_per_s" and p.estimator == "B1" else k
        result[key] = v
    return result


def aggregate(
    cfg: Bootstrap,
    plan: Plan,
    n: int,
    point: Prediction,
    rows: tuple[Replicate, ...],
    warnings: list[str],
) -> Sensitivity:
    counts = Counter(r.status for r in rows)
    b = cfg.replicates
    invalid = b - counts["predicted"]
    original = metrics(point)
    names = [
        "bound_per_s" if point.estimator == "B1" and k == "throughput_per_s" else k
        for k in FIELDS
    ]
    summaries = {
        k: summarize(
            original.get(k),
            [r.values[k] for r in rows if r.status == "predicted" and k in r.values],
            b,
            invalid,
            cfg.level,
        )
        for k in names
    }
    if invalid:
        warnings.append(
            "Selection matters. Summaries condition on valid estimates only."
        )
    if any(m.status == "degenerate" for m in summaries.values()):
        warnings.append(
            "Constant estimates can reflect fixed declarations or limited support. Real uncertainty remains."
        )
    votes: dict[str, float] = {}
    for r in rows:
        if r.status == "predicted":
            for k in r.candidates:
                votes[k] = votes.get(k, 0.0) + 1 / len(r.candidates)
    errors = [r.inner_mcse for r in rows if r.inner_mcse is not None]
    deviations = [r.inner_sd for r in rows if r.inner_sd is not None]
    return Sensitivity(
        sources=n,
        group_sizes=tuple(Counter(cfg.groups).values()),
        plan=plan,
        requested=b,
        abstentions=counts["abstained"],
        abstention_rate=counts["abstained"] / b,
        failures=counts["failure"],
        guards=counts["guard"],
        reasons=dict(Counter(reason for r in rows for reason in r.reasons)),
        slo_counts=dict(Counter(r.slo for r in rows)),
        candidate_frequencies={k: v / b for k, v in votes.items()},
        metrics=summaries,
        distinct_sources=tuple(len(set(r.positions)) for r in rows),
        draw_sizes=tuple(len(r.positions) for r in rows),
        mean_inner_mcse=fmean(errors) if errors else None,
        mean_inner_sd=fmean(deviations) if deviations else None,
        inner_mcse_count=len(errors),
        warnings=tuple(warnings),
        rows=rows if cfg.retain else None,
    )


def bootstrap(
    cfg: Bootstrap,
    plan: Plan,
    inp: EstimatorInput,
    point: Prediction,
    refit: Callable[[EstimatorInput], Prediction],
    verdict: Callable[[Prediction], str],
) -> Sensitivity:
    data = inp.features.dataset
    n = data.size
    cfg.plan(n)
    warnings = [
        "Assumes exchangeable workflows."
        if not cfg.groups
        else "Assumes independent clusters with exchangeable members."
        if cfg.method == "hierarchical"
        else "Assumes independent clusters. Membership stays intact.",
        "Sparse tails, absent branches and unseen failures remain unresolved. Coverage is unvalidated.",
        "All external declarations stay fixed. Resampling cannot identify hidden resources.",
    ]
    terminal_support = {
        w.end_ns - w.start_ns
        for w in data.workflows
        if w.end_ns is not None and w.outcome != "incomplete"
    }
    warnings.append(
        f"Source support includes {len(terminal_support)} distinct terminal workflow durations."
    )
    if point.estimator in ("B3", "B4"):
        warnings.append(
            "Shared inner streams couple fits. Finite execution noise can affect the spread."
        )
    if point.estimator in ("B1", "B2"):
        warnings.append(
            "Observed responses proxy demand unless white service times apply. Queueing may be included."
        )
    if any(
        w.outcome in (None, "incomplete", "timed_out")
        or any(a.outcome in (None, "incomplete", "timed_out") for a in w.attempts)
        for w in data.workflows
    ):
        warnings.append(
            "Censored or timed-out records remain eligible. Hidden execution is unknown."
        )
    events = [e for w in data.workflows for e in w.nodes if e.kind == "branch"]
    graph = inp.features.declared_workflow
    if inp.features.model:
        graph = inp.features.model.workflow
    nodes = {e.node for e in events}
    if graph:
        nodes.update(t.node_id for t in graph.nodes if t.branch_rule)
    for name in sorted(nodes):
        observed = [e.value for e in events if e.node == name]
        if len(set(observed)) < 2:
            warnings.append(
                f"{name} has an unobserved branch outcome among {len(observed)} decisions."
            )
    blocked = None
    if point.estimator == "B0":
        blocked = "independent_reference_exposures_unavailable"
    elif cfg.groups and len(set(cfg.groups)) < 2:
        blocked = "cross_group_variation_requires_multiple_groups"
    elif point.status == "failed":
        blocked = "original_execution_failed"
    if blocked:
        warnings.append(blocked)
    rows = []
    for i in range(cfg.replicates):
        if blocked:
            rows.append(Replicate(positions=(), status="abstained", reasons=(blocked,)))
            continue
        pos = draw(cfg, n, i)
        unique = set(pos)
        if point.estimator in ("B1", "B2") and any(
            data.workflows[j].outcome in (None, "incomplete")
            or any(
                a.outcome in (None, "incomplete") for a in data.workflows[j].attempts
            )
            for j in unique
        ):
            rows.append(
                Replicate(
                    positions=pos,
                    status="abstained",
                    reasons=("incomplete_analytical_trace",),
                )
            )
            continue
        if len(unique) < inp.criteria.min_completed:
            rows.append(
                Replicate(
                    positions=pos,
                    status="abstained",
                    reasons=("insufficient_distinct_sources",),
                )
            )
            continue
        try:
            p = refit(project(inp, pos))
            mc = p.monte_carlo
            if p.status == "predicted":
                v = mc.variation.get("throughput_per_s") if mc else None
                rows.append(
                    Replicate(
                        positions=pos,
                        status="predicted",
                        values=metrics(p),
                        candidates=p.candidates,
                        slo=verdict(p),
                        inner_sd=v.sd if v else None,
                        inner_mcse=v.mcse if v else None,
                    )
                )
            else:
                guard = bool(
                    mc
                    and mc.failed
                    or p.replay
                    and p.status == "abstained"
                    and p.reasons != ("unobserved_backend_rejection",)
                )
                rows.append(
                    Replicate(
                        positions=pos,
                        status="guard"
                        if guard
                        else "failure"
                        if p.status == "failed"
                        else "abstained",
                        reasons=p.reasons or (p.status,),
                    )
                )
        except (
            ArithmeticError,
            ValueError,
            TypeError,
            LookupError,
            RuntimeError,
            AssertionError,
        ) as exc:
            rows.append(
                Replicate(
                    positions=pos, status="failure", reasons=(type(exc).__name__,)
                )
            )
    return aggregate(cfg, plan, n, point, tuple(rows), warnings)
