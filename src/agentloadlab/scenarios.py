"""Finite, user-declared structural alternatives. No artifact or configuration lookup."""

from itertools import product
from math import prod
from typing import Any, Literal, Self

from pydantic import Field, PositiveInt, model_validator

from .config import config_hash
from .evaluation import DeclaredLimit, Features
from .schemas import Contract, Id

type Number = int | float
type Kind = Literal[
    "workers",
    "rate_per_s",
    "holding_time_ns",
    "shared_capacity",
    "queue_limit",
    "failure_probability",
    "think_ns",
    "missing_probability",
    "max_retries",
    "backoff_ms",
]
UNITS = {
    "workers": "workers",
    "rate_per_s": "requests/s",
    "holding_time_ns": "ns",
    "shared_capacity": "permits",
    "queue_limit": "requests",
    "failure_probability": "probability",
    "think_ns": "ns",
    "missing_probability": "probability",
    "max_retries": "retries",
    "backoff_ms": "ms",
}
RESOURCE = {
    "workers",
    "rate_per_s",
    "holding_time_ns",
    "shared_capacity",
    "queue_limit",
    "failure_probability",
}
SUPPORTED = {
    "B1": RESOURCE - {"failure_probability", "queue_limit"},
    "B2": {"workers", "holding_time_ns"},
    "B3": RESOURCE - {"failure_probability"} | {"think_ns"},
    "B4": set(UNITS),
}


class Grid(Contract):
    start: int
    step: PositiveInt
    count: int = Field(ge=1, le=128)


class Factor(Contract):
    key: Id
    target: Id
    kind: Kind
    unit: str
    values: tuple[Number, ...] = Field(default=(), max_length=128)
    grid: Grid | None = None
    reference: Number | None = None
    provenance: Literal["hypothetical"] = "hypothetical"
    assumption: str = Field(min_length=1, max_length=256)

    @property
    def levels(self) -> tuple[Number, ...]:
        g = self.grid
        return tuple(g.start + i * g.step for i in range(g.count)) if g else self.values

    @model_validator(mode="after")
    def valid(self) -> Self:
        if (
            bool(self.grid) == bool(self.values)
            or self.unit != UNITS[self.kind]
            or not self.assumption.strip()
        ):
            raise ValueError(
                "supply one values list or grid, assumption and matching units"
            )
        if (
            self.kind in ("missing_probability", "think_ns")
            and self.target != "workflow"
        ):
            raise ValueError("use workflow as the global target")
        vals = self.levels
        if (
            len(set(vals)) != len(vals)
            or self.reference is not None
            and self.reference not in vals
        ):
            raise ValueError("levels must be unique and contain the reference")
        for v in vals:
            if (
                self.kind
                in (
                    "workers",
                    "queue_limit",
                    "holding_time_ns",
                    "shared_capacity",
                    "think_ns",
                    "max_retries",
                )
                and type(v) != int
            ):
                raise ValueError("integer parameter required")
            if (
                v < 0
                or v > 10**15
                or (
                    self.kind
                    in ("workers", "rate_per_s", "holding_time_ns", "shared_capacity")
                    and v == 0
                )
                or (self.unit == "probability" and v > 1)
                or (
                    self.kind in ("workers", "shared_capacity", "max_retries")
                    and v > 100000
                )
            ):
                raise ValueError("invalid or excessive scenario value")
        return self


class Space(Contract):
    method: Literal["explicit", "ofat", "factorial"]
    factors: tuple[Factor, ...] = Field(min_length=1, max_length=12)
    cases: tuple[dict[Id, Number], ...] = Field(default=(), max_length=128)

    @model_validator(mode="after")
    def validate_space(self) -> Self:
        fs = self.factors
        if len({f.key for f in fs}) != len(fs) or len(
            {(f.kind, f.target) for f in fs}
        ) != len(fs):
            raise ValueError("duplicate factor or target override")
        if self.method == "ofat" and any(f.reference is None for f in fs):
            raise ValueError("OFAT requires all references")
        if bool(self.cases) != (self.method == "explicit"):
            raise ValueError("only explicit designs require cases")
        for row in self.cases:
            if len(row) != len(fs) or any(row.get(f.key) not in f.levels for f in fs):
                raise ValueError(
                    "each explicit case must assign one permitted level per factor"
                )
        if len({tuple(sorted(row.items())) for row in self.cases}) != len(self.cases):
            raise ValueError("duplicate explicit case")
        return self

    @property
    def count(self) -> int:
        if self.cases:
            return len(self.cases)
        sizes = [len(f.levels) for f in self.factors]
        return (
            prod(sizes) if self.method == "factorial" else 1 + sum(s - 1 for s in sizes)
        )

    def generate(self, limit: int = 128) -> tuple[dict[str, Number], ...]:
        if self.count > min(limit, 128):
            raise ValueError("scenario budget exceeded, reduce factor levels")
        fs = self.factors
        if self.cases:
            return tuple(
                {f.key: next(v for v in f.levels if v == r[f.key]) for f in fs}
                for r in self.cases
            )
        if self.method == "ofat":
            base = {f.key: v for f in fs for v in f.levels if v == f.reference}
            return (
                base,
                *({**base, f.key: v} for f in fs for v in f.levels if v != f.reference),
            )
        return tuple(
            dict(zip([f.key for f in fs], vs, strict=True))
            for vs in product(*(f.levels for f in fs))
        )


class Evidence(Contract):
    digest: Id
    groups: PositiveInt | None
    requested: PositiveInt
    valid_fraction: float
    abstention_fraction: float
    lower: float | None
    upper: float | None
    degenerate: bool
    warnings: tuple[str, ...]


class Design(Contract):
    space: Space
    digest: Id
    max_scenarios: int = Field(default=64, ge=1, le=128)
    event_budget: int = Field(default=20000000, ge=1, le=20000000)
    evidence: Evidence | None = None
    unknown: tuple[str, ...] = ()
    original_regime: Literal["black", "gray", "white"] | None = None
    fixed: tuple[str, ...] = ()
    estimated: tuple[str, ...] = ()

    def plan(
        self, points: int, repetitions: int, events: int, offers: int
    ) -> dict[str, int]:
        n = self.space.count
        evaluations = (n + 1) * points
        runs = evaluations * repetitions
        if (
            n > self.max_scenarios
            or runs > 1000
            or runs * events > self.event_budget
            or runs * offers > 2000000
        ):
            raise ValueError(
                "scenario budget exceeded, reduce levels, points, repetitions, max-events or max-workflows"
            )
        if self.digest != config_hash(self.space):
            raise ValueError("scenario specification digest mismatch")
        return {
            "scenarios": n,
            "evaluations": evaluations,
            "executions": runs,
            "events": runs * events,
            "workflows": runs * offers,
        }


def evidence_gaps(f: Features) -> tuple[str, ...]:
    limits = {d.service: d for d in f.declared}
    services = {a.service for w in f.dataset.workflows for a in w.attempts}
    nodes = {e.node for w in f.dataset.workflows for e in w.nodes if e.kind == "branch"}
    graph = f.model.workflow if f.model else f.declared_workflow
    if graph:
        nodes.update(t.node_id for t in graph.nodes if t.branch_rule)
    gaps = []
    if not f.model:
        for name in sorted(services):
            d = limits.get(name)
            if not d or not d.workers:
                gaps.append(f"{name} workers unknown")
            if not d or not (d.holding_time_ns or d.intrinsic_samples_ns):
                gaps.append(f"{name} intrinsic demand unknown")
        if not graph:
            gaps.append("Retry policy and unobserved topology unresolved")
    for node in sorted(nodes):
        if (
            len(
                {
                    e.value
                    for w in f.dataset.workflows
                    for e in w.nodes
                    if e.node == node and e.kind == "branch"
                }
            )
            < 2
        ):
            gaps.append(f"{node} has an unobserved branch outcome")
    return tuple(gaps)


def apply(
    f: Features, space: Space, row: dict[str, Number], method: str
) -> tuple[Features, dict[str, int]]:
    """Overlay only specified fields on an isolated approved projection."""
    white = f.model
    limits = {d.service: d.model_dump() for d in f.declared}
    services = {s.service_id: s.model_dump() for s in white.services} if white else {}
    graph = white.workflow if white else f.declared_workflow
    names = {a.service for w in f.dataset.workflows for a in w.attempts}
    if graph and method == "B4":
        names.update(t.service for t in graph.nodes if t.service)
    updates: dict[str, Any] = {}
    options: dict[str, int] = {}
    if any(
        k.kind in RESOURCE - {"shared_capacity"} and k.target not in names
        for k in space.factors
    ):
        raise ValueError("unknown or unobserved scenario service")
    if method in ("B1", "B2"):
        measured = {
            a.service
            for w in f.dataset.workflows
            for a in w.attempts
            if a.outcome == "completed"
            and a.sent_ns is not None
            and a.end_ns is not None
        }
        supplied = {k.target for k in space.factors if k.kind == "holding_time_ns"}
        if not white and any(
            k.target not in measured | supplied
            for k in space.factors
            if k.kind != "shared_capacity"
        ):
            raise ValueError(
                "analytical alternative requires timing evidence or a holding demand"
            )
    for factor in space.factors:
        k, name, v = factor.kind, factor.target, row[factor.key]
        if k not in SUPPORTED.get(method, set()):
            raise ValueError(f"{method} does not model {k}")
        if k == "think_ns":
            options[k] = int(v)
        elif k == "missing_probability":
            if not graph or not any(t.branch_rule for t in graph.nodes):
                raise ValueError(
                    "branch variation requires a declared conditional graph"
                )
            if white:
                updates["workload"] = white.workload.model_copy(
                    update={"missing_probability": v}
                )
            else:
                updates["declared_missing_probability"] = v
        elif k in ("max_retries", "backoff_ms"):
            if not graph or name not in {t.node_id for t in graph.nodes}:
                raise ValueError("retry scenarios require a declared node")
            graph = graph.model_copy(
                update={
                    "nodes": tuple(
                        t.model_copy(
                            update={"retry": t.retry.model_copy(update={k: v})}
                        )
                        if t.node_id == name
                        else t
                        for t in graph.nodes
                    )
                }
            )
        elif k == "shared_capacity":
            members = [d for d in limits.values() if d["shared_pool"] == name]
            if white or not members or any(d["service"] not in names for d in members):
                raise ValueError(
                    "shared capacity requires explicit gray pool membership"
                )
            for member in members:
                member[k] = v
        else:
            if name not in names:
                raise ValueError(f"unknown scenario service {name}")
            if white:
                if name not in services:
                    raise ValueError("missing white service")
                target = services[name]
                if target["shared_pool"] and k == "workers":
                    raise ValueError("white pool ties local and shared capacity")
                key = {
                    "workers": "worker_count",
                    "holding_time_ns": "service_time_ms",
                    "rate_per_s": "rate_limit_per_s",
                }.get(k, k)
                target[key] = v / 1e6 if k == "holding_time_ns" else v
            else:
                d = limits.setdefault(
                    name, {"service": name, "source": "operator_declaration"}
                )
                if k == "holding_time_ns":
                    d["intrinsic_samples_ns"] = ()
                d[k] = v
    if white:
        updates.update(services=tuple(services.values()), workflow=graph)
        return Features(
            regime="white",
            dataset=f.dataset,
            model=type(white).model_validate({**white.model_dump(), **updates}),
        ), options
    return Features(
        regime="gray" if limits or graph else f.regime,
        dataset=f.dataset,
        declared=tuple(DeclaredLimit.model_validate(d) for d in limits.values()),
        declared_workflow=graph,
        declared_missing_probability=updates.get(
            "declared_missing_probability", f.declared_missing_probability
        ),
    ), options
