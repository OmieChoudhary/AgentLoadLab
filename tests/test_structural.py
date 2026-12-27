"""Finite grid arithmetic and end-to-end structural isolation checks."""

import json
import os
import subprocess
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from test_prediction_cli import invoke
from test_stochastic import choice, request
from test_trace_replay import SINGLE, call, case, declared, query, white_model

from agentloadlab.config import config_hash
from agentloadlab.estimators.stochastic import Options
from agentloadlab.prediction_runs import Request, compute
from agentloadlab.scenarios import UNITS, Design, Factor, Grid, Space, apply
from agentloadlab.structural import analyze, crossing, envelope, robust


def factor(name="a", vals=(1, 2), kind="workers", ref=None):
    return Factor(
        key=name + "_" + kind,
        target=name,
        kind=kind,
        unit=UNITS[kind],
        values=vals,
        reference=ref,
        assumption="synthetic example",
    )


def grid(*fs):
    return Space(method="factorial", factors=fs)


def study(x, space, m="B1"):
    f = x.features
    req = Request(
        action="sweep",
        methods=(m,),
        targets=(x.target,),
        features_digest=config_hash(f),
        regime=f.regime,
        sources=5,
        origin="simulated",
        censored=0,
        reference_concurrency=10,
        window_ns=200000000,
        cutoff_ns=200000000,
        declarations=(),
        criteria=None,
        simulation=Options(duration_ns=50000000, repetitions=2)
        if m in ("B3", "B4")
        else None,
        replay_timing="declared",
        design=Design(space=space, digest=config_hash(space)),
    )
    return compute(req, f)


def rates(report):
    return [r.entries[0].prediction.throughput_per_s for r in report.scenarios]


def test_a_workers():
    x = query(
        case(call("a1", 0, 35, service="a"), call("a2", 35, 70, "a1", service="a"))
    )
    report = study(
        x,
        grid(
            factor(vals=(1, 2, 4, 8, 16)),
            factor(vals=(20000000,), kind="holding_time_ns"),
        ),
    )
    assert rates(report) == [25, 50, 100, 200, 400]
    assert report.structural.points[0].responses["bound_per_s"].scenarios.width == 375


def test_b_migration():
    x = query(
        case(call("db", 0, 40), call("inference", 40, 50, "db")),
        limits=(declared("inference"),),
    )
    report = study(x, grid(factor("db", (1, 2, 4, 8))))
    assert rates(report) == [25, 50, 100, 100]
    p = report.structural.points[0]
    assert p.migration == "changed"
    assert list(p.candidates.values()) == [
        ("service.db",),
        ("service.db",),
        ("service.db", "service.inference"),
        ("service.inference",),
    ]


def test_c_quota():
    x = query(case(*(call(str(i), i, i + 1, service="api") for i in range(4))))
    assert rates(study(x, grid(factor("api", (100, 200, 400), "rate_per_s")))) == [
        25,
        50,
        100,
    ]


def test_d_same():
    assert envelope({"a": 10, "b": 10}).width == 0


def test_efq_changes():
    s = Space(method="ofat", factors=(factor(vals=(3, 2, 1), ref=1),))
    e = analyze(s, {"ref": 100, "c": 95, "b": 125}, None).ranked[0]
    assert (
        e.changes[1].delta == 25
        and e.changes[1].relative == 0.25
        and e.changes[1].slope == 25
    )
    assert e.direction == "non_monotonic" and e.response.width == 30
    assert (
        analyze(s, {"ref": 0, "c": 95, "b": 125}, None).ranked[0].changes[1].relative
        is None
    )


def test_g_count():
    s = grid(
        factor("db", (1, 2, 3)),
        factor("inference"),
        factor("api", (50, 100), "rate_per_s"),
    )
    assert len({tuple(r.items()) for r in s.generate()}) == s.count == 12


@pytest.mark.parametrize(("last", "expected"), [(40, 0), (60, 20), (None, None)])
def test_hi_interactions(last, expected):
    s = grid(factor(vals=(2, 1)), factor("b"))
    a = analyze(s, {"hl": 20, "hh": last, "ll": 10, "lh": 30}, None)
    assert a.interaction == expected
    if last is None:
        assert not a.fixing and a.scenarios.valid == 3


def test_jkp_slo():
    ok = "predicted_pass"
    yes = robust([ok] * 3)
    mixed = robust([ok, ok, "predicted_failure"])
    missing = robust([ok, ok, "unsupported"])
    assert mixed.state == "mixed" and mixed.passes == 2
    assert missing.state == "incomplete" and missing.unknown == 1
    assert crossing([yes, missing]) == "indeterminate"
    assert crossing([yes, yes]) == "right_censored"
    assert crossing([mixed, yes]) == "non_monotonic"


def test_lr_isolated():
    x = query(SINGLE)
    original = x.model_dump_json()
    r = study(x, grid(factor()))
    assert r.entries[0].prediction.status == "non_identifiable"
    assert r.request.regime == "black" and r.scenarios[0].request.regime == "gray"
    assert rates(r) == [100, 200]
    assert x.model_dump_json() == original
    assert (
        study(x, grid(factor(vals=(3, 4)))).entries[0].prediction
        == r.entries[0].prediction
    )


def test_m_fixing():
    a = analyze(
        grid(factor(), factor("b")),
        dict(zip("abcd", [10, 20, 50, 60], strict=True)),
        None,
    )
    assert a.scenarios.width == 50
    assert [(v.worst, v.reduction) for v in a.fixing.values()] == [(10, 40), (40, 10)]


def test_o_explosion():
    s = grid(*(factor(str(i), tuple(range(1, 101))) for i in range(12)))
    assert s.count == 100**12
    with pytest.raises(ValueError, match="budget"):
        s.generate()
    with pytest.raises(ValueError, match="budget"):
        study(query(SINGLE), s)


@given(st.lists(st.integers(1, 1000), min_size=1, max_size=7, unique=True))
@settings(max_examples=20)
def test_properties(vals):
    s = grid(factor(vals=tuple(vals)), factor("b"))
    assert s.generate() == s.generate() and s.count == len(vals) * 2
    z = envelope({str(v): v for v in vals})
    assert z.low == min(vals) and z.high == max(vals)
    json.dumps(z.model_dump(), allow_nan=False)


@pytest.mark.parametrize(
    ("kind", "v"),
    [
        ("workers", 0),
        ("workers", 1.2),
        ("failure_probability", 1.1),
        ("queue_limit", -1),
        ("rate_per_s", float("inf")),
        ("max_retries", -1),
    ],
)
def test_domains(kind, v):
    with pytest.raises(ValueError):
        factor(vals=(v,), kind=kind)


def test_explicit_and_units():
    f = Factor(
        key="x",
        kind="workers",
        unit="workers",
        grid=Grid(start=1, step=2, count=3),
        target="a",
        assumption="test",
    )
    assert Space(
        method="explicit", factors=(f,), cases=({"x": 5}, {"x": 1})
    ).generate() == ({"x": 5}, {"x": 1})
    with pytest.raises(ValueError):
        Factor.model_validate({**f.model_dump(), "unit": "ms"})
    with pytest.raises(ValueError):
        grid(f, f)
    with pytest.raises(ValueError):
        Space(method="ofat", factors=(f,))
    with pytest.raises(ValueError):
        study(query(SINGLE), grid(factor("fake")))
    with pytest.raises(ValueError):
        study(query(SINGLE), grid(factor(kind="shared_capacity")))


@pytest.mark.parametrize("m", ["B2", "B3", "B4"])
def test_supported_estimators(m):
    x = query(SINGLE, n=2, limits=(declared(),))
    before = x.model_dump_json()
    r = study(x, grid(factor()), m)
    assert rates(r)[0] < rates(r)[1]
    assert x.model_dump_json() == before
    if m == "B4":
        seeds = [
            [v.seed for v in t.entries[0].prediction.monte_carlo.repetitions]
            for t in r.scenarios
        ]
        assert seeds[0] == seeds[1]


def test_white_and_workflow():
    x = query(SINGLE, model=white_model())
    assert rates(study(x, grid(factor()))) == [100, 200]
    y = request(choice(True), choice(False), branch=True, retry=True)
    s = grid(
        factor("workflow", (0, 1), "missing_probability"),
        factor("a", (0, 1), "max_retries"),
    )
    f, _ = apply(y.features, s, s.generate()[0], "B4")
    assert (
        f.declared_missing_probability == 0
        and f.declared_workflow.nodes[0].retry.max_retries == 0
    )
    assert y.features.declared_workflow.nodes[0].retry.max_retries == 1
    assert rates(study(y, s, "B4"))[0] > rates(study(y, s, "B4"))[-1]


def test_cli_artifacts(tmp_path):
    data = tmp_path / "features.json"
    data.write_text(query(SINGLE).features.model_dump_json())
    path = tmp_path / "space.json"
    path.write_text(grid(factor()).model_dump_json())
    args = [
        "sensitivity",
        data,
        "--estimator",
        "B1",
        "--scenarios",
        path,
        "--concurrency-grid",
        "1,2",
        "--output",
        tmp_path,
        "--json",
    ]
    assert invoke(*args, "--dry-run")["evaluations"] == 6
    invoke(*args, "--max-scenarios", 1, code=2)
    invoke(*args, "--arrival-rate", 1, code=2)

    def launch(seed):
        return json.loads(
            subprocess.check_output(
                ["agentloadlab", "predict", *map(str, args)],
                env=dict(os.environ, PYTHONHASHSEED=str(seed)),
            )
        )

    out = launch(1)
    assert out["structural"] == launch(2)["structural"]
    folder = Path(out["directory"])
    assert invoke("inspect", folder, "--json") == out
    (folder / "predictions.json").write_text("{}")
    assert "digest" in invoke("inspect", folder, code=2)


def test_n_invoice_link_and_sweep():
    import sys

    log = subprocess.check_output([sys.executable, "examples/structural.py"], text=True)
    assert "30.0 30.0 valid 0.7 abstained 0.3" in log
    path = Path(
        next(
            x.removeprefix("Verified ")
            for x in log.splitlines()
            if x.startswith("Verified ")
        )
    )
    result = invoke("inspect", path, "--json")
    assert result["request"]["design"]["original_regime"] == "black"
    assert [p["slo"]["state"] for p in result["structural"]["points"]] == [
        "all_pass",
        "mixed",
        "mixed",
    ]
    assert result["structural"]["highest_all_pass"] == 2


def test_negative_control_and_partial():
    x = query(SINGLE)
    report = study(x, grid(factor()))
    assert report.outcome == "partial"
    r = study(x, grid(factor()), "B4")
    assert not r.structural.points[0].valid and r.structural.points[0].abstentions == 2
    assert not r.structural.points[0].responses["throughput_per_s"].fixing
    assert r.structural.points[0].slo.unknown == 2
    assert r.entries[0].prediction.regime == "black"


def test_aggregate_budget_and_pool():
    s = grid(factor("bus", (1, 2), "shared_capacity"))
    x = query(
        SINGLE, limits=(declared(shared_pool="bus", shared_capacity=1, workers=4),)
    )
    assert rates(study(x, s)) == [100, 200]
    d = Design(space=s, digest=config_hash(s), event_budget=29)
    with pytest.raises(ValueError, match="budget"):
        d.plan(1, 1, 10, 1)
    with pytest.raises(ValueError, match="budget"):
        d.plan(20, 100, 0, 1)


def test_incompatible_and_unseen():
    with pytest.raises(ValueError, match="does not model"):
        study(query(SINGLE), grid(factor(kind="queue_limit")))
    x = request(choice(False), branch=True)
    with pytest.raises(ValueError, match="unknown"):
        study(x, grid(factor("b")))
