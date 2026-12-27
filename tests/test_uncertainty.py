"""Independent checks for conditional workflow resampling."""

import json
import os
import subprocess
from itertools import product
from math import sqrt
from statistics import mean, pstdev, pvariance

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from test_prediction_cli import invoke
from test_stochastic import choice, request
from test_trace_replay import RETRY, SINGLE, call, case, declared, query

from agentloadlab.config import config_hash
from agentloadlab.estimators import run
from agentloadlab.estimators.stochastic import Options, estimate
from agentloadlab.evaluation import Bounds
from agentloadlab.uncertainty import (
    Bootstrap,
    bootstrap,
    draw,
    metrics,
    project,
    summarize,
)


def check(inp, m="B1", cfg=None):
    cfg = cfg or Bootstrap(replicates=10, retain=True)
    opt = Options(duration_ns=50_000_000, repetitions=3, seed=cfg.seed)

    def fit(x):
        return estimate(x, options=opt) if m == "B4" else run(m, x)

    return bootstrap(
        cfg,
        cfg.plan(5, 3, 100000, 10000) if m == "B4" else cfg.plan(5),
        inp,
        fit(inp),
        fit,
        lambda p: "no_slo",
    )


def test_a_constant():
    u = check(query(SINGLE, limits=(declared(),)))
    m = u.metrics["bound_per_s"]
    assert m.status == "degenerate" and m.sd == 0 and m.upper == m.lower == 100
    assert u.candidate_frequencies["service.a"] == pytest.approx(1)


def test_bc_exact_non_linear_refits():
    # Controlled zero-wait calls where the observed proxy coincides with demand.
    x = query(SINGLE, case(call("a", 0, 30)), limits=(declared(hold=None),))
    samples = [project(x, p) for p in product(range(2), repeat=2)]
    values = [run("B1", s).mean_ms / 10 for s in samples]
    assert values == [1, 2, 2, 3]
    assert (
        mean(values) == 2 and pvariance(values) == 0.5 and pstdev(values) == sqrt(0.5)
    )
    assert summarize(2, values, 4, 0, 0.9).sd == pytest.approx(sqrt(2 / 3))
    bounds = [run("B1", s).throughput_per_s for s in samples]
    assert bounds == pytest.approx([100, 50, 50, 100 / 3])
    assert mean(bounds) == pytest.approx(175 / 3)
    assert run("B1", project(x, (0, 1))).throughput_per_s == 50


@given(st.integers(0, 10000), st.integers(0, 100))
@settings(max_examples=20)
def test_deh_whole_records(seed, i):
    x = query(
        RETRY,
        case(call("a", 0, 10), call("b", 0, 100)),
        case(call("a", 0, 100), call("b", 0, 10)),
        case(call("a", 0, None, outcome=None), outcome=None),
    )
    raw = x.model_dump_json()
    cfg = Bootstrap(seed=seed)
    pos = draw(cfg, 5, i)
    assert pos == draw(cfg, 5, i)
    y = project(x, pos)
    assert len(pos) == 5 and x.model_dump_json() == raw
    for j, w in enumerate(y.features.dataset.workflows):
        assert w.workflow == j and 0 <= pos[j] < 5
        assert (
            w.model_copy(update={"workflow": pos[j]})
            == x.features.dataset.workflows[pos[j]]
        )


@given(st.integers(0, 2000))
def test_f_group_integrity(seed):
    cfg = Bootstrap(method="cluster", groups=(0, 0, 1, 1, 1), seed=seed)
    a = draw(cfg, 5, 0)
    b = draw(Bootstrap(method="hierarchical", groups=cfg.groups, seed=seed), 5, 0)
    assert a in [x + y for x, y in product([(0, 1), (2, 3, 4)], repeat=2)]
    assert [cfg.groups[i] for i in a] == [cfg.groups[i] for i in b]


def test_g_single_group():
    u = check(
        query(SINGLE, limits=(declared(),)),
        cfg=Bootstrap(method="cluster", groups=(0,) * 5),
    )
    assert u.abstentions == 20 and u.group_sizes == (5,)
    assert u.metrics["bound_per_s"].lower is None


def test_in_fixed_model_and_execution_noise():
    u = check(request(failure=0.4), "B4")
    assert u.metrics["throughput_per_s"].sd == 0
    assert u.mean_inner_mcse > 0 and u.mean_inner_sd > 0 and u.sources == 5
    assert u.inner_mcse_count == 10


def test_jk_refitted_decisions(monkeypatch):
    from agentloadlab.estimators import stochastic

    original = stochastic.fit
    observed = []

    def record(*args, **kwargs):
        result = original(*args, **kwargs)
        observed.append(result.decisions[0].probability)
        return result

    monkeypatch.setattr(stochastic, "fit", record)
    u = check(request(choice(True), choice(False), branch=True), "B4")
    assert observed == [0.6] + [
        sum(i % 2 == 0 for i in r.positions) / 5 for r in u.rows
    ]
    assert len(set(observed)) > 1
    observed.clear()
    u = check(request(choice(False), branch=True), "B4")
    assert observed == [0] * 11 and "unobserved branch" in str(u.warnings)


def test_l_unknown():
    u = check(query(SINGLE))
    assert u.abstentions == 10 and u.metrics["bound_per_s"].valid == 0
    assert u.reasons == {"capacity_not_identified": 10}


def test_m_mixed():
    x = query(SINGLE, limits=(declared(),))
    p = run("B1", x)
    cfg = Bootstrap(replicates=5)

    def outcomes():
        yield p
        yield p
        yield run("B1", query(SINGLE))
        yield estimate(request(), options=Options(max_events=1, repetitions=1))
        raise RuntimeError

    seq = outcomes()
    u = bootstrap(cfg, cfg.plan(5), x, p, lambda _: next(seq), lambda _: "no_slo")
    assert (u.failures, u.abstentions, u.guards) == (1, 1, 1)
    assert (
        u.metrics["bound_per_s"].valid == 2
        and u.metrics["bound_per_s"].unavailable == 3
    )
    assert u.metrics["bound_per_s"].mean == 100


def test_o_prefix_and_paired():
    x = query(SINGLE, case(call("a", 0, 20)), limits=(declared(),))
    a = check(x)
    b = check(x, cfg=Bootstrap(retain=True))
    c = check(x, "B2")
    assert a.rows == b.rows[:10]
    assert [r.positions for r in a.rows] == [r.positions for r in c.rows]
    assert c.metrics["throughput_per_s"].sd > 0


def test_p_nearest_rank():
    s = summarize(1, list(range(1, 21)), 20, 0, 0.9)
    assert (s.lower, s.median, s.upper) == (1, 10, 19)
    assert summarize(None, [1], 1, 0, 0.8).upper is None


@given(st.lists(st.integers(0, 2000), min_size=2, max_size=50))
def test_order(values):
    s = summarize(None, values, len(values), 0, 0.95)
    assert s.lower <= s.median <= s.upper
    json.dumps(s.model_dump(), allow_nan=False)


def test_q_censored():
    p = run("B1", query(SINGLE, limits=(declared(),)))
    assert "capacity" not in metrics(
        p.model_copy(
            update={"capacity": 32, "capacity_interval": Bounds(lower=32, upper=None)}
        )
    )


def test_r_no_exposure():
    u = check(query(SINGLE), "B0")
    assert u.abstentions == 10 and not any(u.draw_sizes)
    assert u.metrics["throughput_per_s"].valid == 0


def test_cli(tmp_path):
    path = tmp_path / "features.json"
    x = query(SINGLE, limits=(declared(),))
    path.write_text(x.features.model_dump_json())
    args = [
        "uncertainty",
        path,
        "--estimator",
        "B1",
        "--concurrency",
        2,
        "--output",
        tmp_path,
        "--json",
        "--retain-replicates",
    ]
    assert invoke(*args, "--dry-run")["executions"] == 21
    for bad in (
        ["--level", "nan"],
        ["--bootstrap-replicates", 501],
        ["--method", "cluster"],
        ["--inner-repetitions", 1],
    ):
        invoke(*args, *bad, code=2)
    groups = tmp_path / "map.json"

    def grouped(labels):
        groups.write_text(
            json.dumps(
                {
                    "labels": labels,
                    "dataset_digest": config_hash(x.features.dataset),
                    "partition": "calibration",
                }
            )
        )
        return invoke(*args, "--method", "cluster", "--groups", groups)

    result = grouped(["private-A"] * 2 + ["private-B"] * 3)
    assert "private-" not in str(result)
    assert (
        result["entries"][0]["sensitivity"]
        == grouped(["b"] * 2 + ["a"] * 3)["entries"][0]["sensitivity"]
    )
    from pathlib import Path

    folder = Path(result["directory"])
    assert invoke("inspect", folder, "--json") == result
    (folder / "predictions.json").write_text("{}")
    assert "digest" in invoke("inspect", folder, code=2)


def test_fresh_process_nested_limits(tmp_path):
    path = tmp_path / "features.json"
    path.write_text(request(failure=0.2).features.model_dump_json())
    args = [
        "uncertainty",
        path,
        "--estimator",
        "B4",
        "--concurrency",
        2,
        "--duration",
        0.05,
        "--seed",
        42,
        "--output",
        tmp_path,
        "--json",
    ]
    assert "budget" in invoke(*args, "--inner-repetitions", 10, code=2)

    def execute(seed):
        out = subprocess.check_output(
            ["agentloadlab", "predict", *map(str, args), "--bootstrap-replicates", "3"],
            env=dict(os.environ, PYTHONHASHSEED=str(seed)),
        )
        return json.loads(out)["entries"][0]["sensitivity"]

    assert execute(1) == execute(2)
    guard = invoke(*args, "--max-events", 1, code=4)
    assert guard["outcome"] == "guard_stop"


def test_distinct_support_minimum():
    x = query(SINGLE, limits=(declared(),))
    strict = x.model_copy(
        update={"criteria": x.criteria.model_copy(update={"min_completed": 5})}
    )
    u = check(strict)
    assert u.abstentions == sum(k < 5 for k in u.distinct_sources) > 0


def test_b3_partial_followup(tmp_path):
    data = query(
        SINGLE,
        SINGLE,
        SINGLE,
        SINGLE,
        case(call("a", 0, None, outcome=None), outcome=None),
    )
    path = tmp_path / "features.json"
    path.write_text(data.features.model_dump_json())
    report = invoke(
        "uncertainty",
        path,
        "--estimator",
        "B3",
        "--concurrency",
        1,
        "--seed",
        42,
        "--duration",
        0.1,
        "--retain-replicates",
        "--output",
        tmp_path,
        "--json",
    )
    u = report["entries"][0]["sensitivity"]
    assert report["outcome"] == "partial"
    assert 0 < u["abstentions"] == sum(4 in row["positions"] for row in u["rows"]) < 20
    assert u["metrics"]["mean_ms"]["mean"] == 10
    assert all(
        row["status"] == "abstained"
        if 4 in row["positions"]
        else row["status"] == "predicted"
        for row in u["rows"]
    )


def test_b2_think_is_not_resampled(tmp_path):
    data = query(SINGLE, limits=(declared(),))
    rows = []
    for i, w in enumerate(data.features.dataset.workflows):
        rows.append(
            w.model_copy(
                update={
                    "agent": 0,
                    "start_ns": i * 20_000_000,
                    "end_ns": (i * 20 + 10) * 1_000_000,
                    "attempts": (call("a", i * 20, i * 20 + 10),),
                }
            )
        )
    ds = data.features.dataset.model_copy(update={"workflows": tuple(rows)})
    path = tmp_path / "features.json"
    path.write_text(data.features.model_copy(update={"dataset": ds}).model_dump_json())
    report = invoke(
        "uncertainty",
        path,
        "--estimator",
        "B2",
        "--concurrency",
        1,
        "--output",
        tmp_path,
        "--json",
    )
    m = report["entries"][0]["sensitivity"]["metrics"]["throughput_per_s"]
    assert m["point"] == m["median"] and m["sd"] == 0


def test_equal_mass_ties():
    x = query(
        case(call("a", 0, 10), call("b", 0, 10)), limits=(declared(), declared("b"))
    )
    assert check(x).candidate_frequencies == {"service.a": 0.5, "service.b": 0.5}


def test_unfinished_analytics():
    x = query(
        SINGLE,
        case(call("a", 0, None, outcome=None), outcome=None),
        limits=(declared(),),
    )
    u = check(x)
    assert u.reasons["incomplete_analytical_trace"] == sum(
        bool(set(r.positions) & {1, 3}) for r in u.rows
    )
