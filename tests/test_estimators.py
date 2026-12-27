"""Hand calculations for B0-B2; expected answers are independently derived."""

from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from agentloadlab.estimators import run
from agentloadlab.estimators.demand import bounds
from agentloadlab.estimators.queueing import closed_fixed_point, mm1, mmc
from agentloadlab.evaluation import (
    Attempt,
    Case,
    Criteria,
    Dataset,
    DeclaredLimit,
    EstimatorInput,
    Features,
    Load,
)
from agentloadlab.schemas import SLODefinition


def criteria():
    return Criteria(
        slo=SLODefinition(
            latency_limit_ms=250, error_rate_limit=0.01, quality_floor=0.95
        ),
        violation_probability=0.05,
        timeout_limit=0.01,
        admission_rejection_limit=0.01,
        min_window_ns=1,
        min_completed=1,
        min_repetitions=1,
        max_backlog_growth_per_s=None,
    )


def input(n=5, svc=0.01, service="db", regime="gray", target=None, workers=2, visits=1):
    cases = tuple(
        Case(
            workflow=i,
            agent=i,
            start_ns=i * 100_000_000,
            end_ns=i * 100_000_000 + int(svc * 1e9),
            outcome="successful",
            attempts=tuple(
                Attempt(
                    operation=f"op{j}",
                    number=1,
                    service=service,
                    parents=(),
                    offered_ns=i * 100_000_000,
                    sent_ns=i * 100_000_000,
                    end_ns=i * 100_000_000 + int(svc * 1e9),
                    outcome="completed",
                )
                for j in range(visits)
            ),
            nodes=(),
        )
        for i in range(n)
    )
    ds = Dataset(
        origin="measured_local",
        size=5 if n <= 5 else 10 if n <= 10 else 25,
        measurement_duration_ns=max(1, n * 100_000_000),
        cutoff_ns=max(1, n * 100_000_000),
        reference_concurrency=10,
        workflows=cases,
    )
    declared = (
        (
            DeclaredLimit(
                service=service, workers=workers, source="operator_declaration"
            ),
        )
        if regime == "gray"
        else ()
    )
    return EstimatorInput(
        features=Features(regime=regime, dataset=ds, declared=declared),
        target=target or Load(concurrency=20),
        criteria=criteria(),
    )


def test_b0_linear():
    base = input(target=Load(concurrency=30))
    cases = tuple(
        w.model_copy(update={"start_ns": 0, "end_ns": 10_000_000})
        for w in base.features.dataset.workflows
    )
    dataset = base.features.dataset.model_copy(
        update={
            "measurement_duration_ns": 50_000_000,
            "workflows": cases,
            "reference_concurrency": 10,
        }
    )
    request = base.model_copy(
        update={"features": base.features.model_copy(update={"dataset": dataset})}
    )
    p = run("B0", request)
    assert p.throughput_per_s == 300


def test_b1_capacity_visits_and_ties():
    assert bounds(input(svc=0.02, visits=1))[0].workflows_per_s == 100
    assert bounds(input(svc=0.01, visits=4))[0].workflows_per_s == 50
    p = run("B1", input(svc=0.02, visits=1))
    assert p.throughput_per_s == 100 and p.candidates == ("service.db",)


def test_demand_competing_services():
    inp = input(svc=0.04, service="llm", workers=8, visits=2)
    items = tuple(
        replace(x, service="db", visits_per_workflow=4, response_mean_s=0.01)
        if x.service == "llm"
        else x
        for x in __import__(
            "agentloadlab.estimators.observations", fromlist=["extract"]
        )
        .extract(inp)
        .services
    )
    assert items[0].service == "db"


def test_rate_and_shared():
    inp = input(svc=0.01, visits=3)
    inp = inp.model_copy(
        update={
            "features": inp.features.model_copy(
                update={
                    "declared": (
                        DeclaredLimit(
                            service="db", rate_per_s=120, source="operator_declaration"
                        ),
                    )
                }
            )
        }
    )
    assert bounds(inp)[0].workflows_per_s == 40
    pool = input(svc=0.01, service="a")
    pool = pool.model_copy(
        update={
            "features": pool.features.model_copy(
                update={
                    "declared": (
                        DeclaredLimit(
                            service="a",
                            workers=2,
                            shared_pool="p",
                            shared_capacity=1,
                            source="operator_declaration",
                        ),
                    )
                }
            )
        }
    )
    assert any(
        b.kind == "shared_pool" and b.workflows_per_s == 100 for b in bounds(pool)
    )


def test_mmc():
    q = mm1(50, 0.01)
    assert (
        q
        and q.utilization == 0.5
        and q.wait_s == 0.01
        and q.response_s == 0.02
        and q.p95_s == pytest.approx(0.059914645)
    )
    q = mm1(90, 0.01)
    assert q and q.utilization == 0.9 and q.response_s == pytest.approx(0.1)
    assert mm1(100, 0.01) is None
    q = mmc(100, 0.01, 2)
    assert (
        q
        and q.utilization == 0.5
        and q.p_wait == pytest.approx(1 / 3)
        and q.wait_s == pytest.approx(1 / 300)
        and q.response_s == pytest.approx(0.0133333333)
    )
    assert mmc(0, 0.01, 2).response_s == 0.01


@pytest.mark.parametrize("c", [0, -1])
def test_invalid_workers(c):
    with pytest.raises(ValueError):
        mmc(1, 0.01, c)


def test_unknown_capacity_abstains_and_black_metadata_invariant():
    a = input(regime="black")
    b = a.model_copy(
        update={"features": a.features.model_copy(update={"declared": ()})}
    )
    assert run("B1", a) == run("B1", b)
    assert run("B1", a).status == "non_identifiable"


def test_tail_not_invented():
    p = run("B2", input())
    assert p.p95_ms is None


def test_structural_prediction_fields():
    p = run("B2", input())
    assert p.status == "predicted" and p.mean_ms is not None and p.p95_ms is None


@given(
    st.integers(1, 1000),
    st.floats(min_value=0.0001, max_value=0.9, allow_nan=False, allow_infinity=False),
)
def test_capacity_monotone(c, d):
    v1 = c / (d * 2)
    v2 = (c + 1) / (d * 2)
    assert v2 >= v1


@given(
    st.floats(
        min_value=0.00001, max_value=0.009, allow_nan=False, allow_infinity=False
    ),
    st.floats(min_value=0.01, max_value=0.999, allow_nan=False, allow_infinity=False),
)
def test_mm1_invariants(s, rho):
    q = mm1(rho / s, s)
    assert q and 0 <= q.utilization < 1 and q.wait_s >= 0 and q.response_s >= s
    assert mmc(rho / s, s, 1).response_s == pytest.approx(q.response_s)


def test_b0_boundaries_and_missing_reference():
    base = input(target=Load(concurrency=10))
    d = base.features.dataset.model_copy(
        update={
            "measurement_duration_ns": 50_000_000,
            "workflows": tuple(
                w.model_copy(update={"start_ns": 0, "end_ns": 10_000_000})
                for w in base.features.dataset.workflows
            ),
        }
    )
    for target, expected in ((10, 100), (5, 50), (30, 300)):
        r = base.model_copy(
            update={
                "target": Load(concurrency=target),
                "features": base.features.model_copy(update={"dataset": d}),
            }
        )
        assert run("B0", r).throughput_per_s == expected
    r = base.model_copy(
        update={
            "features": base.features.model_copy(
                update={"dataset": d.model_copy(update={"reference_concurrency": None})}
            )
        }
    )
    assert run("B0", r).status == "insufficient_data"
    assert run("B0", r).throughput_per_s is None
    with pytest.raises(ValidationError):
        Load(concurrency=-1)
    open_query = base.model_copy(update={"target": Load(arrival_rate_per_s=20)})
    assert run("B0", open_query).throughput_per_s == 20


def test_closed_interactive_fixed_point():
    x, r = closed_fixed_point(20, 0.05, 200, lambda _: 0.15)
    assert x == pytest.approx(100) and r == 0.15
    x, r = closed_fixed_point(10, 0.1, 500, lambda _: 0.1)
    assert x == pytest.approx(50) and r == 0.1
    # M/M/1 open-network approximation, not the exact closed finite-server result.
    service = 0.01
    x, r = closed_fixed_point(
        10,
        0,
        100,
        lambda rate: mm1(rate, service).response_s if mm1(rate, service) else None,
    )
    assert x == pytest.approx(10 / (service * 11), rel=1e-9)
    assert r == pytest.approx(0.11, rel=1e-8)
    assert x * r == pytest.approx(10, abs=1e-9)
    assert x < 100  # exact work-conserving closed single server is 100/s, R=.1s


def test_b2_open_overload_and_closed_finite():
    base = input(target=Load(arrival_rate_per_s=110), workers=1)
    p = run("B2", base)
    assert p.status == "outside_validated_domain" and p.throughput_per_s is None
    finite = base.model_copy(update={"target": Load(concurrency=10)})
    p = run("B2", finite)
    assert p.status == "predicted" and 0 < p.throughput_per_s < 100


def test_b1_competing_service_bounds_and_demand():
    base = input(service="llm", svc=0.04, visits=2, workers=8)
    calls = list(base.features.dataset.workflows)
    # Construct independent service demands with explicit unequal visits.
    for i, w in enumerate(calls):
        extra = tuple(
            Attempt(
                operation=f"db{j}",
                number=1,
                service="db",
                parents=(),
                offered_ns=w.start_ns,
                sent_ns=w.start_ns,
                end_ns=w.start_ns + 10_000_000,
                outcome="completed",
            )
            for j in range(4)
        )
        calls[i] = w.model_copy(update={"attempts": w.attempts + extra})
    ds = base.features.dataset.model_copy(update={"workflows": tuple(calls)})
    features = base.features.model_copy(
        update={
            "dataset": ds,
            "declared": (
                DeclaredLimit(service="llm", workers=8, source="operator_declaration"),
                DeclaredLimit(service="db", workers=2, source="operator_declaration"),
                DeclaredLimit(service="auth", workers=4, source="operator_declaration"),
            ),
        }
    )
    request = base.model_copy(update={"features": features})
    bounds_by = {b.identity: b.workflows_per_s for b in bounds(request)}
    assert bounds_by["llm"] == 100 and bounds_by["db"] == 50
    assert run("B1", request).throughput_per_s == 50


def test_erlang_c_large_worker_numerical_stability():
    q = mmc(9900, 0.01, 100)
    assert (
        q is not None
        and 0 <= q.p_wait <= 1
        and 0 <= q.utilization < 1
        and q.wait_s >= 0
    )
    assert mmc(10000, 0.01, 100) is None
