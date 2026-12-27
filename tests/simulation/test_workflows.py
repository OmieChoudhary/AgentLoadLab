"""Hand-calculated workflow timelines in integer ns."""

from collections import Counter
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from agentloadlab.config import load_config
from agentloadlab.schemas import (
    ExperimentConfig,
    ResourceLimits,
    RetryPolicy,
    ServiceSpec,
    TaskSpec,
    WorkflowSpec,
)
from agentloadlab.simulation.workflows import WorkflowSimulation
from agentloadlab.simulation.workload import Workload

BASE = load_config(Path("configs/invoice-erp.json"))


def node(name, *deps, service=True, **opts):
    return TaskSpec(
        node_id=name,
        kind="tool" if service else "join",
        service=name if service else None,
        depends_on=deps,
        **opts,
    )


def config(nodes, demands, *, workers=1, slots=64, fail=None):
    services = tuple(
        ServiceSpec(
            service_id=k,
            worker_count=workers,
            service_time_ms=d / 1e6,
            failure_probability=(fail or {}).get(k, 0.0),
        )
        for k, d in demands.items()
    )
    sim = BASE.simulation.model_copy(
        update={
            "services": services,
            "limits": ResourceLimits(max_agents=64, max_requests=slots),
        }
    )
    return ExperimentConfig.model_validate(
        {
            **BASE.model_dump(),
            "simulation": sim,
            "workflow": WorkflowSpec(
                workflow_id="test",
                version="v1",
                entry_node=nodes[0].node_id,
                nodes=tuple(nodes),
            ),
        }
    )


def run(cfg, **params):
    work = Workload.model_validate(
        dict(
            {"concurrency": 1, "max_workflows": 1, "duration_ns": 100, "drain_ns": 100},
            **params,
        )
    )
    rows = []
    result = WorkflowSimulation(cfg, work, lambda channel, row: rows.append(row)).run()
    return result, rows


def times(rows, event):
    return [r["timestamp_ns"] for r in rows if r["event"] == event]


def test_a_sequence():
    m, e = run(
        config([node("a"), node("b", "a"), node("c", "b")], {"a": 10, "b": 20, "c": 30})
    )
    assert times(e, "terminal") == [60] and m["attempts"] == 3


def parallel(width=2, join=True):
    names = tuple(f"n{i}" for i in range(width))
    nodes = [node("root", service=False), *(node(k, "root") for k in names)]
    if join:
        nodes.append(node("join", *names))
    return nodes


def test_b_join():
    _m, e = run(config(parallel(), {"n0": 10, "n1": 20, "join": 5}))
    assert times(e, "sent") == [0, 0, 20] and times(e, "terminal") == [25]


@pytest.mark.parametrize("prob,duration", [(0.0, 15), (1.0, 35)])
def test_c_skip(prob, duration):
    cfg = config(
        [node("a"), node("b", "a", branch_rule="missing_receipt"), node("c", "b")],
        {"a": 10, "b": 20, "c": 5},
    )
    m, e = run(cfg, missing_probability=prob)
    assert times(e, "terminal") == [duration] and times(e, "branch") == [10]
    assert m["attempts"] == 2 + int(prob)


def test_d_retry():
    cfg = config(
        [node("x", retry=RetryPolicy(max_retries=1, backoff_ms=3e-6))],
        {"x": 5},
        fail={"x": 0.5},
    )
    # Fixed seed chosen to exercise failure then success. Timing is calculated by hand.
    m, e = run(cfg.model_copy(update={"seed": 0}))
    assert times(e, "sent") == [0, 8] and times(e, "terminal") == [13]
    assert (
        m["counts"]["successful"]
        == m["counts"]["operations"]
        == m["counts"]["retry_attempts"]
        == 1
    )
    assert m["retry_amplification"] == 2


def test_e_contention():
    m, e = run(
        config([node("x")], {"x": 10}), concurrency=2, max_workflows=2, duration_ns=20
    )
    assert times(e, "terminal") == [10, 20] and m["latency"]["mean_ns"] == 15
    assert m["services"]["x"]["utilization"] == 1


@pytest.mark.parametrize("agents", [2, 10])
def test_f_concurrency(agents):
    m, _ = run(
        config(parallel(3, False), {"n0": 10, "n1": 10, "n2": 10}, workers=agents),
        concurrency=agents,
        max_workflows=agents,
    )
    assert (m["peak_agents"], m["peak_backend_execution"]) == (agents, 3 * agents)


def test_g_stale_completion():
    m, e = run(config([node("x")], {"x": 20}), deadline_ns=5)
    assert times(e, "terminal") == [5] and m["counts"]["timed_out"] == 1
    assert times(e, "retired") == [20] and m["backend"]["backend_completed"] == 1
    assert m["services"]["x"]["busy_ns"] == 20


def test_h_overlap():
    cfg = config(
        [node("x", timeout_ms=5e-6, retry=RetryPolicy(max_retries=1))],
        {"x": 12},
        workers=2,
    )
    m, e = run(cfg)
    assert times(e, "sent") == [0, 5] and times(e, "terminal") == [10]
    assert len({r["attempt_id"] for r in e if r["event"] == "sent"}) == 2
    assert (
        m["backend"]["late_completions"]
        == m["peak_backend_execution"]
        == m["retry_amplification"]
        == 2
    )


def test_i_population():
    m, e = run(
        config([node("x")], {"x": 10}, workers=2),
        concurrency=2,
        max_workflows=None,
        duration_ns=30,
    )
    assert times(e, "admitted") == [0, 0, 10, 10, 20, 20]
    assert (
        m["counts"]["measurement_successes"] == 6
        and m["counts"]["drain_completions"] == 0
    )


def test_j_overload():
    # Offers at 0..9, slot held for four ticks; accept 0,4,8.
    m, e = run(
        config([node("x")], {"x": 4}),
        concurrency=None,
        arrival_rate=1e9,
        max_workflows=10,
        duration_ns=10,
        admission_limit=1,
    )
    assert times(e, "admitted") == [0, 4, 8]
    assert m["counts"]["offered"] == 10 and m["counts"]["rejected"] == 7


def test_k_failed_branch():
    m, e = run(config(parallel(), {"n0": 2, "n1": 10, "join": 5}, fail={"n0": 1.0}))
    assert times(e, "sent") == [0, 0] and times(e, "terminal") == [10]
    assert m["counts"]["failed"] == 1 and m["backend"]["backend_completed"] == 2


def test_l_drain_continuation():
    m, e = run(config([node("x"), node("y", "x")], {"x": 4, "y": 5}), duration_ns=3)
    assert times(e, "sent") == [0, 4] and times(e, "terminal") == [9]
    assert (
        m["counts"]["measurement_admissions"]
        == m["outstanding_at_measurement_end"]
        == m["counts"]["drain_completions"]
        == 1
    )
    assert m["throughput_per_s"] == 0


def test_wait_for_client_slot_charged_to_deadline():
    nodes = parallel(join=False)
    nodes[-1] = node("n1", "root", timeout_ms=3e-6)
    m, _e = run(config(nodes, {"n0": 6, "n1": 4}, slots=1))
    assert m["counts"]["attempt_timed_out"] == 1 and m["backend"]["submitted"] == 1


@settings(max_examples=45, deadline=None)
@given(
    st.integers(1, 5),
    st.integers(1, 8),
    st.integers(1, 5),
    st.integers(1, 20),
    st.booleans(),
)
def test_generated_dag_accounting(width, duration, agents, window, branch):
    nodes = parallel(width)
    nodes[1] = node(
        "n0", "root", branch_rule="missing_receipt", retry=RetryPolicy(max_retries=1)
    )
    demands = dict.fromkeys((n.node_id for n in nodes if n.service), duration)
    cfg = config(nodes, demands, slots=2, fail={"n0": 0.35})
    m, e = run(
        cfg,
        concurrency=agents,
        max_workflows=None,
        duration_ns=window,
        drain_ns=10,
        missing_probability=float(branch),
    )
    c = m["counts"]
    assert c["offered"] == c["admitted"] + c["rejected"]
    assert c["admitted"] == sum(
        c[k] for k in ("successful", "failed", "timed_out", "cancelled", "incomplete")
    )
    assert c["retry_attempts"] <= c["initial_attempts"] == c["operations"]
    assert sum(v for k, v in c.items() if k.startswith("attempt_")) == m["attempts"]
    assert m["peak_agents"] <= agents and m["peak_backend_execution"] <= 2
    assert all(
        s["active"] == s["queued"] == 0 and s["acquisitions"] == s["releases"]
        for s in m["services"].values()
    )
    assert Counter(r["workflow_id"] for r in e if r["event"] == "terminal") == Counter(
        r["workflow_id"] for r in e if r["event"] == "admitted"
    )
    for row in (r for r in e if r["event"] == "sent" and r["node_id"] == "join"):
        parents = [
            r
            for r in e
            if r["event"] == "ended"
            and r["workflow_id"] == row["workflow_id"]
            and r["node_id"] != "join"
            and r["outcome"] == "completed"
        ]
        assert len(parents) == width - int(not branch)
        assert all(r["timestamp_ns"] <= row["timestamp_ns"] for r in parents)
        assert (
            sum(
                r["event"] == "sent"
                and r["workflow_id"] == row["workflow_id"]
                and r["node_id"] == "join"
                for r in e
            )
            == 1
        )


def test_workflow_deadline_at_successor_and_backoff():
    m, e = run(config([node("x"), node("y", "x")], {"x": 5, "y": 2}), deadline_ns=5)
    assert times(e, "offered") == [0] and m["counts"]["timed_out"] == 1
    m, e = run(
        config(
            [node("x", retry=RetryPolicy(max_retries=3, backoff_ms=0.00001))],
            {"x": 2},
            fail={"x": 1.0},
        ),
        deadline_ns=5,
    )
    assert times(e, "offered") == [0] and times(e, "terminal") == [5]


def test_background_and_think_streams():
    work = Workload(
        concurrency=1,
        max_workflows=4,
        duration_ns=500_000_000,
        think_ns=1000,
        exponential_think=True,
    )

    def branches(w):
        events = []
        m = WorkflowSimulation(BASE, w, lambda _, r: events.append(r)).run()
        return m, [r["selected"] for r in events if r["event"] == "branch"]

    m, base = branches(work)
    busy, observed = branches(
        work.model_copy(update={"background_per_s": {"erp": 40.0}})
    )
    assert base == observed and len(base) == 4
    assert (
        m["counts"]["background_retired"] == 0
        and busy["counts"]["background_retired"] == 20
    )
    assert busy["backend"]["submitted"] == busy["attempts"] + 20


def test_warmup_censor_and_empty_percentiles():
    m, e = run(config([node("x")], {"x": 10}), warmup_ns=2, duration_ns=3, drain_ns=0)
    assert m["counts"]["warmup_admissions"] == m["counts"]["incomplete"] == 1
    assert m["latency"]["p99_ns"] is None and m["services"]["x"]["utilization"] == 1
    assert e[-1]["censored"]


def test_zero_duration_replacement_progress():
    m, e = run(config([node("x")], {"x": 0}), duration_ns=3, max_workflows=None)
    assert times(e, "admitted") == [0, 1, 2] and m["termination"] == "horizon"


def test_fixed_rate_uses_absolute_schedule():
    _, e = run(
        config([node("x")], {"x": 1}),
        concurrency=None,
        arrival_rate=3.0,
        duration_ns=1_000_000_001,
        max_workflows=4,
    )
    assert times(e, "admitted") == [0, 333_333_334, 666_666_667, 1_000_000_000]


def test_deadline_prevents_sending_waiter_on_same_tick():
    m, e = run(
        config(parallel(join=False), {"n0": 5, "n1": 20}, slots=1), deadline_ns=5
    )
    assert times(e, "sent") == [0] and times(e, "terminal") == [5]
    assert m["counts"]["timed_out"] == 1 and m["counts"]["attempt_cancelled"] == 1
