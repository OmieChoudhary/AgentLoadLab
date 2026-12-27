"""Build deterministic dashboard fixtures from synthetic workflows and saved research."""

import json
from collections import Counter
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory

from agentloadlab.advisor import Calibration, Epoch, Settings
from agentloadlab.advisor_cli import Sequence, run
from agentloadlab.calibration import sample, simulated
from agentloadlab.config import config_hash, load_config
from agentloadlab.dashboard import (
    GRID,
    AdviceInput,
    Scenario,
    advise,
    forecast,
    options,
    request_for,
)
from agentloadlab.evaluation import DeclaredLimit, Features
from agentloadlab.evidence_report import assemble
from agentloadlab.prediction_runs import Report, compute
from agentloadlab.scenarios import Design, Factor, Space
from agentloadlab.simulation.workload import Workload
from agentloadlab.simulation_artifacts import STREAMS, execute
from agentloadlab.uncertainty import Bootstrap

RESEARCH = Path("research")
OUTPUT = Path("src/agentloadlab/dashboard_data")
TOPOLOGIES = {
    "invoice-erp": "ERP bottleneck",
    "invoice-inference": "Inference bottleneck",
    "invoice-shared": "Shared API bottleneck",
    "support-retrieval": "Retrieval bottleneck",
    "support-api": "Pooled API / account",
    "engineering-inference": "Inference bottleneck",
    "engineering-tools": "Pooled engineering tools",
}
FAMILIES = {
    "invoice": "Invoice processing",
    "support-rag": "Customer Support RAG",
    "engineering-agent": "Software Engineering",
}


def read(name):
    return json.loads((RESEARCH / f"{name}.json").read_bytes())


def save(name, obj):
    (OUTPUT / f"{name}.json").write_text(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    )


def modeled(options_, request, features):
    return compute(request.model_copy(update=options_), features)


def stable(raw):
    """Wall-clock measurements of generation are not evidence in these examples."""
    if isinstance(raw, list):
        return [stable(v) for v in raw]
    if isinstance(raw, dict):
        return {
            k: (
                0
                if k in ("seconds", "forecast_seconds", "decision_seconds")
                else stable(v)
            )
            for k, v in raw.items()
        }
    return raw


def build_catalog():
    demos = {}
    with TemporaryDirectory(prefix="agentloadlab-dashboard-") as folder:
        for key, label in TOPOLOGIES.items():
            cfg = load_config(Path("configs") / f"{key}.json")
            work = Workload(concurrency=1, duration_ns=4_000_000_000, max_workflows=25)
            root = execute(cfg, work, Path(folder), detailed=True)
            observations = simulated(
                root / STREAMS["workflows"], root / STREAMS["requests"]
            )
            assert len(observations.cases) == 25 and all(
                w.outcome == "successful" for w in observations.cases.values()
            )
            stop = max(w.end for w in observations.cases.values())
            datasets, visits = {}, {}
            for size in (10, 25):
                data, _ = sample(observations, size, 173, 0, stop, stop)
                if size == 25:
                    data = data.model_copy(update={"reference_concurrency": 1})
                view = Features(
                    regime="gray",
                    dataset=data,
                    declared_workflow=cfg.workflow,
                    declared=tuple(
                        DeclaredLimit(
                            service=s.service_id,
                            workers=s.worker_count,
                            holding_time_ns=round(s.service_time_ms * 1e6),
                            shared_pool=s.shared_pool,
                            shared_capacity=s.worker_count if s.shared_pool else None,
                            queue_limit=s.queue_limit,
                            rate_per_s=s.rate_limit_per_s,
                            source="deployment_specification",
                        )
                        for s in cfg.simulation.services
                    ),
                )
                datasets[str(size)] = view.model_dump(mode="json")
                visits[str(size)] = dict(
                    Counter(
                        a.operation
                        for w in data.workflows
                        for a in w.attempts
                        if a.number == 1
                    )
                )
            demos[key] = {
                "family": cfg.workflow.workflow_id,
                "label": label,
                "seed": cfg.seed,
                "configuration": cfg.model_dump(mode="json"),
                "datasets": datasets,
                "visits": visits,
                "sizes": [10, 25],
            }
    result = {
        "schema_version": "1.0",
        "default": "invoice-erp",
        "families": FAMILIES,
        "examples": {
            "calibration": "Calibration features",
            "prediction": "Prediction report",
            "bootstrap": "Bootstrap summary",
            "structural": "Structural sensitivity",
            "evidence": "Structural abstention",
            "advisor": "Advisor decision",
        },
        "demos": demos,
    }
    save("catalog", result)
    from agentloadlab.dashboard import catalog

    catalog.cache_clear()
    for key, item in demos.items():
        baseline = Scenario(topology=key, grid=GRID)
        item["initial"] = stable(forecast(baseline))
        item["initial_advice"] = stable(
            advise(AdviceInput(scenario=baseline, current=8))
        )
    save("catalog", result)
    catalog.cache_clear()

    key = "invoice-erp"
    features = Features.model_validate_json(json.dumps(demos[key]["datasets"]["25"]))
    request = request_for(Scenario(topology=key, grid=(8,)), features, options())
    save("example-calibration", features.model_dump(mode="json"))
    save(
        "example-prediction", stable(compute(request, features).model_dump(mode="json"))
    )
    boot = modeled(
        {"action": "uncertainty", "uncertainty": Bootstrap(replicates=6, seed=9017)},
        request,
        features,
    )
    save(
        "example-bootstrap", stable(boot.entries[0].sensitivity.model_dump(mode="json"))
    )
    space = Space(
        method="explicit",
        factors=(
            Factor(
                key="erp_workers",
                target="erp",
                kind="workers",
                unit="workers",
                values=(1, 2, 4),
                assumption="Explicit worker-capacity alternatives in a synthetic scenario.",
            ),
        ),
        cases=({"erp_workers": 1}, {"erp_workers": 2}, {"erp_workers": 4}),
    )
    scenarios = modeled(
        {"design": Design(space=space, digest=config_hash(space))}, request, features
    )
    save("example-structural", stable(scenarios.structural.model_dump(mode="json")))
    black = Features(regime="black", dataset=features.dataset)
    black_req = request_for(Scenario(topology=key, grid=(8,)), black, options())
    black_report = compute(black_req, black)
    portable = Report.model_validate_json(
        json.dumps(stable(black_report.model_dump(mode="json")))
    )
    save("example-evidence", assemble(portable).model_dump(mode="json"))
    observed = advise(
        AdviceInput(scenario=Scenario(topology=key, grid=GRID), current=8)
    )["records"][0]["observation"]
    sequence = Sequence(
        settings=Settings(
            policy="C3",
            minimum=1,
            maximum=32,
            grid=GRID,
            max_up=4,
            max_down=4,
            freshness_ns=15_000_000_000,
            forecast_headroom_ms=15,
            criteria=request.criteria,
        ),
        calibration=Calibration(
            dataset_id=config_hash(features.dataset),
            available_ns=0,
            features=features,
            options=options(),
        ),
        epochs=(
            Epoch.model_validate_json(
                json.dumps(
                    {
                        "time_ns": observed["available_ns"],
                        "current": 8,
                        "observation": observed,
                    }
                )
            ),
        ),
    )
    save("example-advisor", stable(run(sequence).model_dump(mode="json")))


def metric(method, row, topology=None):
    throughput = row.get("throughput_error", {})
    tail = row.get("p95_error", {})
    bias = tail.get("bias")
    return {
        "method": method,
        "regime": row.get("regime", "black" if method == "B0" else "gray"),
        "size": row.get("size", None if method == "B0" else 25),
        "mae": row.get("macro_throughput_mae", throughput.get("mae"))
        if topology is None
        else row["throughput_mae_by_topology"].get(topology),
        "mean_mae": row.get("mean_latency_error", row.get("mean_error", {})).get("mae")
        if topology is None
        else None,
        "p95_bias": bias if topology is None else None,
        "p95_mae": tail.get("mae") if topology is None else None,
        "under": tail.get("under") if topology is None else None,
        "tail_count": tail.get("n", tail.get("count")) if topology is None else None,
        "available": row.get("support", row.get("available"))
        if topology is None
        else None,
        "queries": row["queries"] if topology is None else None,
        "seconds": row["seconds"] if topology is None else None,
        "topology": topology,
    }


def studies():
    pilot, follow, general, controller = [
        read(k)
        for k in (
            "pilot_results",
            "operational_followup_results",
            "generalization_results",
            "controller_evaluation_results",
        )
    ]
    reference = {(r["topology"], r["concurrency"]): r for r in pilot["references"]}
    pilot_points, follow_points, general_points = [], [], []
    for row in pilot["forecasts"]:
        ref = reference[row["topology"], row["concurrency"]]
        pilot_points.append(
            {
                "topology": "invoice-" + row["topology"],
                "n": row["concurrency"],
                "measured": ref["throughput"],
                "measured_p95": ref["p95_ms"],
                "predictions": {
                    k: {"throughput": value["forecast"]}
                    for k, value in row.items()
                    if isinstance(value, dict)
                },
            }
        )
    for row in follow["operating_points"]:
        ref = row["observed"]
        follow_points.append(
            {
                "topology": "invoice-" + row["topology"],
                "n": row["concurrency"],
                "measured": ref["throughput"],
                "measured_p95": ref["p95_ms"],
                "decision": ref["decision"],
                "predictions": {
                    "B0_black": {"throughput": row["B0_throughput_batch_mean"]},
                    **{
                        f"{m}_gray": {
                            "throughput": f["throughput_batch_mean"],
                            "p95": f["p95_ms_batch_mean"],
                            "decision": f["decision"],
                        }
                        for m, f in row["forecast"].items()
                    },
                },
            }
        )
    for row in general["cells"]:
        cases = [
            x
            for x in general["cases"]
            if x["topology"] == row["topology"]
            and x["concurrency"] == row["concurrency"]
            and not x["trace_arm"]
        ]
        general_points.append(
            {
                "topology": row["topology"],
                "n": row["concurrency"],
                "measured": row["throughput"],
                "measured_p95": row["p95_ms"],
                "predictions": {
                    f"{m}_{'black' if m == 'B0' else 'gray'}": {
                        "throughput": f["throughput"],
                        "p95": fmean(tails)
                        if (
                            tails := [
                                x["p95_ms"]
                                for x in cases
                                if x["method"] == m and x["p95_error"] is not None
                            ]
                        )
                        else None,
                    }
                    for m, f in row["predictions"].items()
                },
            }
        )
    documents = [
        "PILOT_RESULTS",
        "OPERATIONAL_FOLLOWUP_RESULTS",
        "GENERALIZATION_RESULTS",
        "CONTROLLER_EVALUATION_RESULTS",
    ]
    for key in documents:
        (OUTPUT / f"{key}.md").write_bytes((RESEARCH / f"{key}.md").read_bytes())
    packs = [
        {
            "id": "pilot",
            "title": "Original invoice pilot",
            "identity": pilot["protocol"],
            "document": documents[0],
            "question": "Can low-load calibration predict invoice throughput under known resource constraints?",
            "design": "Three invoice topologies, N=2–10. The operational criterion was inconclusive because there were no resolved violations.",
            "calibrations": pilot["counts"]["calibration_collections"],
            "references": pilot["counts"]["reference_runs"],
            "metrics": [metric(r["method"], r) for r in pilot["estimators"]]
            + [
                {**metric(r["method"], r, t), "topology": "invoice-" + t}
                for r in pilot["estimators"]
                for t in r["throughput_mae_by_topology"]
            ],
            "points": pilot_points,
            "matrix": pilot["operational"],
            "command": "uv run --offline python -m agentloadlab.pilot_run inspect --root runs/pilot-formal",
        },
        {
            "id": "followup",
            "title": "Invoice operational follow-up",
            "identity": follow["protocol"],
            "document": documents[1],
            "question": "Do controlled forecasts locate the first tested invoice SLO violation?",
            "design": "Three topologies through N=32. Both predictive methods located all three first violations late.",
            "verdict": follow["verdict"],
            "calibrations": follow["slot_status"]["calibration"]["complete"],
            "references": follow["slot_status"]["reference"]["complete"],
            "metrics": [metric(r["method"], r) for r in follow["estimator_comparison"]]
            + [
                {**metric(r["method"], r, t), "topology": "invoice-" + t}
                for r in follow["estimator_comparison"]
                for t in r["throughput_mae_by_topology"]
            ],
            "points": follow_points,
            "matrix": follow["operational"],
            "command": "uv run --offline python -m agentloadlab.pilot_run inspect --protocol research/operational_followup.json --root runs/operational-followup-formal",
        },
        {
            "id": "generalization",
            "title": "Workflow generalization",
            "identity": general["protocol"],
            "document": documents[2],
            "question": "Does throughput forecasting generalize to Support RAG and Software Engineering?",
            "design": "Two families across four topologies. Tail underprediction persisted. No workflow SLO was registered.",
            "calibrations": general["measurement"]["phases"]["calibration"]["status"][
                "complete"
            ],
            "references": general["measurement"]["phases"]["reference"]["status"][
                "complete"
            ],
            "metrics": [
                {
                    **metric(m, r),
                    **(
                        {"topology": t}
                        if t in TOPOLOGIES
                        else {"family": t}
                        if t in FAMILIES
                        else {}
                    ),
                }
                for t, mm in general["comparison"].items()
                for m, r in mm.items()
            ],
            "points": general_points,
            "command": "uv run --offline python -m agentloadlab.pilot_run inspect --protocol research/generalization_protocol.json --root runs/generalization-v1-formal",
        },
        {
            "id": "controller",
            "title": "Scaling advisor evaluation",
            "identity": controller["manifest_sha256"],
            "document": documents[3],
            "question": "Does forecast-informed advice improve realized useful work or reliability?",
            "design": "Twenty trajectories through nominal, reduced and restored capacity. B3 and B4 chose the same actions; fixed concurrency completed the most work.",
            "calibrations": controller["integrity"]["calibration_datasets"],
            "references": controller["integrity"]["measurement_slots"],
            "policies": controller["overall"],
            "workload_policies": controller["by_workload"],
            "command": "uv run --offline python -m agentloadlab.controller_study inspect --root runs/controller-v1-formal",
        },
    ]
    save(
        "studies",
        {
            "documents": documents,
            "studies": packs,
            "windows": [
                {
                    k: r[k]
                    for k in (
                        "topology",
                        "block",
                        "policy",
                        "epoch",
                        "regime",
                        "current",
                        "proposed",
                        "action",
                        "throughput",
                        "p95_ms",
                        "violation",
                        "reasons",
                    )
                }
                for r in controller["windows"]
            ],
        },
    )


if __name__ == "__main__":
    OUTPUT.mkdir(parents=True, exist_ok=True)
    build_catalog()
    studies()
