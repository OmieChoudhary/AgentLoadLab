"""Independently audit and summarize the frozen controller study offline."""

import argparse
import json
import math
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from statistics import fmean

from agentloadlab.config import config_hash, load_config
from agentloadlab.controller_study import Manifest, configured, seed

NS = 10**9
ARMS = ("C0", "C1", "C3", "C4", "C5")
REGIMES = ("nominal", "reduced", "restored")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def quantile(values):
    return sorted(values)[math.ceil(0.95 * len(values)) - 1] if values else None


def avg(values):
    values = [x for x in values if x is not None]
    return fmean(values) if values else None


def rates(value, n):
    return value / n if value is not None and n else None


def slot_audit(root, report, manifest):
    records = {}
    slots = []
    integrity = Counter()
    successful_calibrations = {}
    for key, slot_digest in report["slots"].items():
        base = root / key
        slot = read(base / "slot.json")
        assert digest(base / "slot.json") == slot_digest
        config = load_config(base / "config.json")
        assert config_hash(config) == slot["configuration_digest"]
        block_key, *address = key.split("/")
        topology = block_key.split(".")[0]
        calibration = address == ["calibration"]
        condition = (
            "nominal" if calibration else manifest.study.conditions[int(address[-1])]
        )
        coordinates = ("calibration",) if calibration else ("epoch", address[-1])
        nominal = load_config(Path("configs") / f"{topology}.json")
        assert config_hash(nominal) == manifest.study.topologies[topology]
        expected = configured(
            nominal, condition, seed(manifest.study, block_key, *coordinates)
        )
        assert config == expected
        integrity["slots"] += 1
        integrity["calibration_slots" if calibration else "measurement_slots"] += 1
        integrity[f"slot_{slot['status']}"] += 1
        t = slot["timing"]
        wall = t["monotonic_end_ns"] - t["monotonic_start_ns"]
        utc = t["utc_end_ns"] - t["utc_start_ns"]
        slots.append((t["monotonic_start_ns"], t["monotonic_end_ns"], key))
        integrity["worst_clock_difference_ms"] = max(
            integrity["worst_clock_difference_ms"], abs(wall - utc) / 1e6
        )
        integrity["longest_slot_s"] = max(
            integrity["longest_slot_s"], max(wall, utc) / NS
        )
        integrity["counted_fixture_s"] += max(wall, utc) / NS
        obs = slot["observation"]
        evidence = {"observation": obs, "latencies_ms": [], "utilization": None}
        records[key] = evidence
        if slot["status"] != "complete":
            assert obs is None
            continue
        assert 0 < min(wall, utc) <= max(wall, utc) <= manifest.study.slot_wall_s * NS
        assert abs(wall - utc) <= 100_000_000
        artifact = base / slot["directory"]
        run = read(artifact / "manifest.json")
        assert (
            run["git_commit"] == manifest.implementation_revision
            and run["git_dirty"] is False
        )
        assert run["configuration_hash"] == slot["configuration_digest"]
        assert run["status"] == "completed" and run["root_seed"] == expected.seed
        assert digest(artifact / "observations.json") == slot["public_digest"]
        assert digest(artifact / "summary.json") == slot["summary_digest"]
        public = read(artifact / "observations.json")
        summary = read(artifact / "summary.json")
        expected_duration = (
            manifest.study.calibration_s if calibration else manifest.study.epoch_s
        )
        assert obs["end_ns"] - obs["start_ns"] == expected_duration * NS
        assert (
            obs["start_ns"] == summary["start_ns"]
            and obs["end_ns"] == summary["stop_ns"]
        )
        assert (
            len(public["workflows"]) + obs["rejections"]
            == obs["offered"]
            == summary["offered"]
        )
        assert all(
            0 <= w["agent_id"] < obs["concurrency"] <= 16 for w in public["workflows"]
        )
        cutoff = obs["end_ns"] + NS
        workflows = [
            w
            for w in public["workflows"]
            if w["end_ns"] <= cutoff and w["outcome"] != "incomplete"
        ]
        latencies = [(w["end_ns"] - w["start_ns"]) / 1e6 for w in workflows]
        assert (
            sum(
                w["outcome"] == "ok" and w["end_ns"] <= obs["end_ns"] for w in workflows
            )
            == obs["successful"]
        )
        assert len(workflows) == obs["completed"]
        assert avg(latencies) == obs["mean_ms"] and quantile(latencies) == obs["p95_ms"]
        censored = len(public["workflows"]) - len(workflows)
        spills = sum(r["terminal_ns"] > cutoff for r in public["requests"])
        assert obs["valid"] == (not censored and not spills)
        timeouts = sum(r["outcome"] == "timeout" for r in public["requests"])
        assert (
            obs["attempts"] == len(public["requests"])
            and obs["failures"] == sum(w["outcome"] == "failed" for w in workflows)
            and obs["timeouts"] == timeouts
        )
        assert obs["available_ns"] >= summary["drain_end_ns"]
        phase = "calibration" if calibration else "measurement"
        integrity[f"{phase}_completed_workflows"] += len(workflows)
        integrity[f"{phase}_workflow_failures"] += obs["failures"]
        integrity[f"{phase}_attempt_timeouts"] += timeouts
        integrity[f"{phase}_admission_rejections"] += obs["rejections"]
        integrity[f"{phase}_censored_workflows"] += censored
        integrity[f"{phase}_attempt_spill"] += spills
        integrity[f"{phase}_invalid_cohorts"] += not obs["valid"]
        lag = summary["max_loop_lag_ms"]
        integrity[f"{phase}_max_loop_lag_ms"] = max(
            lag, integrity[f"{phase}_max_loop_lag_ms"]
        )
        if calibration and (base / "calibration.json").exists():
            selection = read(base / "selection.json")
            cal = read(base / "calibration.json")
            assert selection["source_run"] == public["run_id"] == obs["cohort"]
            assert len(set(selection["selected"])) == 25
            assert set(selection["selected"]) <= {
                w["workflow_id"] for w in public["workflows"]
            }
            assert cal["available_ns"] == obs["available_ns"]
            assert obs["concurrency"] == 1 and cal["features"]["regime"] == "gray"
            successful_calibrations[block_key] = cal
        elif not calibration:
            # Private timing diagnostics are opened here by the post-run assessor.
            private = read(artifact / "diagnostics.json")
            services = (
                ("shared-api", "account")
                if topology == "support-api"
                else ("inference",)
            )
            evidence["utilization"] = sum(private["utilization"][s] for s in services)
        evidence["latencies_ms"] = latencies if obs["valid"] else []
    slots.sort()
    for (_, end, _), (start, _, _) in pairwise(slots):
        assert end <= start, "fixture slots must be serial"
    integrity["first_slot_to_last_slot_s"] = (slots[-1][1] - slots[0][0]) / NS
    integrity["calibration_datasets"] = len(successful_calibrations)
    assert math.isclose(integrity["counted_fixture_s"], report["fixture_seconds"])
    return records, dict(integrity), successful_calibrations


def violation(observation, registered):
    if (
        not observation
        or not observation["valid"]
        or observation["end_ns"] - observation["start_ns"] < registered["min_window_ns"]
        or observation["completed"] is None
        or observation["completed"] < registered["min_completed"]
    ):
        return None
    limits = (
        registered["slo"]["latency_limit_ms"],
        registered["slo"]["error_rate_limit"],
        registered["admission_rejection_limit"],
        registered["timeout_limit"],
    )
    values = (
        observation["p95_ms"],
        rates(observation["failures"], observation["completed"]),
        rates(observation["rejections"], observation["offered"]),
        rates(observation["workflow_timeouts"], observation["completed"]),
    )
    if any(
        x is not None and x > threshold
        for x, threshold in zip(values, limits, strict=True)
    ):
        return True
    return None if None in values else False


def aggregate(rows, latencies):
    observations = [r for r in rows if r["valid"]]
    exposure = sum(r["window_s"] for r in observations)
    agent_seconds = sum(r["current"] * r["window_s"] for r in observations)
    successful = sum(r["successful"] for r in observations) if observations else None
    evaluable = [r for r in rows if r["evaluable_forecast_pass"]]
    actions = Counter(r["action"] for r in rows)
    return {
        "windows": len(rows),
        "measured_windows": len(observations),
        "measurement_seconds": exposure,
        "successful_work": successful,
        "throughput_per_s": rates(successful, exposure),
        "configured_agent_seconds": agent_seconds,
        "average_configured_concurrency": rates(agent_seconds, exposure),
        "peak_configured_concurrency": max(
            (r["current"] for r in observations), default=None
        ),
        "workflows_per_configured_agent_second": rates(successful, agent_seconds),
        "mean_latency_ms": avg(latencies),
        "pooled_p95_ms": quantile(latencies),
        "mean_window_p95_ms": avg(r["p95_ms"] for r in observations),
        "latency_cohort": len(latencies),
        "slo_evaluable_windows": sum(r["violation"] is not None for r in rows),
        "violation_windows": sum(r["violation"] is True for r in rows),
        "violation_window_seconds": sum(
            r["window_s"] for r in rows if r["violation"] is True
        ),
        "predicted_passes_evaluable": len(evaluable),
        "false_safe": sum(r["followup"]["violation"] is True for r in evaluable),
        "false_safe_rate": rates(
            sum(r["followup"]["violation"] is True for r in evaluable), len(evaluable)
        ),
        "decision_coverage": rates(len(rows) - actions["ABSTAIN"], len(rows)),
        "abstention_fraction": rates(actions["ABSTAIN"], len(rows)),
        "proposals": dict(actions),
        "applied_scale_actions": sum(r["applied"] for r in rows),
        "reversals": sum(r["reversal"] for r in rows),
        "observed_action_reversals": sum(r["observed_reversal"] for r in rows),
        "forecast_queries": sum(r["forecast_queries"] for r in rows),
        "forecast_seconds": sum(r["forecast_seconds"] for r in rows),
        "decision_seconds": sum(r["decision_seconds"] for r in rows),
        "bottleneck_mean_utilization": avg(r["utilization"] for r in observations),
    }


def episode_audit(root, report, manifest, records, calibrations):
    by_policy = {
        s.policy: s.criteria.model_dump(mode="json")
        for s in manifest.study.policy_settings
    }
    rows = []
    recovery = []
    for ep in report["episodes"]:
        policy = ep["policy"]
        block_key = f"{ep['topology']}.{ep['block']}"
        criteria = by_policy[policy]
        trace = []
        last_action = last_applied = None
        violation_start = None
        recovered = []
        for i, item in enumerate(ep["rows"]):
            address = f"{block_key}/{policy}/{i}"
            step = root / address / "decision.json"
            assert read(step) == item
            slot = records[address]
            obs = item["observation"]
            d = item["decision"]
            timing = item["timing"]
            assert (
                slot["observation"] == obs
                and item["condition"] == manifest.study.conditions[i]
            )
            assert d["current"] == (
                8 if not trace else (trace[-1]["proposed"] or trace[-1]["current"])
            )
            assert d["time_ns"] >= obs["available_ns"] if obs else True
            if d["calibration_id"] is not None:
                cal = calibrations[block_key]
                assert (
                    d["calibration_id"] == cal["dataset_id"]
                    and cal["available_ns"] <= d["time_ns"]
                )
            if policy in ("C0", "C1"):
                assert d["forecast_queries"] == 0 and all(
                    c["prediction"] is None for c in d["candidates"]
                )
            else:
                assert (
                    sum(c["prediction"] is not None for c in d["candidates"])
                    == d["forecast_queries"]
                )
            state = violation(obs, criteria)
            following = ep["rows"][i + 1] if i + 1 < len(ep["rows"]) else None
            future = following["observation"] if following else None
            direction = (
                d["action"] if d["action"] in ("SCALE_UP", "SCALE_DOWN") else None
            )
            if following and future:
                assert future["start_ns"] >= d["time_ns"]
            applied = bool(
                direction
                and following
                and following["decision"]["current"] == d["proposed"]
            )
            qualified = any(
                c["concurrency"] == d["proposed"] and c["state"] == "pass"
                for c in d["candidates"]
            )
            future_state = violation(future, criteria)
            pass_with_followup = (
                qualified
                and following is not None
                and future is not None
                and future["concurrency"] == d["proposed"]
                and item["condition"] == following["condition"]
                and future_state is not None
            )
            row = {
                "slot": address,
                "topology": ep["topology"],
                "block": ep["block"],
                "policy": policy,
                "epoch": i + 1,
                "regime": item["condition"],
                "current": d["current"],
                "proposed": d["proposed"],
                "action": d["action"],
                "reasons": d["reasons"],
                "observed_checks": d["observed_checks"],
                "history": d["observation_cohorts"],
                "valid": bool(obs and obs["valid"]),
                "violation": state,
                "successful": obs["successful"] if obs else None,
                "throughput": rates(
                    obs["successful"], (obs["end_ns"] - obs["start_ns"]) / NS
                )
                if obs
                else None,
                "window_s": (obs["end_ns"] - obs["start_ns"]) / NS if obs else 0,
                "mean_ms": obs["mean_ms"] if obs else None,
                "p95_ms": obs["p95_ms"] if obs else None,
                "utilization": slot["utilization"],
                "time_to_decision_s": (d["time_ns"] - obs["start_ns"]) / NS
                + timing["decision_seconds"]
                if obs
                else None,
                "forecast_pass": qualified,
                "evaluable_forecast_pass": pass_with_followup,
                "forecast_queries": d["forecast_queries"],
                "forecast_seconds": timing["forecast_seconds"],
                "decision_seconds": timing["decision_seconds"],
                "candidate_forecasts": [
                    {
                        "n": c["concurrency"],
                        "state": c["state"],
                        "reasons": c["reasons"],
                        "throughput": c["prediction"]["throughput_per_s"],
                        "p95_ms": c["prediction"]["p95_ms"],
                    }
                    for c in d["candidates"]
                    if c["prediction"] is not None
                ],
                "applied": applied,
                "reversal": bool(
                    direction and last_action and direction != last_action
                ),
                "applied_reversal": bool(
                    applied and last_applied and direction != last_applied
                ),
                "followup": {
                    "regime": following["condition"],
                    "current": future["concurrency"],
                    "throughput": rates(
                        future["successful"],
                        (future["end_ns"] - future["start_ns"]) / NS,
                    ),
                    "p95_ms": future["p95_ms"],
                    "violation": future_state,
                }
                if future and following
                else None,
            }
            if direction:
                last_action = direction
            if applied:
                last_applied = direction
            if obs and state is True and violation_start is None:
                violation_start = obs["start_ns"]
            if obs and state is False and violation_start is not None:
                recovered.append((obs["end_ns"] - violation_start) / NS)
                recovery.append(
                    {
                        "topology": ep["topology"],
                        "block": ep["block"],
                        "policy": policy,
                        "epoch": i + 1,
                        "regime": item["condition"],
                        "seconds": recovered[-1],
                    }
                )
                violation_start = None
            trace.append(row)
        previous = last_move = None
        for point in trace:
            point["observed_reversal"] = False
            if point["valid"]:
                if previous is not None and point["current"] != previous:
                    movement = point["current"] - previous
                    point["observed_reversal"] = bool(
                        last_move and last_move * movement < 0
                    )
                    last_move = movement
                previous = point["current"]
        metrics = ep["metrics"]
        computed = aggregate(trace, [])
        for key in (
            "measured_windows",
            "successful_work",
            "throughput_per_s",
            "slo_evaluable_windows",
            "violation_windows",
            "violation_window_seconds",
            "predicted_passes_evaluable",
            "false_safe",
            "false_safe_rate",
            "decision_coverage",
            "applied_scale_actions",
            "reversals",
            "observed_action_reversals",
            "forecast_queries",
            "forecast_seconds",
            "decision_seconds",
        ):
            assert computed[key] == metrics[key], (
                block_key,
                policy,
                key,
                computed[key],
                metrics[key],
            )
        assert recovered == metrics["recovery_seconds"]
        rows.extend(trace)
    return rows, recovery


def summarize(root, report):
    manifest = Manifest.model_validate_json((root / "manifest.json").read_bytes())
    assert manifest.study.mode == report["mode"] == "formal"
    assert config_hash(manifest) == report["manifest_digest"]
    records, integrity, calibrations = slot_audit(root, report, manifest)
    rows, recovery = episode_audit(root, report, manifest, records, calibrations)

    def grouped(fields):
        groups = defaultdict(list)
        for r in rows:
            groups[tuple(r[k] for k in fields)].append(r)
        return [
            {
                **dict(zip(fields, keys, strict=True)),
                **aggregate(
                    group,
                    [x for r in group for x in records[r["slot"]]["latencies_ms"]],
                ),
            }
            for keys, group in sorted(groups.items())
        ]

    return {
        "study": manifest.study.identity,
        "manifest_sha256": report["manifest_digest"],
        "official_revision": manifest.implementation_revision,
        "integrity": integrity,
        "fixture_seconds": report["fixture_seconds"],
        "raw_bytes": report["raw_bytes"],
        "compressed_bytes": report["compressed_bytes"],
        "overall": grouped(("policy",)),
        "by_workload": grouped(("topology", "policy")),
        "by_regime": grouped(("regime", "policy")),
        "by_workload_regime": grouped(("topology", "regime", "policy")),
        "by_trajectory": grouped(("topology", "block", "policy")),
        "by_window_group": grouped(("topology", "block", "regime", "policy")),
        "recoveries": recovery,
        "windows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("inspection", type=Path)
    args = parser.parse_args()
    report = read(args.inspection)
    assert report == read(args.root / "report.json")
    print(json.dumps(summarize(args.root, report), indent=2))


if __name__ == "__main__":
    main()
