"""Whole-workflow replay. All hand examples use integer milliseconds."""

import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from agentloadlab.calibration import Observations, RawCase, measured, sample, simulated
from agentloadlab.config import load_config
from agentloadlab.estimators import run
from agentloadlab.estimators.replay import estimate, templates
from agentloadlab.evaluation import (
    Attempt,
    Case,
    Criteria,
    Dataset,
    DeclaredLimit,
    EstimatorInput,
    Features,
    Load,
    NodeEvent,
    Prediction,
    ServiceSLO,
    WhiteModel,
)
from agentloadlab.randomness import random_stream
from agentloadlab.schemas import (
    ResourceLimits,
    ServiceSpec,
    SLODefinition,
    TaskSpec,
    WorkflowSpec,
)
from agentloadlab.simulation.workload import Workload
from agentloadlab.simulation_artifacts import execute

MS = 1_000_000
CRITERIA = Criteria(
    slo=SLODefinition(latency_limit_ms=50, error_rate_limit=0.1, quality_floor=0.9),
    violation_probability=0.05,
    timeout_limit=0.1,
    admission_rejection_limit=0.1,
    min_window_ns=1,
    min_completed=1,
    min_repetitions=1,
    max_backlog_growth_per_s=None,
)


def call(op, start, end, *parents, number=1, outcome="completed", service=None):
    return Attempt(
        operation=op,
        number=number,
        parents=parents,
        service=service or op,
        offered_ns=start * MS,
        sent_ns=start * MS,
        end_ns=None if end is None else end * MS,
        outcome=outcome,
    )


def case(*calls, duration=None, outcome="successful", nodes=()):
    end = (
        max((a.end_ns or 0 for a in calls), default=0)
        if duration is None
        else duration * MS
    )
    return Case(
        workflow=0,
        agent=0,
        start_ns=0,
        end_ns=end if outcome else None,
        outcome=outcome,
        attempts=calls,
        nodes=nodes,
    )


def declared(service="a", workers=1, hold=10, **kwargs):
    return DeclaredLimit(
        service=service,
        workers=workers,
        holding_time_ns=hold * MS if hold else None,
        source="operator_declaration",
        **kwargs,
    )


def query(*cases, limits=(), n=1, rate=None, size=5, model=None, criteria=CRITERIA):
    rows = tuple(
        cases[i % len(cases)].model_copy(update={"workflow": i, "agent": i})
        for i in range(size)
    )
    data = Dataset(
        origin="simulated",
        size=size,
        reference_concurrency=10,
        measurement_duration_ns=200 * MS,
        cutoff_ns=200 * MS,
        workflows=rows,
    )
    return EstimatorInput(
        features=Features(
            regime="white" if model else "gray" if limits else "black",
            dataset=data,
            declared=limits,
            model=model,
        ),
        target=Load(arrival_rate_per_s=rate) if rate else Load(concurrency=n),
        criteria=criteria,
    )


SINGLE = case(call("a", 0, 10))
PARALLEL = case(call("a", 0, 10), call("b", 0, 20), call("j", 20, 25, "a", "b"))
RETRY = case(call("a", 0, 5, outcome="failed"), call("a", 8, 13, number=2))


def test_a_sequential_and_registry():
    seq = case(call("a", 0, 10), call("b", 10, 30, "a"), call("c", 30, 60, "b"))
    inp = query(seq)
    p = run("B3", inp)
    assert p == estimate(inp)
    assert p.mean_ms == p.p95_ms == 60
    assert p.replay.measurement_successes == 3
    assert p.replay.drain_successes == 1
    assert p.throughput_per_s == 15


@pytest.mark.parametrize("timing", ["observed", "declared"])
def test_b_parallel_join_and_work(timing):
    limits = (declared(), declared("b", hold=20), declared("j", hold=5))
    events = []
    p = estimate(
        query(PARALLEL, limits=limits),
        timing=timing,
        max_workflows=1,
        trace=events.append,
    )
    starts = {e.operation: e.time_ns for e in events if e.kind == "offered"}
    assert starts == {"a": 0, "b": 0, "j": 20 * MS}
    assert (
        sum(e.time_ns - starts[e.operation] for e in events if e.kind == "ended")
        == 35 * MS
    )
    assert p.mean_ms == 25
    assert p.replay.peak_backend == (2 if timing == "declared" else None)


def test_c_repeated_instances_are_isolated():
    events = []
    p = estimate(query(SINGLE), duration_ns=100 * MS, trace=events.append)
    assert p.replay.admitted == 10
    for kind in ("admitted", "offered", "ended", "terminal"):
        assert [e.workflow for e in events if e.kind == kind] == list(range(10))
    assert {e.attempt_id for e in events if e.kind == "offered"} == {
        f"r{i}/a/1" for i in range(10)
    }
    assert p.replay.distinct_drawn < 10


def test_d_branch_paths_remain_attached_to_sources():
    def branch(take):
        n = NodeEvent(node="optional", time_ns=10 * MS, kind="branch", value=take)
        extra = (call("optional", 10, 30, "a"),) if take else ()
        return case(call("a", 0, 10), *extra, nodes=(n,))

    events = []
    inp = query(branch(True), branch(False))
    estimate(inp, seed=123, max_workflows=20, duration_ns=800 * MS, trace=events.append)
    terminals = [e for e in events if e.kind == "terminal"]
    assert {e.branches for e in terminals} == {
        (("optional", True),),
        (("optional", False),),
    }
    for e in terminals:
        taken = e.source_workflow % 2 == 0
        assert e.branches == (("optional", taken),)
        assert (
            any(a.operation == "optional" and a.workflow == e.workflow for a in events)
            == taken
        )


@pytest.mark.parametrize("timing", ["observed", "declared"])
def test_e_retry_is_one_family(timing):
    inp = query(RETRY, limits=(declared(hold=5),))
    events = []
    p = estimate(inp, timing=timing, max_workflows=1, trace=events.append)
    assert templates(inp)[0].calls[1].gap_ns == 3 * MS
    assert (
        p.mean_ms,
        p.replay.operations,
        p.replay.attempts,
        p.retry_amplification,
    ) == (13, 1, 2, 2)
    assert [(e.time_ns, e.outcome) for e in events if e.kind == "ended"] == [
        (5 * MS, "failed"),
        (13 * MS, "completed"),
    ]
    assert p.failure_rate == 0


@pytest.mark.parametrize(
    ("workers", "ends", "mean"), [(1, [10, 20], 15), (2, [10, 10], 10)]
)
def test_fg_declared_worker_contention(workers, ends, mean):
    events = []
    inp = query(SINGLE, n=2, limits=(declared(workers=workers),))
    p = estimate(inp, timing="declared", max_workflows=2, trace=events.append)
    assert [e.time_ns for e in events if e.kind == "terminal"] == [x * MS for x in ends]
    assert p.mean_ms == mean
    assert p.replay.peak_backend == workers


def test_h_hidden_worlds_and_access(tmp_path):
    def world(workers):
        directory = tmp_path / f"hidden-{workers}"
        directory.mkdir()
        (directory / "diagnostics.json").write_text(json.dumps({"workers": workers}))
        trace = {
            "provenance": "measured_local",
            "run_id": f"hidden-{workers}",
            "workflows": [
                {
                    "workflow_id": f"invoice{i}",
                    "agent_id": 0,
                    "start_ns": i * 10 * MS,
                    "end_ns": (i + 1) * 10 * MS,
                    "outcome": "ok",
                }
                for i in range(5)
            ],
            "requests": [
                {
                    "workflow_id": f"invoice{i}",
                    "agent_id": 0,
                    "request_id": f"w{i}n0a1",
                    "parent_request_id": None,
                    "service_id": "a",
                    "attempt": 1,
                    "offered_ns": i * 10 * MS,
                    "sent_ns": i * 10 * MS,
                    "terminal_ns": (i + 1) * 10 * MS,
                    "outcome": "ok",
                }
                for i in range(5)
            ],
        }
        path = directory / "public.json"
        path.write_text(json.dumps(trace))
        dataset, _ = sample(measured(path), 5, 8, 0, 50 * MS, 50 * MS)
        return EstimatorInput(
            features=Features(regime="black", dataset=dataset),
            criteria=CRITERIA,
            target=Load(concurrency=2),
        )

    a, b = world(1), world(10)
    assert a.model_dump_json() == b.model_dump_json()
    assert estimate(a).model_dump_json() == estimate(b).model_dump_json()
    assert estimate(a, timing="declared").status == "non_identifiable"
    assert templates(a)[4].operations[0].offered_ns == 0
    assert templates(a)[4].operations[0].end_ns == 10 * MS
    with pytest.raises(ValidationError):
        Features(regime="black", dataset=a.features.dataset, declared=(declared(),))
    means = []
    for workers in (1, 10):
        gray = Features(
            regime="gray",
            dataset=a.features.dataset,
            declared=(declared(workers=workers),),
        )
        inp = EstimatorInput(features=gray, target=a.target, criteria=CRITERIA)
        means.append(estimate(inp, timing="declared", max_workflows=2).mean_ms)
    assert means == [15, 10]


def test_i_old_wait_never_enters_new_holding_demand():
    slow = case(call("a", 0, 30))
    inp = query(slow, n=2, limits=(declared(hold=10),))
    assert estimate(inp, max_workflows=2).mean_ms == 30
    assert estimate(inp, timing="declared", max_workflows=2).mean_ms == 15
    unknown = query(slow, limits=(declared(hold=None),))
    p = estimate(unknown, timing="declared")
    assert p.status == "non_identifiable" and p.mean_ms is None


def test_j_client_timeout_does_not_reveal_backend_completion():
    timeout = case(call("a", 0, 7, outcome="timed_out"), outcome="timed_out")
    inp = query(timeout, limits=(declared(),))
    p = estimate(inp, max_workflows=1)
    assert (p.mean_ms, p.timeout_rate, p.throughput_per_s) == (7, 1, 0)
    assert p.replay.peak_backend is None
    assert estimate(inp, timing="declared").status == "non_identifiable"
    partial = case(call("a", 0, None, outcome=None), outcome=None)
    mixed = query(SINGLE, partial)
    assert templates(mixed)[1].duration_s is None
    p = estimate(mixed)
    assert p.status == "insufficient_data" and p.throughput_per_s is None
    assert p.replay.censored_sources == 2 and p.replay.admitted == 0


def test_k_sample_population_and_target_are_independent():
    inp = query(SINGLE, n=30)
    p = estimate(inp, duration_ns=10 * MS)
    assert (
        p.replay.source_workflows,
        inp.features.dataset.reference_concurrency,
        p.target.concurrency,
    ) == (5, 10, 30)
    assert p.replay.peak_active == p.replay.admitted == 30
    assert p.throughput_per_s == 3000


def test_l_window_inclusive_endpoint_and_drain():
    p = estimate(query(SINGLE), duration_ns=15 * MS, drain_ns=5 * MS)
    assert p.replay.measurement_successes == 1 and p.replay.drain_successes == 1
    assert p.throughput_per_s == pytest.approx(1 / 0.015)
    cut = estimate(query(SINGLE), duration_ns=15 * MS, drain_ns=0)
    assert cut.replay.incomplete == 1 and cut.p95_ms is None and cut.mean_ms == 10
    assert cut.throughput_per_s == p.throughput_per_s
    warm = estimate(query(SINGLE), warmup_ns=10 * MS, duration_ns=20 * MS)
    assert warm.replay.measurement_successes == 3 and warm.replay.latency_samples == 2


def test_m_cross_operation_correlation():
    cases = (
        case(call("a", 0, 10), call("b", 10, 110, "a")),
        case(call("a", 0, 100), call("b", 100, 110, "a")),
    )
    events = []
    p = estimate(query(*cases), duration_ns=2200 * MS, trace=events.append)
    assert p.replay.successful == 20
    assert (p.mean_ms, p.p50_ms, p.p95_ms, p.p99_ms) == (110, 110, 110, 110)
    starts = {e.workflow: e.time_ns for e in events if e.kind == "admitted"}
    assert {e.time_ns - starts[e.workflow] for e in events if e.kind == "terminal"} == {
        110 * MS
    }
    assert {
        e.time_ns - starts[e.workflow]
        for e in events
        if e.operation == "b" and e.kind == "offered"
    } == {10 * MS, 100 * MS}


def test_n_repetition_adds_no_confidence():
    p = estimate(query(SINGLE), duration_ns=1_000 * MS)
    assert (p.replay.source_workflows, p.replay.admitted) == (5, 100)
    assert p.nominal_coverage is p.capacity_interval is p.capacity is None
    assert any("independent observations" in text for text in p.validity_limits)
    assert Prediction.model_validate_json(p.model_dump_json()) == p


def test_queried_service_crossing_ties_and_unsupported_checks():
    parallel = case(call("a", 0, 10), call("b", 0, 10))
    criteria = CRITERIA.model_copy(
        update={
            "service_slos": tuple(
                ServiceSLO(service=s, percentile=95, response_limit_ms=10)
                for s in ("b", "a", "unseen")
            ),
        }
    )
    points = [
        estimate(
            query(parallel, limits=(declared(), declared("b")), n=n, criteria=criteria),
            timing="declared",
            duration_ns=100 * MS,
        )
        for n in (1, 2)
    ]
    assert points[0].candidates == ()
    assert points[1].candidates == ("service.a", "service.b")
    assert all(p.capacity is None and p.nominal_coverage is None for p in points)
    for p in points:
        checks = {c.metric: c for c in p.replay.comparisons}
        assert checks["service.unseen.p95_ms"].exceeded is None
        assert checks["service.a.p95_ms"].observed == 10 * p.target.concurrency
        assert checks["service.b.p95_ms"].exceeded == (p.target.concurrency == 2)
    short = estimate(query(parallel, criteria=criteria), duration_ns=1, drain_ns=0)
    assert all(c.exceeded is None for c in short.replay.comparisons)


def test_open_offers_do_not_slow_down_at_the_cap():
    # Ten offers every 10 ms. A single slot stays busy 30 ms per admission.
    p = estimate(
        query(case(call("a", 0, 30)), rate=100), admission_limit=1, duration_ns=100 * MS
    )
    r = p.replay
    assert (r.offered, r.admitted, r.rejected, r.peak_active) == (10, 4, 6, 1)
    assert (r.measurement_successes, r.drain_successes, p.throughput_per_s) == (
        3,
        1,
        30,
    )
    assert p.rejection_rate == 0.6
    assert (
        estimate(query(SINGLE, rate=100), think_ns=1).status
        == "outside_validated_domain"
    )
    assert (
        estimate(query(SINGLE, n=1), arrivals="poisson").status
        == "outside_validated_domain"
    )
    assert estimate(query(SINGLE, rate=2e9)).status == "outside_validated_domain"


def test_think_time_closed_cap_and_instantaneous_workflows():
    events = []
    p = estimate(
        query(SINGLE, n=8),
        think_ns=5 * MS,
        admission_limit=2,
        duration_ns=45 * MS,
        trace=events.append,
    )
    assert [(e.agent, e.time_ns // MS) for e in events if e.kind == "admitted"] == [
        (0, 0),
        (1, 0),
        (0, 15),
        (1, 15),
        (0, 30),
        (1, 30),
    ]
    assert p.replay.peak_active == 2
    instant = estimate(query(case(duration=0)), duration_ns=5)
    assert instant.replay.admitted == 5 and instant.retry_amplification is None
    assert instant.mean_ms == 0 and instant.throughput_per_s == 1e9


def test_resource_mode_keeps_hold_and_shared_permit_distinct():
    limits = (
        declared("a", shared_pool="pool", shared_capacity=1),
        declared("b", shared_pool="pool"),
        declared("j", hold=5),
    )
    inp = query(PARALLEL, limits=limits)
    p = estimate(inp, timing="declared", max_workflows=1)
    assert (p.mean_ms, p.replay.peak_backend) == (25, 1)
    p = estimate(
        query(SINGLE, n=2, limits=(declared(workers=2, rate_per_s=50),)),
        timing="declared",
        max_workflows=2,
    )
    assert (p.mean_ms, p.p95_ms) == (20, 30)
    ambiguous = query(SINGLE, limits=(declared(shared_pool="p"),))
    assert estimate(ambiguous, timing="declared").status == "non_identifiable"
    with pytest.raises(ValidationError, match="conflicting"):
        query(
            SINGLE,
            limits=(
                declared(shared_pool="p", shared_capacity=2),
                declared("b", shared_pool="p", shared_capacity=1),
            ),
        )
    with pytest.raises(ValidationError, match="pool identity"):
        declared(shared_capacity=1)
    assert (
        estimate(
            query(SINGLE, limits=(declared(workers=None),)), timing="declared"
        ).status
        == "non_identifiable"
    )


def white_model(distribution="constant"):
    return WhiteModel(
        source="declared_simulation_model",
        workflow=WorkflowSpec(
            workflow_id="task",
            version="1",
            entry_node="a",
            nodes=(TaskSpec(node_id="a", kind="tool", service="a"),),
        ),
        services=(
            ServiceSpec(
                service_id="a",
                worker_count=1,
                service_time_ms=10,
                failure_probability=1,
                latency_distribution=distribution,
            ),
        ),
        limits=ResourceLimits(max_agents=1, max_requests=1),
        workload=Workload(concurrency=1, duration_ns=10 * MS),
    )


def test_white_uses_constant_holds_without_drawing_new_failures_or_population_caps():
    model = white_model()
    inp = query(SINGLE, n=2, model=model)
    p = estimate(inp, timing="declared", max_workflows=2)
    assert (p.replay.peak_active, p.replay.successful, p.mean_ms) == (2, 2, 15)
    varying = estimate(
        query(SINGLE, model=white_model("exponential")), timing="declared"
    )
    assert varying.reasons == ("constant_leaf_service_required",)
    with pytest.raises(ValidationError, match="forbidden"):
        Features(regime="gray", dataset=inp.features.dataset, model=model)
    assert (
        estimate(
            query(SINGLE, model=model, limits=(declared(),)), timing="declared"
        ).status
        == "non_identifiable"
    )


def test_no_dependencies_invented_from_call_order():
    inp = query(
        case(call("a", 0, 10), call("b", 10, 20)), limits=(declared(), declared("b"))
    )
    assert templates(inp)[0].calls[1].predecessors == ()
    assert estimate(inp).mean_ms == 20
    assert any("ambiguous" in text for text in estimate(inp).validity_limits)
    assert estimate(inp, timing="declared").reasons == (
        "missing_or_ambiguous_dependencies",
    )


def test_impossible_trace_relationships():
    with pytest.raises(ValueError, match="success after unresolved failure"):
        templates(query(case(call("a", 0, 10, outcome="failed"))))
    skip = NodeEvent(node="a", kind="branch", time_ns=0, value=False)
    with pytest.raises(ValueError, match="inconsistent branch"):
        templates(query(case(call("a", 0, 10), nodes=(skip,))))
    with pytest.raises(ValueError, match="duplicate decision"):
        templates(query(case(nodes=(skip, skip))))
    with pytest.raises(ValueError, match="retry changed parents"):
        estimate(
            query(
                case(
                    call("a", 0, 2),
                    call("b", 2, 4, "a", outcome="failed"),
                    call("b", 4, 6, number=2),
                )
            )
        )
    with pytest.raises(ValidationError, match="unresolved parent"):
        case(call("a", 0, 10), call("b", 1, 15, "a"))


def test_preserve_failures_and_observed_retry_after_client_timeout():
    failed = case(call("a", 0, 5, outcome="failed"), outcome="failed")
    retried = case(call("a", 0, 5, outcome="timed_out"), call("a", 8, 13, number=2))
    events = []
    p = estimate(query(failed, retried), duration_ns=500 * MS, trace=events.append)
    assert 0 < p.failure_rate < 1 and p.timeout_rate == 0
    terminals = [e for e in events if e.kind == "terminal"]
    assert all(
        (e.outcome == "failed") == (e.source_workflow % 2 == 0) for e in terminals
    )
    assert p.replay.attempts == p.replay.failed + 2 * p.replay.successful
    assert p.replay.operations == p.replay.admitted
    assert p.replay.peak_backend is None


@pytest.mark.parametrize("timing", ["observed", "declared"])
def test_deadline_in_backoff_and_completion_ties(timing):
    inp = query(RETRY, limits=(declared(hold=5),))
    p = estimate(inp, timing=timing, max_workflows=1, deadline_ns=6 * MS)
    assert (p.replay.attempts, p.timeout_rate, p.mean_ms) == (1, 1, 6)
    p = estimate(inp, timing=timing, max_workflows=1, deadline_ns=13 * MS)
    assert p.replay.successful == 1 and p.timeout_rate == 0


def test_deadline_in_a_local_gap_cannot_disclose_a_future_branch():
    future = NodeEvent(node="later", kind="branch", time_ns=18 * MS, value=False)
    inp = query(case(call("a", 0, 10), nodes=(future,), duration=20))
    events = []
    p = estimate(inp, max_workflows=1, deadline_ns=12 * MS, trace=events.append)
    assert p.replay.timed_out == 1 and p.mean_ms == 12
    assert all(e.source_workflow is None and not e.branches for e in events)
    assert [e.kind for e in events].count("terminal") == 1


def test_target_deadline_does_not_free_a_declared_worker():
    # One 10 ms hold, no queue. At 6 ms the closed client times out and
    # replaces the workflow, but the declared permit is held until 10 ms.
    inp = query(SINGLE, limits=(declared(queue_limit=0),))
    p = estimate(inp, timing="declared", max_workflows=2, deadline_ns=6 * MS)
    assert p.reasons == ("unobserved_backend_rejection",)
    assert p.replay.timed_out == 1 and p.replay.successful == 0


def test_budget_stops_do_not_extrapolate_truncated_runs():
    for n, options, reason in [
        (1, {"max_events": 2}, "max_events"),
        (100_000_000, {"max_events": 2}, "pending_event_limit"),
        (100_000_000, {"max_instances": 1}, "max_instances"),
    ]:
        p = estimate(query(SINGLE, n=n), **options)
        assert p.status == "abstained" and p.reasons == (reason,)
        assert p.replay.incomplete == p.replay.admitted
        assert p.throughput_per_s is p.mean_ms is None
    p = estimate(
        query(SINGLE, n=2, limits=(declared(queue_limit=0),)), timing="declared"
    )
    assert p.reasons == ("unobserved_backend_rejection",)
    assert p.throughput_per_s is None
    for change in ({"min_completed": 6}, {"min_window_ns": 201 * MS}):
        assert (
            estimate(query(SINGLE, criteria=CRITERIA.model_copy(update=change))).status
            == "insufficient_data"
        )


def test_simulation_observable_artifact_round_trip(tmp_path):
    config = load_config(Path("configs/invoice-erp.json"))
    work = Workload(concurrency=1, duration_ns=600 * MS)
    observable = execute(config, work, tmp_path, True) / "observable"
    observations = simulated(
        observable / "workflows.jsonl", observable / "requests.jsonl"
    )
    dataset, _ = sample(
        observations, 5, 83, 0, work.duration_ns, work.duration_ns + work.drain_ns
    )
    inp = EstimatorInput(
        features=Features(regime="black", dataset=dataset),
        target=Load(concurrency=2),
        criteria=CRITERIA,
    )
    inp = EstimatorInput.model_validate_json(inp.model_dump_json())
    events = []
    p = estimate(inp, trace=events.append)
    assert p.status == "predicted" and p.replay.source_workflows == 5
    assert any(e.branches for e in events)
    starts = {e.workflow: e.time_ns for e in events if e.kind == "admitted"}
    for e in events:
        if e.kind == "terminal":
            w = dataset.workflows[e.source_workflow]
            assert e.time_ns - starts[e.workflow] == w.end_ns - w.start_ns
            assert e.outcome == w.outcome


def test_seeds_and_fresh_processes_without_privileged_access():
    inp = query(
        SINGLE,
        RETRY,
        PARALLEL,
        rate=250,
        limits=(declared(), declared("b"), declared("j")),
    )
    before = inp.model_dump_json()

    def sequence(seed):
        events = []
        predicted = estimate(
            inp, arrivals="poisson", timing="declared", seed=seed, trace=events.append
        )
        return predicted.model_dump_json(), [
            [e.workflow, e.time_ns, e.kind, e.source_workflow, e.attempt_id]
            for e in events
        ]

    expected = sequence(41)
    random_stream(41, "service", "arbitrary").random()
    assert sequence(41) == expected

    def selections(records):
        return [x[3] for x in sorted(records) if x[2] == "terminal"]

    assert selections(sequence(42)[1]) != selections(expected[1])
    assert (
        estimate(inp, arrivals="poisson", timing="declared", seed=41).model_dump_json()
        == expected[0]
    )
    assert inp.model_dump_json() == before
    script = """
import sys, json
from agentloadlab.estimators.replay import estimate
from agentloadlab.evaluation import EstimatorInput
inp=EstimatorInput.model_validate_json(sys.stdin.read())
events=[]
def block(event, args):
    if event=='open' or event.startswith('socket.'):
        raise AssertionError(event)
sys.addaudithook(block)
p=estimate(inp,arrivals='poisson',timing='declared',seed=41,trace=events.append)
assert not {'agentloadlab.config','agentloadlab.fixture','agentloadlab.local_backend',
            'agentloadlab.simulation_artifacts','agentloadlab.calibration'} & sys.modules.keys()
print(json.dumps([p.model_dump_json(),[
    [e.workflow, e.time_ns, e.kind, e.source_workflow, e.attempt_id] for e in events
]]))
"""
    for salt in ("1", "193"):
        output = subprocess.check_output(
            [sys.executable, "-c", script],
            input=before,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": salt},
        )
        assert json.loads(output) == list(expected)


@settings(max_examples=30, deadline=None)
@given(
    size=st.sampled_from([5, 10, 25]),
    n=st.integers(1, 8),
    workers=st.integers(1, 6),
    seed=st.integers(0, 300),
    drain=st.integers(0, 100),
    timing=st.sampled_from(["observed", "declared"]),
)
def test_bounded_replay_invariants(size, n, workers, seed, drain, timing):
    limits = tuple(
        declared(s, workers=workers, hold=5, shared_pool="p", shared_capacity=workers)
        for s in ("a", "b", "j")
    )
    inp = query(SINGLE, PARALLEL, RETRY, limits=limits, size=size, n=n)
    before = inp.model_dump_json()
    events = []
    opts = {
        "duration_ns": 50 * MS,
        "drain_ns": drain * MS,
        "timing": timing,
        "seed": seed,
    }
    p = estimate(inp, **opts, trace=events.append)
    assert p == estimate(inp, **opts)
    assert inp.model_dump_json() == before
    assert p.status == "predicted"
    r = p.replay
    assert r.admitted == r.offered == r.successful + r.incomplete
    assert r.measurement_successes + r.drain_successes == r.successful
    assert r.peak_active <= n and (r.peak_backend is None or r.peak_backend <= workers)
    assert r.source_workflows == size and r.distinct_drawn <= size
    offered = {e.attempt_id: e for e in events if e.kind == "offered"}
    ends = {e.attempt_id: e for e in events if e.kind == "ended"}
    assert offered.keys() == ends.keys() and r.attempts == len(offered)
    assert r.operations == sum(e.number == 1 for e in offered.values())
    assert Counter(e.workflow for e in events if e.kind == "terminal") == Counter(
        range(r.admitted)
    )
    for key, e in offered.items():
        assert ends[key].time_ns >= e.time_ns
        if e.number == 2:
            assert e.time_ns == ends[f"r{e.workflow}/a/1"].time_ns + 3 * MS
        if e.operation == "j":
            assert e.time_ns == max(
                ends[f"r{e.workflow}/{s}/1"].time_ns for s in ("a", "b")
            )
    if r.incomplete:
        assert p.p95_ms is None
    json.dumps(p.model_dump(mode="json"), allow_nan=False)


@settings(max_examples=15, deadline=None)
@given(a=st.integers(1, 99), b=st.integers(1, 99), seed=st.integers(0, 65535))
def test_template_pairing_is_invariant_to_unrelated_metadata(a, b, seed):
    def pair(x):
        return case(call("a", 0, x), call("b", x, 100, "a"))

    def project(identity):
        cases = {}
        for i in range(5):
            row = pair(a if i % 2 else b)
            cases[f"{identity}-workflow-{i}"] = RawCase(
                agent=f"{identity}-agent-{i}",
                start=0,
                end=row.end_ns,
                outcome=row.outcome,
                attempts={f"{identity}-{op.operation}": op for op in row.attempts},
            )
        dataset, _ = sample(
            Observations("simulated", identity, cases), 5, 42, 0, 200 * MS, 200 * MS
        )
        return EstimatorInput(
            features=Features(regime="black", dataset=dataset),
            target=Load(concurrency=2),
            criteria=CRITERIA,
        )

    inp = project("world-one")
    other = project(f"private-capacity-{seed}")
    assert inp.model_dump_json() == other.model_dump_json()
    events = []
    p = estimate(inp, trace=events.append, seed=seed)
    assert p.model_dump_json() == estimate(other, seed=seed).model_dump_json()
    assert p.mean_ms == 100
    assert p.replay.attempts == 2 * p.replay.admitted
    assert p.replay.measurement_successes == 4
    assert (
        p.model_dump_json()
        == estimate(
            EstimatorInput.model_validate_json(inp.model_dump_json()), seed=seed
        ).model_dump_json()
    )
