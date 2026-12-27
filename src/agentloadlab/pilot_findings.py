"""Offline analysis of sealed predictions and independent fixture slots."""

import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean, median
from tempfile import NamedTemporaryFile
from time import perf_counter
from typing import TypedDict

from .manifests import write_record
from .pilot import Protocol, min_terminals
from .pilot_run import (
    Benchmark,
    PredictionRecord,
    SlotResult,
    assert_sealed,
    file_sizes,
    read_slot,
)
from .pilot_scoring import (
    Cell,
    Decision,
    Error,
    Pair,
    aggregate,
    bound_diagnostic,
    compare_crossings,
    crossing,
    decision_scores,
    error,
    operational,
    primary,
    ratio,
    topology_mae,
    unanimous,
)
from .schemas import Contract


class Reference(TypedDict):
    decision: Decision
    throughput: float | None
    mean_ms: float | None
    p95_ms: float | None
    throughput_repetitions: list[float]
    statuses: list[str]
    replay: list[dict[str, object]]


class Scored(TypedDict):
    query: str
    method: str
    regime: str
    size: int | None
    topology: str
    concurrency: int
    batch: int
    status: str
    reasons: tuple[str, ...]
    declared_assumptions: tuple[str, ...]
    throughput: float | None
    throughput_kind: str
    mean_ms: float | None
    p95_ms: float | None
    numerical_error: Error | None
    mean_error: Error | None
    p95_error: Error | None
    bound: dict[str, float | bool | None] | None
    seconds: float
    verdict: Decision
    modeled_joint: float | None
    modeled_marginal: dict[str, float | None]


class Runtime(Contract):
    scoring_s: float
    raw_bytes: int
    compressed_bytes: int


def reference_rows(
    root: Path, bench: Benchmark, protocol: Protocol
) -> tuple[dict[Cell, Reference], tuple[SlotResult, ...]]:
    slots = tuple(read_slot(root, bench, s, protocol) for s in bench.slots)
    groups: dict[Cell, list[SlotResult]] = defaultdict(list)
    for result in slots:
        if result.slot.phase == "reference":
            groups[result.slot.topology, result.slot.concurrency].append(result)
    refs: dict[Cell, Reference] = {}
    required = protocol.design.reference_repetitions if bench.mode == "formal" else 1
    for cell, results in sorted(groups.items()):
        eligible = [r.measurement for r in results if r.measurement is not None]
        rates = [m.throughput for m in eligible]
        complete = len(eligible) == required and len(results) == required
        tails = complete and all(
            not m.unresolved and m.terminals >= min_terminals(protocol)
            for m in eligible
        )
        means = [m.mean_ms for m in eligible if m.mean_ms is not None]
        p95s = [m.p95_ms for m in eligible if m.p95_ms is not None]
        states = [
            m.verdict(protocol) if m else "unknown"
            for m in (r.measurement for r in results)
        ]
        refs[cell] = {
            "decision": unanimous(states, required),
            "throughput": median(rates) if complete else None,
            "mean_ms": median(means) if tails and len(means) == required else None,
            "p95_ms": median(p95s) if tails and len(p95s) == required else None,
            "throughput_repetitions": rates,
            "statuses": [r.status for r in results],
            "replay": [
                {
                    "seed": slot.slot.seed,
                    "status": slot.status,
                    "decision": state,
                    "cohort": slot.measurement.model_dump(mode="json")
                    if slot.measurement
                    else None,
                }
                for slot, state in zip(results, states, strict=True)
            ],
        }
    return refs, slots


def matched_error(value: float | None, reference: float | None) -> Error | None:
    return (
        error(value, reference) if value is not None and reference is not None else None
    )


def score_row(record: PredictionRecord, ref: Reference, protocol: Protocol) -> Scored:
    q = record.query
    e = record.result
    p = e.prediction
    # A horizon reached after exhausting the offer budget is not a
    # forecast for the requested population throughout the window.
    cap = protocol.budget.max_offers_per_realization
    capped = bool(protocol.workflow_families) and (
        (p.replay is not None and p.replay.offered >= cap)
        or (
            p.monte_carlo is not None
            and any(r.counts["offered"] >= cap for r in p.monte_carlo.repetitions)
        )
    )
    x = p.throughput_per_s if not capped else None
    measured = ref["throughput"]
    failure = (
        "execution_failure"
        if e.error
        else "guard_termination"
        if e.guarded or capped
        else p.status
    )
    # Pooled censored means are retained as model output but withheld for
    # comparison to complete empirical tails. B1 mean describes calibration.
    terminal_support = not (
        p.replay
        and (
            p.replay.incomplete
            or p.replay.cancelled
            or p.replay.timed_out
            or p.replay.latency_samples < min_terminals(protocol)
        )
        or p.monte_carlo
        and any(
            any(r.counts[k] for k in ("incomplete", "cancelled", "timed_out"))
            or r.counts["successful"] + r.counts["failed"] < min_terminals(protocol)
            for r in p.monte_carlo.repetitions
        )
    )
    latency = not capped and terminal_support and q.method in ("B2", "B3", "B4")
    return {
        "query": q.key,
        "method": q.method,
        "regime": q.regime,
        "size": q.size,
        "topology": q.topology,
        "concurrency": q.concurrency,
        "batch": q.batch,
        "status": failure,
        "reasons": (*p.reasons, "offer_budget_exhausted") if capped else p.reasons,
        "declared_assumptions": p.assumptions,
        "throughput": x,
        "throughput_kind": e.throughput_kind,
        "mean_ms": p.mean_ms,
        "p95_ms": p.p95_ms,
        "numerical_error": matched_error(x, measured) if q.method != "B1" else None,
        "mean_error": matched_error(p.mean_ms, ref["mean_ms"]) if latency else None,
        "p95_error": matched_error(p.p95_ms, ref["p95_ms"]) if latency else None,
        "bound": bound_diagnostic(x, measured)
        if q.method == "B1" and x is not None and measured is not None
        else None,
        "seconds": e.seconds,
        "verdict": record.slo.decision,
        "modeled_joint": record.slo.joint,
        "modeled_marginal": {
            "latency": record.slo.latency,
            "failure": record.slo.failure,
            "rejection": record.slo.rejection,
        },
    }


def cell(row: Scored) -> Cell:
    return row["topology"], row["concurrency"]


def pair(row: Scored) -> Pair:
    return row["topology"], row["concurrency"], row["batch"]


def numeric(rows: list[Scored]) -> dict[str, object]:
    throughput = [x for row in rows if (x := row["numerical_error"]) is not None]
    mean = [x for row in rows if (x := row["mean_error"]) is not None]
    p95 = [x for row in rows if (x := row["p95_error"]) is not None]
    support = sum(row["throughput"] is not None for row in rows)
    by_topology = topology_mae(
        {
            pair(row): item
            for row in rows
            if (item := row["numerical_error"]) is not None
        }
    )
    limits = [b for r in rows if (b := r["bound"]) is not None]
    stats = Counter(row["status"] for row in rows)
    abstentions = sum(
        stats[k]
        for k in (
            "insufficient_data",
            "non_identifiable",
            "outside_validated_domain",
            "abstained",
        )
    )
    return {
        "queries": len(rows),
        "support": support,
        "coverage": ratio(support, len(rows)),
        "abstentions": abstentions,
        "abstention_fraction": ratio(abstentions, len(rows)),
        "status": dict(sorted(stats.items())),
        "seconds": sum(r["seconds"] for r in rows),
        "throughput_error": aggregate(throughput),
        "throughput_mae_by_topology": by_topology,
        "macro_throughput_mae": fmean(by_topology.values()) if by_topology else None,
        "mean_latency_error": aggregate(mean),
        "p95_error": aggregate(p95),
        "bounds": {
            "matched": len(limits),
            "exceedances": sum(bool(x["exceeded"]) for x in limits),
            "exceedance_fraction": ratio(
                sum(bool(x["exceeded"]) for x in limits), len(limits)
            ),
            "mean_excess": fmean(float(x["excess"] or 0) for x in limits)
            if limits
            else None,
            "median_tightness": median(
                float(v) for x in limits if (v := x["tightness"]) is not None
            )
            if any(x["tightness"] is not None for x in limits)
            else None,
        }
        if rows and rows[0]["method"] == "B1"
        else None,
    }


def decisions(
    rows: list[Scored], observed: dict[Cell, Decision], batches: int
) -> dict[Cell, Decision]:
    grouped: dict[Cell, list[Decision]] = defaultdict(list)
    for row in rows:
        grouped[cell(row)].append(row["verdict"])
    return {key: unanimous(grouped[key], batches) for key in observed}


def paired(
    rows: list[Scored], methods: tuple[str, ...], arm: str, size: int
) -> dict[str, object]:
    pieces = {
        m: {
            pair(r): e
            for r in rows
            if r["method"] == m
            and r["regime"] == arm
            and r["size"] == size
            and (e := r["numerical_error"]) is not None
        }
        for m in methods
    }
    keys = set.intersection(*map(set, pieces.values()))
    return {
        "matched": len(keys),
        "reference_cells": len({k[:2] for k in keys}),
        "by_method": {
            m: {
                "macro_by_topology": topology_mae({k: values[k] for k in keys}),
                "errors": aggregate(values[k] for k in sorted(keys)),
            }
            for m, values in pieces.items()
        },
    }


def generalization_findings(
    bench: Benchmark,
    protocol: Protocol,
    records: tuple[PredictionRecord, ...],
    refs: dict[Cell, Reference],
    slots: tuple[SlotResult, ...],
    scored: list[Scored],
) -> dict[str, object]:
    groups: dict[tuple[str, str, str], list[Scored]] = defaultdict(list)
    strata: dict[tuple[str, str, str, int], list[Scored]] = defaultdict(list)
    primary_rows = []
    cases = []
    for record, row in zip(records, scored, strict=True):
        query = record.query
        arm = query.trace_arm or query.regime
        family = protocol.workflow_families[query.topology]
        groups[family, arm, query.method].append(row)
        groups["all", arm, query.method].append(row)
        strata[query.topology, arm, query.method, query.concurrency].append(row)
        if query.trace_arm is None:
            primary_rows.append(row)
        cases.append(
            {
                **row,
                "trace_arm": query.trace_arm,
                **{
                    name: value.model_dump(mode="json") if value else None
                    for name, value in (
                        ("numerical_error", row["numerical_error"]),
                        ("mean_error", row["mean_error"]),
                        ("p95_error", row["p95_error"]),
                    )
                },
            }
        )

    matches = {}
    for family in ("all", *sorted(set(protocol.workflow_families.values()))):
        pieces = {
            method: {
                pair(row): value
                for row in primary_rows
                if row["method"] == method
                and (
                    family == "all"
                    or protocol.workflow_families[row["topology"]] == family
                )
                and (value := row["numerical_error"]) is not None
            }
            for method in ("B0", "B3", "B4")
        }
        for method, comparison in (("B3", "B0"), ("B4", "B0"), ("B4", "B3")):
            keys = sorted(pieces[comparison].keys() & pieces[method].keys())
            matches[f"{family}.{method}_vs_{comparison}"] = {
                "matched": len(keys),
                "reference_cells": len({key[:2] for key in keys}),
                **{
                    m: aggregate(pieces[m][key] for key in keys)
                    for m in (comparison, method)
                },
            }

    return {
        "protocol": bench.protocol,
        "mode": bench.mode,
        "workflow_families": protocol.workflow_families,
        "declarations": {
            key: value.model_dump(mode="json")
            for key, value in bench.declarations.items()
        },
        "matched_throughput": matches,
        "estimator_comparison": [
            {
                "family": family,
                "arm": arm,
                "method": method,
                **numeric(rows),
                "reasons": dict(
                    sorted(
                        Counter(
                            reason for row in rows for reason in row["reasons"]
                        ).items()
                    )
                ),
            }
            for (family, arm, method), rows in sorted(groups.items())
        ],
        "strata": [
            {
                "topology": topology,
                "arm": arm,
                "method": method,
                "concurrency": n,
                **numeric(rows),
            }
            for (topology, arm, method, n), rows in sorted(strata.items())
        ],
        "references": [
            {"topology": topology, "concurrency": n, **ref}
            for (topology, n), ref in refs.items()
        ],
        "cases": cases,
        "slot_ledger": [slot.model_dump(mode="json") for slot in slots],
        "fixture_seconds": sum(slot.elapsed_s for slot in slots),
        "prediction_seconds": sum(row["seconds"] for row in scored),
    }


def findings(
    root: Path,
    bench: Benchmark,
    protocol: Protocol,
    records: tuple[PredictionRecord, ...],
) -> dict[str, object]:
    assert_sealed(root, bench)
    refs, slots = reference_rows(root, bench, protocol)
    scored = [
        score_row(r, refs[r.query.topology, r.query.concurrency], protocol)
        for r in records
    ]
    if protocol.workflow_families:
        return generalization_findings(bench, protocol, records, refs, slots, scored)
    acceptance = protocol.acceptance
    assert acceptance is not None
    arms: dict[tuple[str, str, int | None], list[Scored]] = defaultdict(list)
    strata: dict[tuple[str, str, int | None, str, int], list[Scored]] = defaultdict(
        list
    )
    by_topology: dict[tuple[str, str, int | None, str], list[Scored]] = defaultdict(
        list
    )
    for row in scored:
        key = (row["method"], row["regime"], row["size"])
        arms[key].append(row)
        strata[(*key, row["topology"], row["concurrency"])].append(row)
        by_topology[(*key, row["topology"])].append(row)
    observed = {k: r["decision"] for k, r in refs.items()}
    measures = {k: v for k, r in refs.items() if (v := r["throughput"]) is not None}
    required = protocol.design.calibration_batches if bench.mode == "formal" else 1
    b4 = arms["B4", "gray", 25]
    lead = primary(
        {pair(r) for r in b4},
        measures,
        {
            pair(r): v
            for r in arms["B0", "black", None]
            if (v := r["throughput"]) is not None
        },
        {pair(r): v for r in b4 if (v := r["throughput"]) is not None},
        acceptance,
    )
    predicted = decisions(b4, observed, required)
    operational_result = operational(predicted, observed, acceptance)
    types = sorted({k[0] for k in refs})
    ref_counts = {
        t: sum(
            name == t and refs[name, n]["throughput"] is not None and state != "unknown"
            for (name, n), state in observed.items()
        )
        for t in types
    }
    measurement_ok = (
        bool(ref_counts)
        and min(ref_counts.values()) >= acceptance.min_reference_points_per_topology
    )

    def complete(phase: str) -> int:
        return sum(
            row.status == "complete" and row.slot.phase == phase for row in slots
        )

    result_verdict = "INCONCLUSIVE"
    if not any(r.status == "complete" for r in slots if r.slot.phase == "reference"):
        result_verdict = "REVISE"
    elif (
        lead["verdict"] == "fail"
        or lead["verdict"] == "pass"
        and operational_result["verdict"] == "fail"
    ):
        result_verdict = "NO-GO"
    elif (
        lead["verdict"] == "pass"
        and operational_result["verdict"] == "pass"
        and measurement_ok
    ):
        result_verdict = "GO"
    if bench.mode == "development":
        result_verdict = "DEVELOPMENT ONLY"
    elif protocol.design.fixture_cap == 32:
        # Follow-up evaluates the operational gate. The original numerical
        # verdict stays attached to its original experiment.
        result_verdict = (
            "NO-GO"
            if operational_result["verdict"] == "fail"
            else "GO"
            if operational_result["verdict"] == "pass" and measurement_ok
            else "INCONCLUSIVE"
        )
    report_rows = []
    for (method, arm, size), group in sorted(arms.items()):
        cell_decisions = decisions(group, observed, required)
        report_rows.append(
            {
                "method": method,
                "regime": arm,
                "size": size,
                **numeric(group),
                "decisions": decision_scores(cell_decisions, observed),
                "first_crossing": {
                    t: crossing(
                        {n: v for (name, n), v in cell_decisions.items() if t == name}
                    )
                    for t in types
                },
            }
        )
    information = []
    for m in ("B2", "B3", "B4"):
        for s in protocol.design.calibration_sizes:
            by_arm = {
                a: {
                    pair(r): e
                    for r in arms[m, a, s]
                    if (e := r["numerical_error"]) is not None
                }
                for a in protocol.regimes
            }
            common = sorted(set(by_arm["black"]) & set(by_arm["gray"]))
            information.append(
                {
                    "method": m,
                    "size": s,
                    "matched": len(common),
                    "arms": {
                        a: aggregate(table[k] for k in common)
                        for a, table in by_arm.items()
                    },
                }
            )
    result: dict[str, object] = {
        "schema_version": "1.0",
        "mode": bench.mode,
        "protocol": bench.protocol,
        "verdict": result_verdict,
        "research_question": "Can sparse invoice workflow traces support higher-load predictions within the same topology?",
        "primary": lead,
        "operational": operational_result,
        "measurement": {
            "eligible_resolved_cells_by_topology": ref_counts,
            "adequate": measurement_ok,
        },
        "gates": {
            "engineering": "review recorded failures and development controls",
            "integrity": "prediction seal and identities verified",
            "numerical": lead["verdict"],
            "operational": operational_result["verdict"],
            "feasibility": "complete"
            if all(r.status == "complete" for r in slots)
            else "incomplete",
            "broader_workloads": "requires independent acceptance review",
        },
        "reference_cells": len(refs),
        "calibration_collections": complete("calibration"),
        "reference_runs": complete("reference"),
        "audit_runs": complete("audit"),
        "fixture_seconds": sum(r.elapsed_s for r in slots),
        "max_loop_lag_ms": max(
            (r.measurement.max_loop_lag_ms for r in slots if r.measurement),
            default=None,
        ),
        "loop_lag_flagged_slots": [
            r.slot.identity
            for r in slots
            if r.measurement
            and r.measurement.max_loop_lag_ms > protocol.measurement.lag_review_ms
        ],
        "prediction_seconds": sum(r.result.seconds for r in records),
        "b4_realizations": sum(
            r.result.prediction.monte_carlo.requested
            for r in records
            if r.result.prediction.monte_carlo
        ),
        "estimator_comparison": report_rows,
        "matched_resource_predictors": {
            f"{a}.{s}": paired(scored, ("B2", "B3", "B4"), a, s)
            for a in protocol.regimes
            for s in protocol.design.calibration_sizes
        },
        "information_comparison": information,
        "calibration_sensitivity": [
            {"method": m, "regime": a, "size": s, "topology": t, **numeric(rows)}
            for (m, a, s, t), rows in sorted(by_topology.items())
        ],
        "strata": [
            {
                "method": m,
                "regime": a,
                "size": s,
                "topology": t,
                "concurrency": n,
                **numeric(rows),
            }
            for (m, a, s, t, n), rows in sorted(strata.items())
        ],
        "references": [
            {"topology": t, "concurrency": n, **v} for (t, n), v in refs.items()
        ],
        "reference_crossings": {
            t: crossing({n: v for (name, n), v in observed.items() if t == name})
            for t in types
        },
        "registered_decisions": [
            {
                "topology": t,
                "concurrency": n,
                "prediction": v,
                "reference": observed[t, n],
            }
            for (t, n), v in predicted.items()
        ],
        "cases": [
            {
                **r,
                "numerical_error": r["numerical_error"].model_dump()
                if r["numerical_error"]
                else None,
                "mean_error": r["mean_error"].model_dump() if r["mean_error"] else None,
                "p95_error": r["p95_error"].model_dump() if r["p95_error"] else None,
            }
            for r in scored
        ],
        "slot_ledger": [s.model_dump(mode="json") for s in slots],
    }
    if protocol.design.fixture_cap == 32:
        comparator_states = {
            "B3": decisions(arms["B3", "gray", 25], observed, required),
            "B4": predicted,
        }
        result["research_question"] = (
            "Can the existing predictors identify the first tested SLO violation?"
        )
        result["operating_points"] = [
            {
                "topology": name,
                "concurrency": n,
                "observed": reference,
                "forecast": {
                    method: {
                        "decision": cell_states[name, n],
                        "p95_ms_by_batch": {
                            str(r["batch"]): r["p95_ms"]
                            for r in arms[method, "gray", 25]
                            if cell(r) == (name, n)
                        },
                        "throughput_by_batch": {
                            str(r["batch"]): r["throughput"]
                            for r in arms[method, "gray", 25]
                            if cell(r) == (name, n)
                        },
                    }
                    for method, cell_states in comparator_states.items()
                },
            }
            for (name, n), reference in refs.items()
        ]
        result["operational_comparators"] = {
            method: {
                "decisions": decision_scores(states, observed),
                "false_alarm_cells": [
                    key
                    for key, state in states.items()
                    if state == "fail" and observed[key] == "pass"
                ],
                "crossings": {
                    t: compare_crossings(
                        {n: state for (name, n), state in states.items() if t == name},
                        {
                            n: state
                            for (name, n), state in observed.items()
                            if t == name
                        },
                    )
                    for t in types
                },
            }
            for method, states in comparator_states.items()
        }
    return result


def atomic_text(path: Path, value: str) -> None:
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def fmt(value: object) -> str:
    return (
        "—"
        if value is None
        else f"{value:.4g}"
        if isinstance(value, float)
        else str(value)
    )


def write_findings(
    root: Path,
    bench: Benchmark,
    protocol: Protocol,
    records: tuple[PredictionRecord, ...],
) -> None:
    started = perf_counter()
    payload = findings(root, bench, protocol, records)
    # JSON round-trip gives the render step a simple archival representation.
    data = json.dumps(payload, allow_nan=False, indent=2)
    atomic_text(root / "findings.json", data)
    render = json.loads(data)
    scoring = perf_counter() - started
    raw, compressed = file_sizes(root)
    budget_limit = (
        protocol.budget.max_compressed_bytes if bench.mode == "formal" else 150_000_000
    )
    if compressed > budget_limit:
        raise ValueError("recorded artifacts exceed compressed storage limit")
    write_record(
        root / "runtime.json",
        Runtime(scoring_s=scoring, raw_bytes=raw, compressed_bytes=compressed),
    )
    if protocol.workflow_families:
        atomic_text(
            root / "REPORT.md",
            f"# Workflow generalization ({bench.mode})\n\n"
            f"Fixture {render['fixture_seconds']:.2f} s, prediction {render['prediction_seconds']:.2f} s.\n\n"
            "See findings.json for matched errors, coverage and per-operating-point results.\n",
        )
        return
    acceptance = protocol.acceptance
    assert acceptance is not None
    lines = [
        "# Invoice pilot research report"
        if bench.mode == "formal"
        else "# Invoice pilot rehearsal",
        "",
        f"**{render['verdict']}**. Protocol `{bench.protocol}`.",
        "",
        render["research_question"],
        "",
        f"Calibration collections {render['calibration_collections']}, reference runs {render['reference_runs']}, audit runs {render['audit_runs']}.",
        f"Fixture elapsed {render['fixture_seconds']:.2f} s, prediction computation {render['prediction_seconds']:.2f} s, scoring {scoring:.2f} s.",
        f"Compressed artifacts {compressed:,} bytes and temporary raw files {raw:,} bytes before the report metadata.",
        f"Maximum event-loop lag {fmt(render['max_loop_lag_ms'])} ms.",
        "",
        "## Estimator comparison",
        "",
        "| Estimator | Regime | N sample | Coverage | Throughput MAE | Median RAE | Mean latency AE | P95 AE | seconds |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in render["estimator_comparison"]:
        values = (
            r["method"],
            r["regime"],
            r["size"],
            r["coverage"],
            r["macro_throughput_mae"],
            r["throughput_error"]["median_rae"],
            r["mean_latency_error"]["mae"],
            r["p95_error"]["mae"],
            r["seconds"],
        )
        lines.append("| " + " | ".join(map(fmt, values)) + " |")
    lead = render["primary"]
    lines.extend(
        [
            "",
            "## Primary comparison",
            "",
            f"Matched pairs {lead['matched']} / {lead['requested']}; B0 macro MAE {fmt(lead['b0_mae'])}; B4 macro MAE {fmt(lead['b4_mae'])}.",
            f"Absolute gain {fmt(lead['absolute_improvement'])} workflows/s. Relative gain {fmt(lead['relative_improvement'])}.",
            f"Gate status {lead['verdict']}.",
            "The contrast changes both estimator and available infrastructure information.",
            "",
            "## Tested reference and SLO decisions",
            "",
            "| Topology | Concurrency | Measured workflows/s | B6 | B4 gray size 25 |",
            "|---|---:|---:|---|---|",
        ]
    )
    for ref, d in zip(
        render["references"], render["registered_decisions"], strict=True
    ):
        lines.append(
            f"| {ref['topology']} | {ref['concurrency']} | {fmt(ref['throughput'])} | {ref['decision']} | {d['prediction']} |"
        )
    op = render["operational"]
    lines.extend(
        [
            "",
            "## Calibration-size sensitivity",
            "",
            "| Size | Estimator | Arm | Topology | Throughput MAE | Coverage |",
            "|---:|---|---|---|---:|---:|",
        ]
    )
    for r in render["calibration_sensitivity"]:
        if r["size"] is not None:
            lines.append(
                f"| {r['size']} | {r['method']} | {r['regime']} | {r['topology']} | {fmt(r['macro_throughput_mae'])} | {fmt(r['coverage'])} |"
            )
    lines.extend(
        [
            "",
            "## Expected and measured throughput",
            "",
            "| Topology | N | B6 | B0 | B2 gray | B3 gray | B4 gray |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for ref in render["references"]:
        measured = ref["throughput"]
        forecast_values = [ref["topology"], str(ref["concurrency"]), fmt(measured)]
        for m in ("B0", "B2", "B3", "B4"):
            forecasts = [
                r["throughput"]
                for r in render["cases"]
                if r["method"] == m
                and r["topology"] == ref["topology"]
                and r["concurrency"] == ref["concurrency"]
                and r["throughput"] is not None
                and (m == "B0" or r["size"] == 25 and r["regime"] == "gray")
            ]
            mean = fmean(forecasts) if forecasts else None
            forecast_values.append(
                f"{mean:.2f} ({mean - measured:+.2f})"
                if mean is not None and measured is not None
                else fmt(mean)
            )
        lines.append("| " + " | ".join(forecast_values) + " |")
    lines.extend(
        [
            "",
            "Forecast cells show batch means and signed error in workflows/s when supported.",
            "",
            "## SLO decisions",
            "",
            "| Estimator | Regime | Size | B6 pass | B6 fail | Predicted pass | Predicted fail | Unknown | False-safe | Coverage |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in render["estimator_comparison"]:
        d = r["decisions"]
        states = [
            sum(n for k, n in d["counts"].items() if k.startswith(s + "/"))
            for s in ("pass", "fail", "unknown")
        ]
        decision_values = [
            r["method"],
            r["regime"],
            r["size"],
            d["observed_pass"],
            d["observed_fail"],
            *states,
            d["false_safe"],
            d["decision_coverage"],
        ]
        lines.append("| " + " | ".join(map(fmt, decision_values)) + " |")
    lines.extend(
        [
            "",
            "## Acceptance checks",
            "",
            "| Criterion | Threshold | Observed | Assessment |",
            "|---|---|---|---|",
            f"| Resolved cells | {acceptance.min_reference_points_per_topology} per topology | {render['measurement']['eligible_resolved_cells_by_topology']} | {'pass' if render['measurement']['adequate'] else 'inconclusive'} |",
            f"| Matched support | ≥{acceptance.min_matched_fraction:.0%} overall and per topology | {fmt(lead['coverage'])} | {lead['verdict']} |",
            f"| MAE reduction | ≥{acceptance.min_relative_mae_reduction:.0%} and gain in {acceptance.min_topologies_with_gain} topologies | {fmt(lead['relative_improvement'])} | {lead['verdict']} |",
            f"| Operational | Diversity, decision coverage and zero false-safe | {op['observed_pass']} pass, {op['observed_fail']} fail, {op['false_safe']} false-safe | {op['verdict']} |",
            "",
            "## Main unsupported and failed cases",
            "",
            "| Method | Arm | Expected | Observed | Cases | Evidence to check |",
            "|---|---|---|---|---:|---|",
        ]
    )
    failures = Counter(
        (r["method"], r["regime"], r["status"], tuple(r["reasons"]))
        for r in render["cases"]
        if r["status"] != "predicted"
    )
    for (method, arm, status, reasons), count in sorted(failures.items()):
        lines.append(
            f"| {method} | {arm} | Qualified prediction or abstention | {status} | {count} | {', '.join(reasons) or 'Inspect guard or execution ledger'} |"
        )
    lines.extend(
        [
            "",
            (
                f"Operational verdict {op['verdict']}. Resolved reference passes {op['observed_pass']}, failures {op['observed_fail']}, "
                f"evaluable predicted passes {op['evaluable_predicted_passes']}, false-safe {op['false_safe']}, coverage {fmt(op['decision_coverage'])}."
            ),
            "",
            "Crossings and non-monotonicity are recorded per topology and arm in findings.json.",
            "The case ledger preserves abstentions, unsupported metrics and empirical repetition variability.",
            "B1 diagnostics concern duration-proxy resource bounds and finite-window exceedances.",
            "Local closed-loop results provide evidence for the registered synthetic graph and operating grid.",
            "Report reproduction uses the offline inspect action on this directory and the matching protocol.",
        ]
    )
    if protocol.design.fixture_cap == 32:
        lines.extend(
            [
                "",
                "## Operational follow-up grid",
                "",
                "| Topology | N | B6 workflows/s | B6 P95 ms | B6 | B3 P95 ms by batch | B3 | B4 P95 ms by batch | B4 |",
                "|---|---:|---:|---:|---|---|---|---|---|",
            ]
        )
        for row in render["operating_points"]:
            ref = row["observed"]
            fields = [
                row["topology"],
                str(row["concurrency"]),
                fmt(ref["throughput"]),
                fmt(ref["p95_ms"]),
                ref["decision"],
            ]
            for method in ("B3", "B4"):
                forecast = row["forecast"][method]
                fields.extend(
                    (
                        ", ".join(fmt(v) for v in forecast["p95_ms_by_batch"].values()),
                        forecast["decision"],
                    )
                )
            lines.append("| " + " | ".join(fields) + " |")
        lines.extend(
            [
                "",
                "## First tested failures",
                "",
                "| Method | Topology | Reference status | Reference first failure | Predicted status | Predicted first failure | Agreement |",
                "|---|---|---|---:|---|---:|---|",
            ]
        )
        for method, evidence in render["operational_comparators"].items():
            for name, row in evidence["crossings"].items():
                ref, pred = row["reference"], row["prediction"]
                lines.append(
                    "| "
                    + " | ".join(
                        map(
                            fmt,
                            (
                                method,
                                name,
                                ref["status"],
                                ref["first_tested_failure"],
                                pred["status"],
                                pred["first_tested_failure"],
                                row["first_failure_comparison"],
                            ),
                        )
                    )
                    + " |"
                )
            lines.append(
                f"\n{method} false-safe cells {evidence['decisions']['false_safe_cells']} and false-alarm cells {evidence['false_alarm_cells']}."
            )
    atomic_text(root / "REPORT.md", "\n".join(lines) + "\n")
