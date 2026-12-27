"""Hand checks A-Q for conditional Monte Carlo prediction."""

import json
import math
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError
from test_trace_replay import (
    MS,
    PARALLEL,
    RETRY,
    SINGLE,
    call,
    case,
    declared,
    query,
    white_model,
)

from agentloadlab.calibration import sample, simulated
from agentloadlab.config import load_config
from agentloadlab.estimators import run
from agentloadlab.estimators.stochastic import (
    Options,
    aggregate,
    empirical,
    estimate,
    fit,
)
from agentloadlab.evaluation import (
    DeclaredLimit,
    Features,
    NodeEvent,
    Prediction,
    ServiceSLO,
    WhiteModel,
)
from agentloadlab.monte_carlo import describe
from agentloadlab.randomness import derive_seed, random_stream
from agentloadlab.schemas import RetryPolicy, TaskSpec, WorkflowSpec
from agentloadlab.simulation.workload import Workload
from agentloadlab.simulation_artifacts import execute

ONE = Options(repetitions=1, max_workflows=1)


def request(
    *rows,
    retry=False,
    probability=None,
    branch=False,
    failure=0.0,
    timeout=None,
    hold=5,
):
    nodes = [
        TaskSpec(
            node_id="a",
            service="a",
            kind="tool",
            timeout_ms=timeout,
            retry=RetryPolicy(max_retries=int(retry), backoff_ms=3),
        )
    ]
    limits = [declared(hold=hold, failure_probability=failure)]
    if branch:
        nodes.append(
            TaskSpec(
                node_id="b",
                service="b",
                kind="tool",
                depends_on=("a",),
                branch_rule="missing_receipt",
            )
        )
        limits.append(declared("b", hold=20))
    base = query(*(rows or (SINGLE,)), size=10 if len(rows) == 10 else 5)
    features = Features(
        regime="gray",
        declared=tuple(limits),
        dataset=base.features.dataset,
        declared_missing_probability=probability,
        declared_workflow=WorkflowSpec(
            workflow_id="task", version="1", entry_node="a", nodes=tuple(nodes)
        ),
    )
    return base.model_copy(update={"features": features})


def choice(take):
    return case(
        call("a", 0, 5),
        *((call("b", 5, 25, "a"),) if take else ()),
        nodes=(NodeEvent(node="b", kind="branch", time_ns=5 * MS, value=take),),
    )


def test_a_fixed():
    p = run("B4", query(SINGLE, limits=(declared(),)))
    assert p.mean_ms == p.p95_ms == 10
    assert p.monte_carlo.variation["throughput_per_s"].sd == 0
    assert all(
        r.pressure[0].busy_ns == 1000 * MS and r.counts["successful"] == 100
        for r in p.monte_carlo.repetitions
    )
    assert Prediction.model_validate_json(p.model_dump_json()) == p


def test_b_support():
    values = (10 * MS, 20 * MS, 30 * MS)
    assert sum(values) / len(values) == 20 * MS
    samples = [empirical(values, 42, str(i)) for i in range(40)]
    assert set(samples) == set(values)
    assert samples == [empirical(values, 42, str(i)) for i in range(40)]
    with pytest.raises(ValueError):
        empirical((), 1, "id")


def test_c_white_exponential():
    model = white_model("exponential")
    p = estimate(query(SINGLE, model=model), options=ONE)
    seed = derive_seed(0, "monte_carlo", "B4-v1", "0")
    u = random_stream(seed, "latency", "a", "w0/a/1").random()
    expected = round(-10 * MS * math.log1p(-u))
    assert expected > 0 and p.mean_ms == expected / MS
    assert p.failure_rate == 1


@pytest.mark.parametrize("probability", [0.0, 1.0])
def test_d_declared_routes(probability):
    x = request(choice(False), branch=True, probability=probability)
    assert fit(x).decisions[0].origin == "declared"
    assert estimate(x, options=ONE).mean_ms == 5 + 20 * probability


def test_e_reached_denominator():
    failed = case(call("a", 0, 5, outcome="failed"), outcome="failed")
    x = request(
        *([choice(True)] * 3 + [choice(False)] * 5 + [failed] * 2),
        branch=True,
        failure=0.2,
    )
    d = fit(x).decisions[0]
    assert (d.taken, d.reached, d.probability) == (3, 8, 3 / 8)


@pytest.mark.parametrize(("workers", "ends"), [(1, [10, 20]), (2, [10, 10])])
def test_f_contention(workers, ends):
    events = []
    x = query(SINGLE, n=2, limits=(declared(workers=workers),))
    p = estimate(
        x,
        options=Options(max_workflows=2, repetitions=1),
        trace=lambda ch, row: events.append(row),
    )
    assert [e["latency_ns"] / MS for e in events if e["event"] == "terminal"] == ends
    assert p.mean_ms == sum(ends) / 2


def test_g_fork():
    x = query(
        PARALLEL, limits=(declared(), declared("b", hold=20), declared("j", hold=5))
    )
    p = estimate(x, options=ONE)
    assert p.mean_ms == 25
    assert sum(r.busy_ns for r in p.monte_carlo.repetitions[0].pressure) == 35 * MS


def test_h_generated_retry():
    # Addressed uniforms for seed 1 straddle 0.5. The source already has a retry.
    p = estimate(
        request(RETRY, retry=True, failure=0.5),
        options=Options(seed=1, repetitions=1, max_workflows=1),
    )
    c = p.monte_carlo.repetitions[0].counts
    assert (c["attempt_failed"], c["attempt_completed"], c["retry_attempts"]) == (
        1,
        1,
        1,
    )
    assert (p.mean_ms, p.retry_amplification, p.failure_rate) == (13, 2, 0)
    assert estimate(query(RETRY), options=ONE).status == "non_identifiable"


def test_i_hidden_worlds_and_regime_checks():
    x = query(SINGLE, n=2)
    worlds = []
    for workers in (1, 10):
        gray = query(SINGLE, n=2, limits=(declared(workers=workers),))
        worlds.append(
            estimate(
                x.model_copy(
                    update={
                        "features": Features(
                            regime="black", dataset=gray.features.dataset
                        )
                    }
                ),
                options=ONE,
            )
        )
        with pytest.raises(ValidationError):
            Features(
                regime="black",
                dataset=x.features.dataset,
                declared=gray.features.declared,
            )
    assert worlds[0] == worlds[1] and worlds[0].capacity is None
    assert estimate(x, options=Options(timing="resource")).status == "non_identifiable"
    for d in (
        declared(workers=None),
        declared(hold=None),
        declared(shared_pool="pool"),
    ):
        assert estimate(query(SINGLE, limits=(d,))).status == "non_identifiable"


def test_j_no_old_queue():
    old = case(call("a", 0, 30))
    assert estimate(query(old, limits=(declared(),)), options=ONE).mean_ms == 10
    assert estimate(query(old), options=ONE).mean_ms == 30


def test_k_mcse():
    d = describe([90, 100, 110])
    assert (d.mean, d.sd, d.mcse) == (100, 10, 10 / math.sqrt(3))
    assert describe([90]).mcse is describe([90]).sd is None
    assert describe([]) is None


def test_l_count():
    report = estimate(
        query(SINGLE), options=Options(repetitions=100, max_workflows=1)
    ).monte_carlo
    assert report.source_workflows == 5 and report.completed == 100
    assert len({r.seed for r in report.repetitions}) == 100


def test_m_failed_repetition():
    p = estimate(query(SINGLE), options=Options(max_events=1, repetitions=2))
    assert p.status == "failed" and p.monte_carlo.failed == 2
    assert p.throughput_per_s is p.mean_ms is None
    assert not p.monte_carlo.variation
    assert all(
        not r.metrics and r.counts["incomplete"] for r in p.monte_carlo.repetitions
    )


def test_n_drain():
    p = estimate(query(SINGLE), options=Options(duration_ns=5 * MS, drain_ns=5 * MS))
    assert p.throughput_per_s == 0 and p.mean_ms == 10
    assert p.monte_carlo.repetitions[0].counts["drain_completions"] == 1
    cut = estimate(query(SINGLE), options=Options(duration_ns=5 * MS, drain_ns=0))
    assert (
        cut.p95_ms is None and cut.monte_carlo.repetitions[0].counts["incomplete"] == 1
    )
    assert all(v is None for v in cut.monte_carlo.violation_frequency.values())


def test_o_prefix_and_independence():
    x = request(choice(True), choice(False), branch=True)
    p = estimate(x, options=Options(max_workflows=10))
    q = estimate(x, options=Options(repetitions=10, max_workflows=10))
    assert p.monte_carlo.repetitions == q.monte_carlo.repetitions[:5]
    assert len({r.metrics["mean_ms"] for r in q.monte_carlo.repetitions}) > 1


def test_p_unseen_branch():
    x = request(choice(False), branch=True)
    d = fit(x).decisions[0]
    assert d.probability == 0 and d.origin == "estimated"
    assert any("unobserved route" in t for t in fit(x).limitations)
    assert estimate(request(branch=True)).status == "non_identifiable"


def test_q_unequal_latency_cohorts():
    # Twenty 10 ms completions and one 100 ms completion. Pooled rank 20.
    fast = estimate(query(SINGLE), options=Options(repetitions=1, max_workflows=20))
    slow = estimate(query(case(call("a", 0, 100))), options=ONE)
    rows = fast.monte_carlo.repetitions + slow.monte_carlo.repetitions
    m = aggregate(5, 0, rows, Counter({10 * MS: 20, 100 * MS: 1}))
    assert m.variation["p95_ms"].mean == 55 and m.pooled_p95_ms == 10


@settings(max_examples=20, deadline=None)
@given(
    seed=st.integers(0, 999),
    workers=st.integers(1, 4),
    n=st.integers(1, 10),
    prob=st.floats(0, 1),
)
def test_accounting_immutability_and_streams(seed, workers, n, prob):
    limit = DeclaredLimit(
        service="a",
        workers=workers,
        intrinsic_samples_ns=(MS, 2 * MS, 3 * MS),
        source="operator_declaration",
        failure_probability=prob,
    )
    x = query(SINGLE, n=n, limits=(limit,))
    before = x.model_dump_json()
    opts = Options(seed=seed, repetitions=2, max_workflows=12)
    events = []
    p = estimate(x, options=opts, trace=lambda ch, row: events.append(row))
    assert estimate(x, options=opts) == p and before == x.model_dump_json()
    json.dumps(p.model_dump(mode="json"), allow_nan=False)
    assert all(
        e["execution_ns"] in (MS, 2 * MS, 3 * MS)
        for e in events
        if e["event"] == "retired"
    )
    for r in p.monte_carlo.repetitions:
        c = r.counts
        assert r.peak_backend <= workers and r.peak_agents <= n
        assert c["offered"] == c["successful"] + c["failed"] == c["operations"] == 12
        assert c["retry_attempts"] == 0


def test_fresh_process_no_file_or_network_access():
    x = query(SINGLE, case(call("a", 0, 20)), rate=100)
    code = """
import sys
from agentloadlab.evaluation import EstimatorInput
from agentloadlab.estimators.stochastic import estimate,Options
x=EstimatorInput.model_validate_json(sys.stdin.read())
def guard(event,args):
    if event=="open" or event.startswith("socket."):
        raise AssertionError(event)
sys.addaudithook(guard)
print(estimate(x, options=Options(arrivals="poisson",repetitions=2)).model_dump_json())
assert not {"agentloadlab.fixture","agentloadlab.local_backend","agentloadlab.config","agentloadlab.simulation_artifacts"} & sys.modules.keys()
"""
    for salt in ("11", "95"):
        value = subprocess.check_output(
            [sys.executable, "-c", code],
            input=x.model_dump_json(),
            text=True,
            env={**os.environ, "PYTHONHASHSEED": salt},
        )
        assert (
            value.strip()
            == estimate(
                x, options=Options(arrivals="poisson", repetitions=2)
            ).model_dump_json()
        )


def test_invoice_calibration_and_white_model(tmp_path):
    cfg = load_config(Path("configs/invoice-erp.json"))
    work = Workload(concurrency=1, duration_ns=500 * MS)
    out = execute(cfg, work, tmp_path, True) / "observable"
    ds, _ = sample(
        simulated(out / "workflows.jsonl", out / "requests.jsonl"),
        5,
        9,
        0,
        500 * MS,
        1500 * MS,
    )
    model = WhiteModel(
        source="declared_simulation_model",
        workflow=cfg.workflow,
        services=cfg.simulation.services,
        limits=cfg.simulation.limits,
        workload=work,
    )
    for features in (
        Features(dataset=ds, regime="black"),
        Features(dataset=ds, regime="white", model=model),
    ):
        x = query(SINGLE).model_copy(update={"features": features})
        p = estimate(x, options=Options(repetitions=2, max_workflows=6))
        assert p.status == "predicted" and p.monte_carlo.completed == 2


def test_service_threshold_and_open_cap():
    x = query(SINGLE, rate=200)
    x = x.model_copy(
        update={
            "criteria": x.criteria.model_copy(
                update={
                    "service_slos": (
                        ServiceSLO(service="a", percentile=95, response_limit_ms=5),
                    )
                }
            )
        }
    )
    p = estimate(x, options=Options(admission_limit=1, duration_ns=50 * MS))
    assert p.candidates == ("service.a",) and p.rejection_rate == 0.5
    assert p.monte_carlo.violation_frequency["service.a.p95"] == 1


def test_censoring_and_missing_failure_classification():
    partial = case(call("a", 0, None, outcome=None), outcome=None)
    assert estimate(query(SINGLE, partial)).status == "insufficient_data"
    failed = case(call("a", 0, 5, outcome="failed"), outcome="failed")
    assert estimate(query(failed, limits=(declared(),))).reasons == (
        "classify_failures_or_declare_probability",
    )
    timed = case(call("a", 0, 5, outcome="timed_out"), outcome="timed_out")
    x = query(timed, limits=(declared(),))
    assert fit(x).resources[0].failure_origin == "assumed"
    assert fit(x).timings[0].response_ns == ()
    assert estimate(query(timed)).status == "non_identifiable"
    assert estimate(request(RETRY)).status == "non_identifiable"


def test_retry_after_timeout_keeps_abandoned_hold():
    x = request(retry=True, timeout=2, hold=10)
    r = estimate(x, options=ONE).monte_carlo.repetitions[0]
    assert r.counts["attempt_timed_out"] == 2
    assert r.counts["late_backend_completions"] == 2
    assert r.pressure[0].busy_ns == 20 * MS and r.peak_backend == 1


def test_delay_generates_new_pairings_and_excludes_backend_records():
    x = query(
        case(call("a", 0, 1), call("b", 1, 11, "a")),
        case(call("a", 0, 10), call("b", 10, 11, "a")),
    )
    events = []
    estimate(
        x,
        options=Options(max_workflows=50, repetitions=1),
        trace=lambda ch, row: events.append((ch, row)),
    )
    assert not any(ch == "backend" for ch, _ in events)
    assert {r["latency_ns"] for _, r in events if r["event"] == "terminal"} == {
        2 * MS,
        11 * MS,
        20 * MS,
    }


def test_mixed_guard_failure_is_retained():
    rows = estimate(query(SINGLE), options=ONE).monte_carlo.repetitions
    stopped = estimate(
        query(SINGLE), options=Options(repetitions=1, max_events=1)
    ).monte_carlo.repetitions
    m = aggregate(5, 0, rows + stopped, Counter({10 * MS: 1}))
    assert (
        m.completed == m.failed == 1 and m.variation == {} and m.pooled_p95_ms is None
    )
    with pytest.raises(ValidationError):
        Options(repetitions=101)


@settings(max_examples=12, deadline=None)
@given(seed=st.integers(0, 9999), p=st.floats(0, 1))
def test_generated_branch_and_retry_limits(seed, p):
    x = request(
        choice(True), choice(False), retry=True, branch=True, probability=p, failure=0.4
    )
    opts = Options(seed=seed, repetitions=1, max_workflows=15)
    events = []
    r = estimate(
        x, options=opts, trace=lambda ch, row: events.append(row)
    ).monte_carlo.repetitions[0]
    taken = {
        e["workflow_id"] for e in events if e["event"] == "branch" and e["selected"]
    }
    started = {
        e["workflow_id"] for e in events if e["event"] == "sent" and e["node_id"] == "b"
    }
    assert taken == started
    assert r.counts["retry_attempts"] <= r.counts["admitted"]
