"""Verify the formal generalization arithmetic and export compact result tables."""

import argparse
import json
import math
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from statistics import fmean, median


def read(path):
    return json.loads(path.read_bytes())


def same(actual, expected):
    if actual is None or expected is None:
        assert actual is expected, (actual, expected)
    else:
        assert math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-10), (
            actual,
            expected,
        )


def stats(values):
    vals = [v for v in values if v is not None]
    return {
        "n": len(vals),
        "bias": fmean(vals) if vals else None,
        "mae": fmean(map(abs, vals)) if vals else None,
        "under": sum(v < 0 for v in vals),
    }


def reference_and_resources(root, findings, bench, protocol):
    holds = defaultdict(list)
    utilization = defaultdict(list)
    cohorts = {}
    phases = Counter()
    totals = defaultdict(Counter)
    timings = []
    run_ids = set()
    for record, expected_slot in zip(
        findings["slot_ledger"], bench["slots"], strict=True
    ):
        slot = record["slot"]
        assert slot == expected_slot
        phase, topology, n, block = (
            slot[k] for k in ("phase", "topology", "concurrency", "block")
        )
        label = f"{phase}.{topology}.{n}.{block}"
        base = root / phase / label
        assert read(base / "result.json") == record
        phases[phase, record["status"]] += 1
        total = totals[phase]
        total["wall_s"] += record["elapsed_s"]
        if record["status"] != "complete":
            continue
        directory = base / record["directory"]
        window = read(directory / "summary.json")
        public = read(directory / "observations.json")
        assert public["run_id"] == window["run_id"] and public["run_id"] not in run_ids
        run_ids.add(public["run_id"])
        assert public["workflow_family"] == findings["workflow_families"][topology]
        assert public["instrumentation"] == "client_dag_v1"
        assert (
            window["stop_ns"] - window["start_ns"]
            == protocol["measurement"]["duration_s"] * 1e9
        )
        cohort = record["measurement"]
        end = window["stop_ns"] + protocol["measurement"]["drain_s"] * 10**9
        ws = public["workflows"]
        finished = [
            w for w in ws if w["end_ns"] <= end and w["outcome"] != "incomplete"
        ]
        successes = sum(
            w["outcome"] == "ok" and w["end_ns"] <= window["stop_ns"] for w in finished
        )
        assert successes == cohort["exposure"]["successes"]
        assert len(finished) == cohort["terminals"]
        assert len(ws) - len(finished) == cohort["unresolved"]
        assert len(ws) + window["dropped"] == cohort["offered"]
        latencies = sorted((w["end_ns"] - w["start_ns"]) / 1e6 for w in finished)
        mean = fmean(latencies) if latencies else None
        p95 = latencies[math.ceil(0.95 * len(latencies)) - 1] if latencies else None
        same(mean, cohort["mean_ms"])
        same(p95, cohort["p95_ms"])
        for field in (
            "terminals",
            "failures",
            "rejected",
            "unresolved",
            "spill_workflows",
            "spill_attempts",
            "attempts",
            "attempt_timeouts",
            "drain_successes",
        ):
            total[field] += cohort[field]
        total["min_terminals"] = min(
            total.get("min_terminals", math.inf), len(finished)
        )
        total["max_loop_lag_ms"] = max(
            total["max_loop_lag_ms"], cohort["max_loop_lag_ms"]
        )
        total["lag_review_slots"] += (
            cohort["max_loop_lag_ms"] > protocol["measurement"]["lag_review_ms"]
        )
        timing = record["timing"]
        span = timing["monotonic_end_ns"] - timing["monotonic_start_ns"]
        utc = timing["utc_end_ns"] - timing["utc_start_ns"]
        assert 0 < max(span, utc) <= protocol["measurement"]["hard_wall_s"] * 1e9
        assert 0 < min(span, utc) and abs(span - utc) <= 100_000_000
        timings.append((timing, phase, span, utc))
        cohort_key = (phase, topology, n, block)
        cohorts[cohort_key] = (
            successes / protocol["measurement"]["duration_s"],
            mean,
            p95,
            cohort["unresolved"],
            cohort["terminals"],
        )
        if phase != "reference":
            continue
        # Private diagnostics enter only this post-seal assessor-side section.
        private = read(directory / "diagnostics.json")
        pool_usage = Counter()
        for limit in bench["declarations"][topology]["limits"]:
            service = limit["service"]
            used = private["utilization"][service]
            utilization[topology, n, service].append(used)
            if limit["shared_pool"]:
                pool_usage[limit["shared_pool"]] += used
        for pool, used in pool_usage.items():
            utilization[topology, n, f"pool/{pool}"].append(used)
        for v in private["visits"]:
            if (
                v["outcome"] == "completed"
                and v["start_ns"] is not None
                and window["start_ns"]
                <= v["start_ns"]
                < v["end_ns"]
                <= window["stop_ns"]
            ):
                holds[topology, n, v["service"]].append(
                    (v["end_ns"] - v["start_ns"]) / 1e6
                )
    pressure = {key: fmean(samples) for key, samples in utilization.items()}
    resources = []
    for (topology, n, service), values in sorted(holds.items()):
        nominal = next(
            v["holding_time_ns"] / 1e6
            for v in bench["declarations"][topology]["limits"]
            if v["service"] == service
        )
        resources.append(
            {
                "topology": topology,
                "concurrency": n,
                "service": service,
                "visits": len(values),
                "declared_ms": nominal,
                "observed_mean_ms": fmean(values),
                "observed_p95_ms": sorted(values)[math.ceil(0.95 * len(values)) - 1],
                "utilization": pressure[topology, n, service],
            }
        )
    for (previous, _, _, _), (current, _, _, _) in pairwise(timings):
        assert previous["monotonic_end_ns"] <= current["monotonic_start_ns"]
    measurement = {
        "phases": {
            phase: {
                "status": {
                    status: count for (p, status), count in phases.items() if p == phase
                },
                **dict(totals[phase]),
            }
            for phase in ("calibration", "reference", "audit")
        },
        "max_clock_difference_ms": max(
            abs(span - utc) / 1e6 for _, _, span, utc in timings
        ),
        "max_slot_s": max(max(span, utc) for _, _, span, utc in timings) / 1e9,
        "span_s": (
            max(t["monotonic_end_ns"] for t, _, _, _ in timings)
            - min(t["monotonic_start_ns"] for t, _, _, _ in timings)
        )
        / 1e9,
        "reference_spread": {
            key: max(
                max(v[i] for v in rows) - min(v[i] for v in rows)
                for rows in [
                    [
                        v
                        for (phase, t, load, _), v in cohorts.items()
                        if phase == "reference" and t == top and load == n
                    ]
                    for top, n in {
                        (t, load)
                        for phase, t, load, _ in cohorts
                        if phase == "reference"
                    }
                ]
                if rows and all(v[i] is not None for v in rows)
            )
            for i, key in enumerate(("throughput", "mean_ms", "p95_ms"))
        },
    }
    audits = []
    for record in findings["slot_ledger"]:
        slot = record["slot"]
        if slot["phase"] != "audit":
            continue
        key = (slot["topology"], slot["concurrency"], slot["block"])
        r = cohorts.get(("reference", *key))
        a = cohorts.get(("audit", *key))
        audits.append(
            {
                "topology": key[0],
                "concurrency": key[1],
                "block": key[2],
                "throughput_delta": a[0] - r[0] if a and r else None,
                "p95_delta_ms": a[2] - r[2]
                if a and r and a[2] is not None and r[2] is not None
                else None,
            }
        )
    measurement["audits"] = audits
    return cohorts, measurement, resources, pressure


def summarize(root, findings, protocol):
    assert findings["mode"] == "formal"
    bench = read(root / "benchmark.json")
    cohorts, measurement, resources, pressure = reference_and_resources(
        root, findings, bench, protocol
    )
    references = {}
    for row in findings["references"]:
        top, n = row["topology"], row["concurrency"]
        reps = [
            cohorts.get(("reference", top, n, b))
            for b in range(1, protocol["design"]["reference_repetitions"] + 1)
        ]
        rates = [v[0] for v in reps if v is not None]
        tails = all(v is not None and v[3] == 0 and v[4] >= 20 for v in reps)
        actual = (
            median(rates) if len(rates) == len(reps) else None,
            median(v[1] for v in reps) if tails else None,
            median(v[2] for v in reps) if tails else None,
        )
        for value, name in zip(
            actual, ("throughput", "mean_ms", "p95_ms"), strict=True
        ):
            same(value, row[name])
        references[top, n] = actual

    seal_path = root / "prediction-seal.json"
    seal = read(seal_path)
    for filename, digest in seal["data"].items():
        assert sha256((root / filename).read_bytes()).hexdigest() == digest
    measurement["sealed_files"] = len(seal["data"])
    by_cell = defaultdict(list)
    cases = []
    cap = protocol["budget"]["max_offers_per_realization"]
    event_cap = protocol["budget"]["max_events_per_realization"]
    query_index = {
        (
            q["topology"],
            q["concurrency"],
            q["batch"],
            q["method"],
            q.get("trace_arm"),
        ): q
        for q in bench["queries"]
    }
    assert len(query_index) == len(bench["queries"]) == len(findings["cases"])
    trace_pairs = defaultdict(dict)
    model_budget = Counter()
    for row in findings["cases"]:
        top, n, block = row["topology"], row["concurrency"], row["batch"]
        record = read(root / "predictions" / f"{row['query']}.json")
        prediction = record["result"]["prediction"]
        assert record["query"] == query_index.pop(
            (top, n, block, row["method"], row["trace_arm"])
        )
        if row["trace_arm"]:
            trace_pairs[top, n, block][row["trace_arm"]] = (
                record["seed"],
                record["source_run"],
            )
        expected = prediction["throughput_per_s"]
        model_reps = []
        if prediction["replay"]:
            model_reps = [prediction["replay"]]
            assert (
                model_reps[0]["events"] <= event_cap and model_reps[0]["offered"] <= cap
            )
            if expected is not None:
                same(
                    expected,
                    model_reps[0]["measurement_successes"]
                    * 1e9
                    / model_reps[0]["measurement_ns"],
                )
            capped = model_reps[0]["offered"] == cap
            tail_ok = model_reps[0]["latency_samples"] >= 20 and all(
                model_reps[0][name] == 0
                for name in ("incomplete", "timed_out", "cancelled")
            )
        elif prediction["monte_carlo"]:
            model_reps = prediction["monte_carlo"]["repetitions"]
            assert all(
                v["counts"]["offered"] <= cap and v["events"] <= event_cap
                for v in model_reps
            )
            capped = any(v["counts"]["offered"] == cap for v in model_reps)
            tail_ok = all(
                v["counts"]["successful"] + v["counts"]["failed"] >= 20
                and all(
                    v["counts"][k] == 0
                    for k in ("incomplete", "timed_out", "cancelled")
                )
                for v in model_reps
            )
            if expected is not None:
                for label in ("throughput_per_s", "mean_ms", "p95_ms"):
                    if prediction[label] is not None:
                        same(
                            prediction[label],
                            fmean(v["metrics"][label] for v in model_reps),
                        )
        else:
            capped = tail_ok = False
            if row["method"] == "B0" and expected is not None:
                same(expected, n * cohorts["calibration", top, 1, block][0])
        for realization in model_reps:
            offered = realization.get("counts", realization)["offered"]
            model_budget["events"] += realization["events"]
            model_budget["offers"] += offered
            model_budget["offer_cap_realizations"] += offered == cap
            model_budget["realizations"] += 1
            model_budget["non_horizon_realizations"] += (
                realization["termination"] != "horizon"
            )
        if capped:
            assert row["status"] == "guard_termination"
        actual = references[top, n]
        forecasts = (
            None if capped else expected,
            prediction["mean_ms"],
            prediction["p95_ms"],
        )
        same(forecasts[0], row["throughput"])
        signed = []
        for i, name in enumerate(("numerical_error", "mean_error", "p95_error")):
            error = (
                forecasts[i] - actual[i]
                if forecasts[i] is not None
                and actual[i] is not None
                and (i == 0 or (tail_ok and not capped))
                else None
            )
            same(error, row[name]["signed"] if row[name] else None)
            signed.append(error)
        result = {
            "method": row["method"],
            "regime": row["regime"],
            "trace_arm": row["trace_arm"],
            "topology": top,
            "concurrency": n,
            "batch": block,
            "status": row["status"],
            "reasons": row["reasons"],
            "seconds": row["seconds"],
            "raw_status": prediction["status"],
            "throughput": forecasts[0],
            "mean_ms": forecasts[1],
            "p95_ms": forecasts[2],
            "throughput_error": signed[0],
            "mean_error": signed[1],
            "p95_error": signed[2],
            "realizations": len(model_reps),
        }
        cases.append(result)
        by_cell[top, n].append(result)
    assert model_budget["events"] <= protocol["budget"]["max_total_events"]
    assert model_budget["offers"] <= protocol["budget"]["max_total_offers"]
    assert not query_index
    assert all(pair["rich"] == pair["sparse"] for pair in trace_pairs.values())
    comparison = {}
    families = findings["workflow_families"]
    for label in ("all", *sorted(set(families.values())), *sorted(families)):
        scope = [
            r
            for r in cases
            if r["trace_arm"] is None
            and (label == "all" or label in (r["topology"], families[r["topology"]]))
        ]
        comparison[label] = {
            method: {
                "queries": len(rows),
                "available": sum(r["throughput"] is not None for r in rows),
                "seconds": sum(r["seconds"] for r in rows),
                **{
                    k: stats(r[k] for r in rows)
                    for k in ("throughput_error", "mean_error", "p95_error")
                },
            }
            for method in ("B0", "B3", "B4")
            if (rows := [r for r in scope if r["method"] == method])
        }
    cells = [
        {
            "topology": top,
            "concurrency": n,
            "throughput": actual[0],
            "mean_ms": actual[1],
            "p95_ms": actual[2],
            "predictions": {
                method: {
                    "throughput": fmean(values)
                    if (
                        values := [
                            r["throughput"] for r in rows if r["throughput"] is not None
                        ]
                    )
                    else None,
                    **{
                        k: stats(r[k] for r in rows)
                        for k in ("throughput_error", "mean_error", "p95_error")
                    },
                }
                for method in ("B0", "B3", "B4")
                if (
                    rows := [
                        r
                        for r in by_cell[top, n]
                        if r["method"] == method and r["trace_arm"] is None
                    ]
                )
            },
        }
        for (top, n), actual in sorted(references.items())
    ]
    return {
        "study": protocol["version"],
        "protocol": findings["protocol"],
        "analysis_revision": bench["analysis_revision"],
        "prediction_seal_sha256": sha256(seal_path.read_bytes()).hexdigest(),
        "measurement": measurement,
        "simulation_budget_usage": dict(model_budget),
        "runtime": read(root / "runtime.json"),
        "prediction_seconds": findings["prediction_seconds"],
        "matched_throughput": findings["matched_throughput"],
        "comparison": comparison,
        "cells": cells,
        "cases": cases,
        "holding_times": resources,
        "pool_utilization": [
            {
                "topology": top,
                "concurrency": n,
                "pool": pool.removeprefix("pool/"),
                "utilization": value,
            }
            for (top, n, pool), value in sorted(pressure.items())
            if pool.startswith("pool/")
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("inspection", type=Path)
    parser.add_argument(
        "--protocol", type=Path, default=Path("research/generalization_protocol.json")
    )
    args = parser.parse_args()
    print(
        json.dumps(
            summarize(args.root, read(args.inspection), read(args.protocol)), indent=2
        )
    )


if __name__ == "__main__":
    main()
