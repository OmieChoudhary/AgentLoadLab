from __future__ import annotations

from itertools import pairwise

"""Descriptive contrasts within a finite grid at one target and one estimator."""

from math import isfinite
from typing import TYPE_CHECKING, Literal

from .scenarios import Number, Space
from .schemas import Contract
from .uncertainty import metrics

if TYPE_CHECKING:
    from .prediction_runs import Entry, Report


def relative(delta: float, base: float | None) -> float | None:
    if not base:
        return None
    v = delta / abs(base)
    return v if isfinite(v) else None


class Range(Contract):
    requested: int
    valid: int
    low: float | None
    high: float | None
    width: float | None
    relative: float | None
    minima: tuple[str, ...]
    maxima: tuple[str, ...]


def envelope(values: dict[str, float | None], base: float | None = None) -> Range:
    known = {k: v for k, v in values.items() if v is not None}
    lo = min(known.values(), default=None)
    hi = max(known.values(), default=None)
    width = hi - lo if hi is not None and lo is not None else None
    return Range(
        requested=len(values),
        valid=len(known),
        low=lo,
        high=hi,
        width=width,
        relative=relative(width, base) if width is not None else None,
        minima=tuple(k for k, v in known.items() if v == lo),
        maxima=tuple(k for k, v in known.items() if v == hi),
    )


class Change(Contract):
    level: Number
    value: float | None
    delta: float | None
    relative: float | None
    slope: float | None


class Effect(Contract):
    factor: str
    unit: str
    response: Range
    direction: str
    peak_deviation: float | None
    changes: tuple[Change, ...]


def effect(
    key: str,
    unit: str,
    ref: Number,
    levels: dict[str, Number],
    values: dict[str, float | None],
) -> Effect:
    ordered = sorted(levels, key=lambda k: levels[k])
    base = next(values[k] for k in ordered if levels[k] == ref)
    changes = []
    for k in ordered:
        v = values[k]
        delta = v - base if v is not None and base is not None else None
        dx = levels[k] - ref
        slope = delta / dx if dx and delta is not None else None
        changes.append(
            Change(
                level=levels[k],
                value=v,
                delta=delta,
                relative=relative(delta, base) if delta is not None else None,
                slope=slope if slope is not None and isfinite(slope) else None,
            )
        )
    y = [c.value for c in changes if c.value is not None]
    up = any(b > a for a, b in pairwise(y))
    down = any(b < a for a, b in pairwise(y))
    direction = (
        "incomplete"
        if len(y) != len(ordered)
        else "non_monotonic"
        if up and down
        else "increasing"
        if up
        else "decreasing"
        if down
        else "constant"
    )
    return Effect(
        factor=key,
        unit=unit,
        response=envelope({k: values[k] for k in ordered}, base),
        direction=direction,
        peak_deviation=max(
            (abs(c.delta) for c in changes if c.delta is not None), default=None
        ),
        changes=tuple(changes),
    )


class Fixing(Contract):
    residual: dict[str, Range]
    minimum: float
    worst: float
    reduction: float


class Attribution(Contract):
    original: float | None
    scenarios: Range
    ranked: tuple[Effect, ...]
    interaction: float | None
    fixing: dict[str, Fixing]


def analyze(
    space: Space, values: dict[str, float | None], base: float | None
) -> Attribution:
    full = envelope(values, base)
    cases = dict(zip(values, space.generate(), strict=True))
    complete = full.valid == full.requested
    effects = []
    fixed = {}
    contrast = None
    for f in space.factors:
        if space.method == "ofat" and f.reference is not None:
            levels = {
                k: r[f.key]
                for k, r in cases.items()
                if all(r[g.key] == g.reference for g in space.factors if g.key != f.key)
            }
            effects.append(effect(f.key, f.unit, f.reference, levels, values))
        if space.method == "factorial" and complete and full.width is not None:
            ranges = {
                str(v): envelope(
                    {k: values[k] for k, r in cases.items() if r[f.key] == v}
                )
                for v in f.levels
            }
            widths = [a.width for a in ranges.values() if a.width is not None]
            fixed[f.key] = Fixing(
                residual=ranges,
                minimum=min(widths),
                worst=max(widths),
                reduction=full.width - max(widths),
            )
    if (
        space.method == "factorial"
        and complete
        and len(space.factors) == 2
        and all(len(f.levels) == 2 for f in space.factors)
    ):
        a, b = space.factors
        ll, lh, hl, hh = [
            v
            for k in sorted(cases, key=lambda k: (cases[k][a.key], cases[k][b.key]))
            if (v := values[k]) is not None
        ]
        contrast = (hh - hl) - (lh - ll)
    effects.sort(
        key=lambda e: (e.direction == "incomplete", -(e.peak_deviation or 0), e.factor)
    )
    return Attribution(
        original=base,
        scenarios=full,
        ranked=tuple(effects),
        interaction=contrast,
        fixing=fixed,
    )


class Robustness(Contract):
    passes: int
    failures: int
    unknown: int
    state: Literal["all_pass", "all_fail", "mixed", "incomplete", "insufficient"]


def robust(states: list[str]) -> Robustness:
    p = states.count("predicted_pass")
    f = states.count("predicted_failure")
    u = len(states) - p - f
    return Robustness(
        passes=p,
        failures=f,
        unknown=u,
        state="insufficient"
        if not p + f
        else "incomplete"
        if u
        else "mixed"
        if p and f
        else "all_pass"
        if p
        else "all_fail",
    )


class Point(Contract):
    valid: int
    abstentions: int
    failures: int
    guards: int
    slo: Robustness
    verdicts: dict[str, str]
    migration: str
    candidates: dict[str, tuple[str, ...]]
    responses: dict[str, Attribution]


class Findings(Contract):
    assignments: dict[str, dict[str, Number]]
    points: tuple[Point, ...]
    highest_all_pass: Number | None
    crossing: str


def crossing(states: list[Robustness]) -> str:
    if any(s.unknown for s in states):
        return "indeterminate"
    passing = [s.state == "all_pass" for s in states]
    if any(b and not a for a, b in pairwise(passing)):
        return "non_monotonic"
    return (
        "right_censored"
        if all(passing)
        else "left_censored"
        if not any(passing)
        else "bracketed"
    )


def quantities(e: Entry) -> dict[str, float]:
    p = e.prediction
    if p.status != "predicted":
        return {}
    result = metrics(p)
    if p.monte_carlo:
        for key, v in p.monte_carlo.variation.items():
            if key.endswith(".utilization") and v:
                result[key] = v.mean
    return result


def findings(
    space: Space, entries: tuple[Entry, ...], runs: tuple[Report, ...]
) -> Findings:
    assignments = {f"s{i:03}": r for i, r in enumerate(space.generate())}
    scenarios = dict(zip(assignments, runs, strict=True))
    points = []
    highest = None
    for i, original in enumerate(entries):
        current = {k: r.entries[i] for k, r in scenarios.items()}
        verdicts = {k: e.verdict(scenarios[k].request) for k, e in current.items()}
        slo = robust(list(verdicts.values()))
        target = original.prediction.target
        if slo.state == "all_pass":
            highest = target.concurrency or target.arrival_rate_per_s
        base = quantities(original)
        rows = {k: quantities(e) for k, e in current.items()}
        keys = set(base).union(*rows.values()) | {
            "bound_per_s"
            if original.throughput_kind == "bound"
            else "throughput_per_s",
            "mean_ms",
            "p50_ms",
            "p95_ms",
            "failure_rate",
            "timeout_rate",
            "retry_amplification",
        }
        results = {
            key: analyze(space, {k: d.get(key) for k, d in rows.items()}, base.get(key))
            for key in sorted(keys)
        }
        candidates = {
            k: tuple(sorted(e.prediction.candidates)) for k, e in current.items()
        }
        known = {v for v in candidates.values() if v}
        migration = (
            "unsupported"
            if not known
            else "unknown"
            if not all(candidates.values())
            else "changed"
            if len(known) > 1
            else "tied"
            if len(next(iter(known))) > 1
            else "stable"
        )
        valid = sum(e.prediction.status == "predicted" for e in current.values())
        failures = sum(bool(e.error) for e in current.values())
        guards = sum(e.guarded for e in current.values())
        points.append(
            Point(
                valid=valid,
                failures=failures,
                guards=guards,
                abstentions=len(rows) - valid - failures - guards,
                slo=slo,
                verdicts=verdicts,
                migration=migration,
                candidates=candidates,
                responses=results,
            )
        )
    return Findings(
        assignments=assignments,
        points=tuple(points),
        highest_all_pass=highest,
        crossing=crossing([p.slo for p in points]),
    )
