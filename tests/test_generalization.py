import asyncio
from pathlib import Path

import pytest

from agentloadlab.calibration import measured
from agentloadlab.config import load_config
from agentloadlab.fixture import Summary, measure
from agentloadlab.fixture_observations import PublicTrace
from agentloadlab.pilot_adapters import controlled
from agentloadlab.randomness import random_stream
from agentloadlab.simulation.workflows import WorkflowSimulation
from agentloadlab.simulation.workload import Workload

CONFIGS = Path("configs")
MS = 1_000_000


@pytest.mark.parametrize(
    ("topology", "selected", "expected", "parallel", "join", "optional"),
    [
        ("support-retrieval", False, 53, ("retrieve",), "assemble", "knowledge"),
        (
            "support-retrieval",
            True,
            67,
            ("retrieve", "knowledge"),
            "assemble",
            "knowledge",
        ),
        ("engineering-inference", False, 67, ("metadata", "context"), "plan", "revise"),
        ("engineering-inference", True, 83, ("metadata", "context"), "plan", "revise"),
    ],
)
def test_hand_computed_dag(topology, selected, expected, parallel, join, optional):
    cfg = load_config(CONFIGS / f"{topology}.json")
    work = Workload(
        duration_ns=100 * MS,
        concurrency=1,
        max_workflows=1,
        missing_probability=float(selected),
    )
    rows = []
    result = WorkflowSimulation(cfg, work, lambda name, row: rows.append(row)).run()
    assert WorkflowSimulation(cfg, work).run() == result
    assert result["latency"]["p95_ns"] == expected * MS
    assert result["counts"]["successful"] == 1
    offered = {r["node_id"]: r for r in rows if r["event"] == "offered"}
    ended = {r["node_id"]: r for r in rows if r["event"] == "ended"}
    assert (optional in offered) == selected
    assert len({offered[n]["timestamp_ns"] for n in parallel}) == 1
    assert offered[join]["timestamp_ns"] == max(
        ended[n]["timestamp_ns"] for n in parallel
    )


@pytest.mark.parametrize("topology", ("support-api", "engineering-tools"))
def test_pool_admission_and_boundaries(topology):
    cfg = load_config(CONFIGS / f"{topology}.json")
    work = Workload(duration_ns=8 * MS, drain_ns=0, concurrency=4, max_workflows=4)
    hard = WorkflowSimulation(cfg, work).run()
    assert hard["counts"]["incomplete"] == 4
    assert hard["throughput_per_s"] == 0
    drained = WorkflowSimulation(
        cfg, work.model_copy(update={"drain_ns": 300 * MS})
    ).run()
    assert drained["counts"]["drain_completions"] == 4
    assert drained["counts"]["successful"] == 4
    deadline = WorkflowSimulation(
        cfg, work.model_copy(update={"deadline_ns": 5 * MS})
    ).run()
    assert deadline["counts"]["timed_out"] == 4
    saturated = Workload(
        duration_ns=100 * MS, arrival_rate=1000, admission_limit=8, max_workflows=48
    )
    report = WorkflowSimulation(cfg, saturated).run()
    counts = report["counts"]
    assert counts["offered"] == counts["admitted"] + counts["rejected"] == 48
    assert counts["rejected"] > 0
    assert report["pools"]["shared-tools"]["peak_active"] == 2
    declarations = controlled(cfg)
    pooled = [
        limit for limit in declarations.limits if limit.shared_pool == "shared-tools"
    ]
    assert len(pooled) == 2 and {limit.shared_capacity for limit in pooled} == {2}


@pytest.mark.parametrize(
    ("topology", "join", "parents", "optional"),
    [
        ("support-retrieval", "assemble", {"retrieve", "knowledge"}, "knowledge"),
        ("engineering-inference", "plan", {"metadata", "context"}, "revise"),
    ],
)
def test_rich_fixture_readback(tmp_path, topology, join, parents, optional):
    cfg = load_config(CONFIGS / f"{topology}.json")
    family = cfg.workflow.workflow_id
    seed = next(
        s
        for s in range(100)
        if random_stream(s, "workflow", f"{family}1").random() < 0.5
    )
    root = asyncio.run(
        measure(cfg.model_copy(update={"seed": seed}), tmp_path, 0.05, 1)
    )
    path = root / "observations.json"
    trace = PublicTrace.model_validate_json(path.read_bytes())
    summary = Summary.model_validate_json((root / "summary.json").read_bytes())
    assert trace.instrumentation == "client_dag_v1" and trace.workflow_family == family
    assert trace.workflows[0].workflow_id == f"{family}1"
    assert summary.offered == len(trace.workflows)
    assert trace.workflows[0].outcome == "ok"
    assert "utilization" not in trace.model_dump()
    case = measured(path).cases[f"{family}1"]
    join_attempt = next(a for a in case.attempts.values() if a.operation == join)
    assert set(join_attempt.parents) == parents
    assert next(n for n in case.nodes if n.node == optional).value is True
    sparse = measured(path, sparse=True).cases[f"{family}1"]
    assert not sparse.nodes
    assert all(len(a.parents) <= 1 for a in sparse.attempts.values())


@pytest.mark.parametrize("topology", ("support-api", "engineering-tools"))
def test_fixture_attempt_deadline_and_retry_identity(tmp_path, topology):
    cfg = load_config(CONFIGS / f"{topology}.json")
    root_node, *rest = cfg.workflow.nodes
    workflow = cfg.workflow.model_copy(
        update={
            "nodes": (
                root_node.model_copy(
                    update={
                        "timeout_ms": 0.1,
                        "retry": root_node.retry.model_copy(update={"max_retries": 1}),
                    }
                ),
                *rest,
            ),
        }
    )
    directory = asyncio.run(
        measure(cfg.model_copy(update={"workflow": workflow}), tmp_path, 0.05, 1)
    )
    trace = PublicTrace.model_validate_json(
        (directory / "observations.json").read_bytes()
    )
    case = measured(directory / "observations.json").cases[
        trace.workflows[0].workflow_id
    ]
    assert [(a.operation, a.number, a.outcome) for a in case.attempts.values()] == [
        ("intake", 1, "timed_out"),
        ("intake", 2, "timed_out"),
    ]
    assert trace.workflows[0].outcome == "failed"


def test_offer_cap_withholds_only_generalization_scores():
    from types import SimpleNamespace

    from agentloadlab.pilot_adapters import Query
    from agentloadlab.pilot_findings import score_row

    query = Query(
        topology="engineering-inference",
        batch=1,
        concurrency=32,
        size=25,
        method="B4",
        regime="black",
        trace_arm="rich",
    )
    prediction = SimpleNamespace(
        status="predicted",
        throughput_per_s=300,
        p95_ms=100,
        mean_ms=85,
        reasons=(),
        assumptions=(),
        replay=None,
        monte_carlo=SimpleNamespace(
            repetitions=[
                SimpleNamespace(
                    counts={
                        "offered": 1500,
                        "successful": 1500,
                        "failed": 0,
                        "incomplete": 0,
                        "cancelled": 0,
                        "timed_out": 0,
                    }
                )
            ]
        ),
    )
    record = SimpleNamespace(
        query=query,
        result=SimpleNamespace(
            prediction=prediction,
            error=None,
            guarded=False,
            throughput_kind="forecast",
            seconds=1,
        ),
        slo=SimpleNamespace(
            decision="unknown", joint=None, latency=None, failure=None, rejection=None
        ),
    )
    ref = {"throughput": 100, "mean_ms": 300, "p95_ms": 400}
    protocol = SimpleNamespace(
        workflow_families={"engineering-inference": "engineering-agent"},
        slo=None,
        budget=SimpleNamespace(max_offers_per_realization=1500),
    )
    row = score_row(record, ref, protocol)
    assert row["status"] == "guard_termination" and row["reasons"] == (
        "offer_budget_exhausted",
    )
    assert all(
        row[key] is None for key in ("numerical_error", "mean_error", "p95_error")
    )
    protocol.workflow_families = {}
    assert score_row(record, ref, protocol)["numerical_error"].signed == 200
