"""Descriptive scoring for the registered empirical invoice pilot."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from math import isclose, sqrt
from statistics import fmean, median
from typing import Literal

from .pilot import Acceptance, PointSLO
from .schemas import Contract

type Decision = Literal["pass", "fail", "unknown"]
type Cell = tuple[str, int]
type Pair = tuple[str, int, int]
type Flags = tuple[bool, bool, bool]


def ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


class Error(Contract):
    signed: float
    absolute: float
    relative: float | None


def error(predicted: float, measured: float) -> Error:
    delta = predicted - measured
    return Error(
        signed=delta, absolute=abs(delta), relative=ratio(abs(delta), abs(measured))
    )


def aggregate(errors: Iterable[Error]) -> dict[str, float | int | None]:
    rows = list(errors)
    if not rows:
        return dict.fromkeys(
            (
                "count",
                "mae",
                "median_ae",
                "bias",
                "rmse",
                "median_rae",
                "zero_reference",
            )
        ) | {"count": 0, "zero_reference": 0}
    absolute = [row.absolute for row in rows]
    relative = [row.relative for row in rows if row.relative is not None]
    return {
        "count": len(rows),
        "mae": fmean(absolute),
        "median_ae": median(absolute),
        "bias": fmean(row.signed for row in rows),
        "rmse": sqrt(fmean(value**2 for value in absolute)),
        "median_rae": median(relative) if relative else None,
        "zero_reference": len(rows) - len(relative),
    }


def topology_mae(rows: dict[Pair, Error]) -> dict[str, float]:
    by_cell: dict[Cell, list[float]] = defaultdict(list)
    for (topology, concurrency, _), item in sorted(rows.items()):
        by_cell[topology, concurrency].append(item.absolute)
    by_topology: dict[str, list[float]] = defaultdict(list)
    for (topology, _), values in by_cell.items():
        by_topology[topology].append(fmean(values))
    return {topology: fmean(values) for topology, values in by_topology.items()}


def meets(value: float, minimum: float) -> bool:
    return value >= minimum or isclose(value, minimum, rel_tol=1e-12)


def primary(
    requested: set[Pair],
    observed: dict[Cell, float],
    baseline: dict[Pair, float],
    candidate: dict[Pair, float],
    rules: Acceptance,
) -> dict[str, object]:
    matched = sorted(
        k for k in requested if k[:2] in observed and k in baseline and k in candidate
    )
    left = topology_mae({k: error(baseline[k], observed[k[:2]]) for k in matched})
    right = topology_mae({k: error(candidate[k], observed[k[:2]]) for k in matched})
    n_req = Counter(t for t, _, _ in requested)
    counts = Counter(t for t, _, _ in matched)
    loads = {t: len({n for name, n, _ in matched if name == t}) for t in sorted(n_req)}
    adequate = (
        bool(requested)
        and meets(len(matched) / len(requested), rules.min_matched_fraction)
        and all(
            meets(counts[t] / n_req[t], rules.min_matched_fraction)
            and loads[t] >= rules.min_reference_points_per_topology
            for t in n_req
        )
    )
    b0 = fmean(left.values()) if left else None
    b4 = fmean(right.values()) if right else None
    improvement = b0 - b4 if b0 is not None and b4 is not None else None
    relative = (
        ratio(improvement, b0) if improvement is not None and b0 is not None else None
    )
    gain = sum(right[t] < left[t] for t in right)
    return {
        "requested": len(requested),
        "matched": len(matched),
        "coverage": ratio(len(matched), len(requested)),
        "matched_by_topology": dict(sorted(counts.items())),
        "loads_by_topology": loads,
        "b0_mae": b0,
        "b4_mae": b4,
        "absolute_improvement": improvement,
        "relative_improvement": relative,
        "b0_by_topology": left,
        "b4_by_topology": right,
        "topologies_with_gain": gain,
        "verdict": "inconclusive"
        if not adequate or relative is None
        else (
            "pass"
            if meets(relative, rules.min_relative_mae_reduction)
            and gain >= rules.min_topologies_with_gain
            else "fail"
        ),
    }


def bound_diagnostic(bound: float, measured: float) -> dict[str, float | bool | None]:
    return {
        "exceeded": measured > bound,
        "excess": max(0.0, measured - bound),
        "tightness": ratio(measured, bound),
    }


def criteria_flags(
    slo: PointSLO,
    *,
    eligible: bool,
    p95: float | None,
    failures: int,
    admitted: int,
    rejected: int,
    offered: int,
) -> Flags | None:
    if not eligible or p95 is None or not admitted or not offered:
        return None
    return (
        p95 > slo.latency_ms,
        failures / admitted > slo.workflow_failure,
        rejected / offered > slo.admission_rejection,
    )


def unanimous(states: Iterable[Decision], required: int) -> Decision:
    rows = list(states)
    if len(rows) == required and len(set(rows)) == 1:
        return rows[0]
    return "unknown"


class Joint(Contract):
    eligible: int
    latency: float | None = None
    failure: float | None = None
    rejection: float | None = None
    joint: float | None = None
    decision: Decision = "unknown"


def joint_slo(flags: Iterable[Flags | None], required: int, limit: float) -> Joint:
    rows = list(flags)
    eligible = [x for x in rows if x is not None]
    if len(rows) != required or len(eligible) != required:
        return Joint(eligible=len(eligible))
    rates = [sum(x[k] for x in eligible) / required for k in range(3)]
    joint = sum(any(x) for x in eligible) / required
    return Joint(
        eligible=required,
        latency=rates[0],
        failure=rates[1],
        rejection=rates[2],
        joint=joint,
        decision="fail" if joint > limit else "pass",
    )


def decision_scores(
    predicted: dict[Cell, Decision], observed: dict[Cell, Decision]
) -> dict[str, object]:
    counts = {
        f"{p}/{r}": 0
        for p in ("pass", "fail", "unknown")
        for r in ("pass", "fail", "unknown")
    }
    false_safe_cells = []
    for cell, reference in sorted(observed.items()):
        decision = predicted.get(cell, "unknown")
        counts[f"{decision}/{reference}"] += 1
        if (decision, reference) == ("pass", "fail"):
            false_safe_cells.append(cell)
    pp, pf, fp, ff = (
        counts[k] for k in ("pass/pass", "pass/fail", "fail/pass", "fail/fail")
    )
    passes = pp + fp + counts["unknown/pass"]
    failures = pf + ff + counts["unknown/fail"]
    unknown_pred = sum(n for k, n in counts.items() if k.startswith("unknown/"))
    return {
        "cells": len(observed),
        "counts": counts,
        "false_safe_cells": false_safe_cells,
        "observed_pass": passes,
        "observed_fail": failures,
        "evaluable_predicted_passes": pp + pf,
        "false_safe": pf,
        "false_safe_fraction": ratio(pf, pp + pf),
        "missed_violation": ratio(pf, failures),
        "false_alarm": fp,
        "false_alarm_fraction": ratio(fp, passes),
        "decision_coverage": ratio(pp + pf + fp + ff, passes + failures),
        "all_cell_coverage": ratio(len(observed) - unknown_pred, len(observed)),
        "abstention_fraction": ratio(unknown_pred, len(observed)),
        "unresolved_reference_fraction": ratio(
            len(observed) - passes - failures, len(observed)
        ),
    }


def operational(
    predicted: dict[Cell, Decision], observed: dict[Cell, Decision], a: Acceptance
) -> dict[str, object]:
    scores = decision_scores(predicted, observed)
    known = [
        (predicted.get(k, "unknown"), r) for k, r in observed.items() if r != "unknown"
    ]
    passes = sum(r == "pass" for _, r in known)
    failures = len(known) - passes
    pass_support = sum(p == "pass" for p, _ in known)
    coverage = ratio(sum(p != "unknown" for p, _ in known), len(known))
    sufficient = (
        passes >= a.min_resolved_passes
        and failures >= a.min_resolved_failures
        and pass_support >= a.min_evaluable_predicted_passes
    )
    verdict = "inconclusive"
    if sufficient:
        verdict = (
            "pass"
            if coverage is not None
            and meets(coverage, a.min_decision_coverage)
            and scores["false_safe"] == 0
            else "fail"
        )
    return {**scores, "verdict": verdict}


def crossing(points: dict[int, Decision]) -> dict[str, object]:
    passes = [n for n, s in points.items() if s == "pass"]
    fails = [n for n, s in points.items() if s == "fail"]
    unknown = sorted(n for n, s in points.items() if s == "unknown")
    last_pass, first_fail = max(passes, default=None), min(fails, default=None)
    if last_pass is not None and first_fail is not None and last_pass > first_fail:
        status = "non_monotonic"
    elif unknown or not points:
        status = "incomplete"
    elif not fails:
        status = "right_censored"
    elif not passes:
        status = "left_censored"
    else:
        status = "bracketed"
    return {
        "status": status,
        "highest_tested_pass": last_pass,
        "first_tested_failure": first_fail,
        "unknown": unknown,
        "bracket": (last_pass, first_fail) if status == "bracketed" else None,
    }


def compare_crossings(
    predicted: dict[int, Decision], observed: dict[int, Decision]
) -> dict[str, object]:
    before, after = crossing(predicted), crossing(observed)
    resolved = {"left_censored", "bracketed"}
    if before["status"] in resolved and after["status"] in resolved:
        match = (
            "match"
            if before["first_tested_failure"] == after["first_tested_failure"]
            else "different"
        )
    else:
        match = "unresolved"
    return {"prediction": before, "reference": after, "first_failure_comparison": match}
