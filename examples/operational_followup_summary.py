"""Reduce verified follow-up findings to shareable operational tables."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean, median
from typing import Any

from agentloadlab.config import config_hash
from agentloadlab.pilot import Protocol, plan


def paired_mae(rows: list[dict[str, Any]], error_key: str) -> dict[str, Any]:
    arms = {
        method: {
            (r["topology"], r["concurrency"], r["batch"]): r[error_key]["absolute"]
            for r in rows
            if r["method"] == method and r[error_key] is not None
        }
        for method in ("B3", "B4")
    }
    common = sorted(arms["B3"].keys() & arms["B4"].keys())
    scores = {}
    for method, errors in arms.items():
        by_cell: dict[tuple[str, int], list[float]] = defaultdict(list)
        for topology, n, batch in common:
            by_cell[topology, n].append(errors[topology, n, batch])
        by_topology: dict[str, list[float]] = defaultdict(list)
        for (topology, _), values in by_cell.items():
            by_topology[topology].append(fmean(values))
        macro = {topology: fmean(values) for topology, values in by_topology.items()}
        scores[method] = {
            "by_topology": macro,
            "macro_mae": fmean(macro.values()) if macro else None,
        }
    return {
        "pairs": len(common),
        "cells": len({key[:2] for key in common}),
        "estimators": scores,
    }


def compact(data: dict[str, Any], protocol: Protocol) -> dict[str, Any]:
    inventory = plan(protocol)
    if (
        data["mode"] != "formal"
        or data["protocol"] != config_hash(protocol)
        or protocol.design.fixture_cap != 32
        or len(data["slot_ledger"]) != inventory.total_fixture_runs
        or len(data["cases"]) != inventory.predictions
    ):
        raise ValueError(
            "complete ledger for the registered operational follow-up required"
        )
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    quality = []
    for row in data["slot_ledger"]:
        slot, timing, m = row["slot"], row.get("timing"), row["measurement"]
        counts[slot["phase"]][row["status"]] += 1
        quality.append(
            {
                **{
                    k: slot[k]
                    for k in ("phase", "topology", "concurrency", "block", "audit_of")
                },
                "status": row["status"],
                "reason": row["reason"],
                "elapsed_s": row["elapsed_s"],
                "utc_elapsed_s": (timing["utc_end_ns"] - timing["utc_start_ns"]) / 1e9
                if timing
                else None,
                "clock_disagreement_ms": abs(
                    (timing["utc_end_ns"] - timing["utc_start_ns"])
                    - (timing["monotonic_end_ns"] - timing["monotonic_start_ns"])
                )
                / 1e6
                if timing
                else None,
                "terminals": m["terminals"] if m else None,
                "unresolved": m["unresolved"] if m else None,
                "spill_workflows": m["spill_workflows"] if m else None,
                "spill_attempts": m["spill_attempts"] if m else None,
                "max_loop_lag_ms": m["max_loop_lag_ms"] if m else None,
                "successes_in_window": m["exposure"]["successes"] if m else None,
                "p95_ms": m["p95_ms"] if m else None,
            }
        )

    cells = []
    for row in data["operating_points"]:
        t, n, ref = row["topology"], row["concurrency"], row["observed"]
        cohorts = [r["cohort"] for r in ref["replay"]]
        observed = {
            "throughput": ref["throughput"],
            "p95_ms": ref["p95_ms"],
            "mean_ms": ref["mean_ms"],
            "decision": ref["decision"],
            "throughput_repetitions": ref["throughput_repetitions"],
            "p95_repetitions": [r["p95_ms"] if r else None for r in cohorts],
            "decisions_by_run": [r["decision"] for r in ref["replay"]],
        }
        if all(m is not None for m in cohorts):
            rates = [
                m["exposure"]["successes"] * 1e9 / m["exposure"]["measurement_ns"]
                for m in cohorts
            ]
            assert median(rates) == ref["throughput"]

        predictions = {
            method: [
                x
                for x in data["cases"]
                if (x["topology"], x["concurrency"], x["method"]) == (t, n, method)
            ]
            for method in ("B0", "B3", "B4")
        }

        model = {method: values.copy() for method, values in row["forecast"].items()}
        for method in ("B3", "B4"):
            cases = predictions[method]
            for metric in ("throughput", "p95_ms"):
                available = [x[metric] for x in cases if x[metric] is not None]
                model[method][metric + "_batch_mean"] = (
                    fmean(available) if available else None
                )
            model[method]["joint_by_batch"] = [x["modeled_joint"] for x in cases]
            model[method]["marginal_by_batch"] = [x["modeled_marginal"] for x in cases]
        b0 = [x["throughput"] for x in predictions["B0"] if x["throughput"] is not None]
        cells.append(
            {
                "topology": t,
                "concurrency": n,
                "observed": observed,
                "B0_throughput_batch_mean": fmean(b0) if b0 else None,
                "forecast": model,
            }
        )
    for method, scored in data["operational_comparators"].items():
        matrix = Counter(
            f"{r['forecast'][method]['decision']}/{r['observed']['decision']}"
            for r in cells
        )
        assert matrix == Counter(
            {k: v for k, v in scored["decisions"]["counts"].items() if v}
        )
    return {
        "schema_version": "1.0",
        "protocol": data["protocol"],
        "verdict": data["verdict"],
        "slot_status": {phase: dict(status) for phase, status in counts.items()},
        "queries": len(data["cases"]),
        "query_status": dict(Counter(r["status"] for r in data["cases"])),
        "b4_realizations": data["b4_realizations"],
        "fixture_seconds": data["fixture_seconds"],
        "prediction_seconds": data["prediction_seconds"],
        "measurement": data["measurement"],
        "operational": data["operational"],
        "comparator_operational": data["operational_comparators"],
        "matched_accuracy": {
            key: paired_mae(data["cases"], key)
            for key in ("numerical_error", "p95_error", "mean_error")
        },
        "descriptive_throughput_comparison": data["primary"],
        "estimator_comparison": data["estimator_comparison"],
        "timing_quality": quality,
        "operating_points": cells,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("findings", type=Path)
    args = parser.parse_args()
    protocol = Protocol.model_validate_json(
        Path("research/operational_followup.json").read_bytes()
    )
    data = json.loads(args.findings.read_bytes())
    print(
        json.dumps(compact(data, protocol), allow_nan=False, indent=2, sort_keys=True)
    )


if __name__ == "__main__":
    main()
