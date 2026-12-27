"""Summarize verified formal pilot findings without collecting measurements."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import fmean
from typing import Any

from agentloadlab.pilot import Protocol
from agentloadlab.pilot_scoring import Error, topology_mae


def summarize(data: dict[str, Any], protocol: Protocol) -> dict[str, Any]:
    if (
        data["mode"] != "formal"
        or len(data["cases"]) != 1125
        or len(data["references"]) != 15
    ):
        raise ValueError("complete registered Design A findings required")
    cases = data["cases"]
    targets = [(ref["topology"], ref["concurrency"]) for ref in data["references"]]

    def matches(method, arm, size):
        return {
            (x["topology"], x["concurrency"], x["batch"]): x
            for x in cases
            if (x["method"], x["regime"], x["size"]) == (method, arm, size)
            and x["numerical_error"] is not None
        }

    def macro(rows, keys):
        strata = topology_mae(
            {key: Error.model_validate(rows[key]["numerical_error"]) for key in keys}
        )
        return fmean(strata.values()) if strata else None, strata

    def comparison(left, right, *, exclude=None):
        keys = sorted(k for k in left.keys() & right.keys() if k[1] != exclude)
        b, b_by_topology = macro(left, keys)
        c, c_by_topology = macro(right, keys)
        return {
            "pairs": len(keys),
            "reference_cells": len({k[:2] for k in keys}),
            "left_macro_mae": b,
            "right_macro_mae": c,
            "right_relative_reduction": (b - c) / b if b and c is not None else None,
            "left_by_topology": b_by_topology,
            "right_by_topology": c_by_topology,
        }

    baseline = matches("B0", "black", None)
    controlled = matches("B4", "gray", 25)
    forecasts = []
    for t, n in targets:
        row = {"topology": t, "concurrency": n}
        for method, arm, size in (
            ("B0", "black", None),
            ("B2", "gray", 25),
            ("B3", "black", 25),
            ("B3", "gray", 25),
            ("B4", "gray", 25),
        ):
            group = [
                x
                for x in cases
                if (
                    x["method"],
                    x["regime"],
                    x["size"],
                    x["topology"],
                    x["concurrency"],
                )
                == (method, arm, size, t, n)
                and x["throughput"] is not None
            ]
            row[method + "_" + arm] = {
                "available": len(group),
                "forecast": fmean(x["throughput"] for x in group) if group else None,
            }
        forecasts.append(row)

    worst = sorted(
        controlled.values(),
        key=lambda x: (-x["numerical_error"]["absolute"], x["query"]),
    )[:5]
    return {
        "schema_version": "1.0",
        "protocol": data["protocol"],
        "verdict": data["verdict"],
        "counts": {
            "calibration_collections": data["calibration_collections"],
            "reference_runs": data["reference_runs"],
            "audit_runs": data["audit_runs"],
            "reference_cells": data["reference_cells"],
            "queries": len(cases),
            "status": dict(sorted(Counter(x["status"] for x in cases).items())),
            "b4_realizations": data["b4_realizations"],
        },
        "runtime": {
            k: data[k]
            for k in (
                "fixture_seconds",
                "prediction_seconds",
                "max_loop_lag_ms",
                "loop_lag_flagged_slots",
            )
        },
        "primary": data["primary"],
        "operational": data["operational"],
        "measurement": data["measurement"],
        "references": [
            {k: v for k, v in ref.items() if k != "replay"}
            for ref in data["references"]
        ],
        "forecasts": forecasts,
        "calibration_sensitivity": data["calibration_sensitivity"],
        "estimators": data["estimator_comparison"],
        "matched_resource_predictors": data["matched_resource_predictors"],
        "information_comparison": data["information_comparison"],
        "pairwise_at_25": {
            "B2_gray_vs_B4_gray": comparison(matches("B2", "gray", 25), controlled),
            "B3_gray_vs_B4_gray": comparison(matches("B3", "gray", 25), controlled),
            "B3_black_vs_B3_gray": comparison(
                matches("B3", "black", 25), matches("B3", "gray", 25)
            ),
        },
        "secondary_excluding_development_N8": {
            "status": "descriptive_only_no_effect_on_acceptance",
            "requested_pairs": len(protocol.topologies)
            * protocol.design.calibration_batches
            * (len(protocol.design.operating_points) - 1),
            "B0_vs_B4": comparison(baseline, controlled, exclude=8),
            "B3_gray_vs_B4_gray": comparison(
                matches("B3", "gray", 25), controlled, exclude=8
            ),
        },
        "registered_decisions": data["registered_decisions"],
        "reference_crossings": data["reference_crossings"],
        "largest_b4_controlled_errors_at_25": [
            {
                k: x[k]
                for k in (
                    "query",
                    "topology",
                    "concurrency",
                    "batch",
                    "throughput",
                    "numerical_error",
                    "p95_error",
                )
            }
            for x in worst
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("findings", type=Path)
    parser.add_argument(
        "--protocol", type=Path, default=Path("research/pilot_protocol.json")
    )
    args = parser.parse_args()
    protocol = Protocol.model_validate_json(args.protocol.read_bytes())
    data = json.loads(args.findings.read_bytes())
    print(
        json.dumps(summarize(data, protocol), allow_nan=False, indent=2, sort_keys=True)
    )


if __name__ == "__main__":
    main()
