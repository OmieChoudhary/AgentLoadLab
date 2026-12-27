"""Summarize sealed invoice error cases and assessor-only fixture diagnostics."""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import fmean


def read(path):
    return json.loads(path.read_text())


def mean(values):
    return round(fmean(values), 4)


def p95(values):
    return round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 4)


def inspect(root):
    findings = read(root / "findings.json")
    references = {
        (row["topology"], row["concurrency"]): row for row in findings["references"]
    }
    first_failure = {
        topology: min(
            n
            for (name, n), row in references.items()
            if name == topology and row["decision"] == "fail"
        )
        for topology in ("erp", "inference", "shared")
        if any(
            name == topology and row["decision"] == "fail"
            for (name, _), row in references.items()
        )
    }
    groups = defaultdict(list)
    for row in findings["cases"]:
        method, topology, n = row["method"], row["topology"], row["concurrency"]
        if method == "B0" or (
            method in ("B3", "B4") and row["regime"] == "gray" and row["size"] == 25
        ):
            ref = references[topology, n]
            tags = ["all", topology, f"N={n}", f"batch={row['batch']}"]
            if n == first_failure.get(topology):
                tags.extend(("first_failure", f"first_failure/{topology}"))
            if ref["p95_ms"] is not None and abs(ref["p95_ms"] - 250) <= 25:
                tags.append("within_25_ms_of_slo")
            for tag in tags:
                groups[method, tag].append((row, ref))
    errors = {}
    for (method, tag), pairs in sorted(groups.items()):
        metrics = {}
        for key in ("numerical_error", "mean_error", "p95_error"):
            values = [r[key] for r, _ in pairs if r[key] is not None]
            if values:
                metrics[key] = {
                    "n": len(values),
                    "negative": sum(v["signed"] < 0 for v in values),
                    **{
                        name: mean(
                            (
                                math.copysign(v[name], v["signed"])
                                if name == "relative"
                                else v[name]
                            )
                            for v in values
                            if v[name] is not None
                        )
                        for name in ("signed", "absolute", "relative")
                        if any(v[name] is not None for v in values)
                    },
                }
        gaps = [
            row["p95_error"]["signed"] - row["mean_error"]["signed"]
            for row, _ in pairs
            if row["p95_error"] is not None and row["mean_error"] is not None
        ]
        rep_errors = [
            row["p95_ms"] - rep["cohort"]["p95_ms"]
            for row, ref in pairs
            if row["p95_error"] is not None
            for rep in ref["replay"]
            if rep["cohort"] and rep["cohort"]["p95_ms"] is not None
        ]
        if gaps:
            metrics["p95_minus_mean_error_ms"] = mean(gaps)
        if rep_errors:
            metrics["negative_against_repetitions"] = [
                sum(x < 0 for x in rep_errors),
                len(rep_errors),
            ]
        errors[f"{method}/{tag}"] = metrics
    diagnostics = {}
    bottlenecks = {"erp": ("erp", "db"), "inference": ("llm",), "shared": ("api",)}
    for topology, n in first_failure.items():
        for service in bottlenecks[topology]:
            samples = defaultdict(list)
            for directory in sorted(
                root.glob(f"reference/reference.{topology}.{n}.*/fixture/*/*")
            ):
                diagnostics_row = read(directory / "diagnostics.json")
                public = read(directory / "observations.json")
                window = read(directory / "summary.json")
                cutoff = window["stop_ns"] + 10**9
                terminal = [
                    w
                    for w in public["workflows"]
                    if w["outcome"] == "ok" and w["end_ns"] <= cutoff
                ]
                tail = p95([(w["end_ns"] - w["start_ns"]) / 1e6 for w in terminal])
                tails = {
                    w["workflow_id"]
                    for w in terminal
                    if (w["end_ns"] - w["start_ns"]) / 1e6 >= tail
                }
                public_by_id = {r["request_id"]: r for r in public["requests"]}
                samples["utilization_pct"].append(
                    diagnostics_row["utilization"][service] * 100
                )
                samples["maximum_loop_lag_ms"].append(window["max_loop_lag_ms"])
                for visit in diagnostics_row["visits"]:
                    if (
                        visit["service"] != service
                        or visit["outcome"] != "completed"
                        or visit["start_ns"] is None
                        or not window["start_ns"]
                        <= visit["start_ns"]
                        < visit["end_ns"]
                        <= window["stop_ns"]
                    ):
                        continue
                    request = public_by_id[visit["request_id"]]
                    hold = (visit["end_ns"] - visit["start_ns"]) / 1e6
                    queue = (visit["start_ns"] - visit["admitted_ns"]) / 1e6
                    pre = (visit["arrival_ns"] - request["sent_ns"]) / 1e6
                    post = (request["terminal_ns"] - visit["end_ns"]) / 1e6
                    samples["hold_ms"].append(hold)
                    samples["queue_ms"].append(queue)
                    samples["send_to_arrival_ms"].append(pre)
                    samples["backend_end_to_terminal_ms"].append(post)
                    samples["client_slot_ms"].append(
                        (request["sent_ns"] - request["offered_ns"]) / 1e6
                    )
                    if request["workflow_id"] in tails:
                        samples["tail_hold_ms"].append(hold)
                        samples["tail_queue_ms"].append(queue)
            diagnostics[f"{topology}/{n}/{service}"] = {
                key: {"n": len(vals), "mean": mean(vals), "p95": p95(vals)}
                for key, vals in sorted(samples.items())
            }
    return {
        "errors": errors,
        "first_failure": first_failure,
        "diagnostics": diagnostics,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.root), indent=2))


if __name__ == "__main__":
    main()
