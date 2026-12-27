"""Independent qualification checks over saved and hand-computed evidence."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from test_prediction_cli import invoke
from test_stochastic import request
from test_structural import factor, study
from test_structural import grid as factorial
from test_trace_replay import SINGLE, declared, query

from agentloadlab.evaluation import Load
from agentloadlab.evidence_report import assemble, grid
from agentloadlab.prediction_runs import Entry
from agentloadlab.structural import analyze, envelope, robust
from agentloadlab.uncertainty import summarize


def qualification(tmp_path, x, method, action="run", *opts):
    features = tmp_path / "input.json"
    features.write_text(x.features.model_dump_json())
    out = invoke(
        action,
        features,
        "--estimator",
        method,
        "--concurrency",
        1,
        "--output",
        tmp_path,
        "--json",
        *opts,
    )
    return Path(out["directory"])


def test_abnu(tmp_path):
    x = query(SINGLE, limits=(declared(),))
    report = assemble(study(x, factorial(factor())))
    a = report.assessments[0]
    assert a.prediction.throughput_per_s == 100 and a.prediction.assumptions
    assert a.throughput_kind == "bound"
    hidden = assemble(study(query(SINGLE), factorial(factor())))
    a = hidden.assessments[0]
    assert a.prediction.status == "non_identifiable"
    assert a.prediction.throughput_per_s is None and a.measurements
    assert hidden.original_regime == a.prediction.regime == "black"
    assert {s.regime for s in a.scenarios} == {"gray"}
    assert a.structural.responses["bound_per_s"].scenarios.high == 200


def test_do(tmp_path):
    path = qualification(
        tmp_path,
        query(SINGLE),
        "B1",
        "uncertainty",
        "--method",
        "cluster",
        "--groups",
        group_map(tmp_path),
    )
    row = invoke("report", path, "--json")["assessments"][0]
    boot = row["bootstrap"]
    metric = boot["metrics"]["bound_per_s"]
    assert boot["groups"] == 1 and boot["abstentions"] == 20
    assert metric["valid"] == 0
    assert all(metric[field] is None for field in ("mean", "sd", "lower", "upper"))
    assert "independent_group_support_unestablished" in row["qualifications"]


def group_map(tmp_path):
    from agentloadlab.config import config_hash

    path = tmp_path / "groups.json"
    path.write_text(
        json.dumps(
            {
                "dataset_digest": config_hash(query(SINGLE).features.dataset),
                "labels": ["one"] * 5,
                "partition": "calibration",
            }
        )
    )
    return path


def test_e_fixed_distribution(tmp_path):
    path = qualification(
        tmp_path,
        request(failure=0.4),
        "B4",
        "uncertainty",
        "--duration",
        0.05,
        "--inner-repetitions",
        3,
        "--bootstrap-replicates",
        4,
    )
    row = invoke("report", path, "--json")["assessments"][0]
    boot = row["bootstrap"]
    mc = row["monte_carlo"]["variation"]["throughput_per_s"]
    assert boot["metrics"]["throughput_per_s"]["sd"] == 0
    assert mc["sd"] > 0 and mc["mcse"] > 0


@pytest.mark.parametrize(
    ("values", "interaction", "remaining"),
    [([80, 80, 80, 198.33], 118.33, (118.33, 118.33)), ([10, 20, 50, 60], 0, (10, 40))],
)
def test_fgsx(values, interaction, remaining):
    a = analyze(
        factorial(factor("a"), factor("b")),
        dict(zip("abcd", values, strict=True)),
        None,
    )
    assert a.interaction == pytest.approx(interaction)
    assert [x.worst for x in a.fixing.values()] == pytest.approx(remaining)
    assert a.scenarios.low == min(values) and a.scenarios.high == max(values)
    assert [x.reduction for x in a.fixing.values()] == pytest.approx(
        [max(values) - min(values) - r for r in remaining]
    )
    assert all(s.valid == 2 for f in a.fixing.values() for s in f.residual.values())


def test_hi():
    p = "predicted_pass"
    f = "predicted_failure"
    assert robust([p, f, f, f]).state == "mixed"
    result = robust([p, p, f, "unknown"])
    assert (result.state, result.passes, result.failures, result.unknown) == (
        "incomplete",
        2,
        1,
        1,
    )


@pytest.mark.parametrize(
    ("targets", "states", "expected", "high", "bracket"),
    [
        ([1, 2, 4], "ppp", "right_censored", 4, None),
        ([2, 8, 12], "pff", "bracketed", 2, (2, 8)),
        ([2, 4, 8], "pfp", "non_monotonic", 8, None),
        ([2, 4, 8], "puf", "indeterminate", 2, None),
        ([2, 4, 8], "fff", "left_censored", None, None),
    ],
)
def test_jkl(targets, states, expected, high, bracket):
    status = {"p": "predicted_pass", "f": "predicted_failure", "u": "insufficient"}
    g = grid(
        "B4",
        [
            (Load(concurrency=n), status[s])
            for n, s in zip(targets, states, strict=True)
        ],
    )
    assert g.state == expected
    assert (g.highest_passing.concurrency if g.highest_passing else None) == high
    assert (tuple(t.concurrency for t in g.bracket) if g.bracket else None) == bracket


def test_m_missing_criterion(tmp_path):
    path = qualification(
        tmp_path,
        request(),
        "B4",
        "run",
        "--duration",
        0.1,
        "--repetitions",
        1,
        "--slo",
        "examples/prediction_criteria.json",
    )
    from agentloadlab.evidence_report import missing_slos
    from agentloadlab.prediction_runs import inspect

    report = inspect(path)
    e = report.entries[0]
    mc = e.prediction.monte_carlo
    assert mc and e.verdict(report.request) == "predicted_pass"
    flags = {k: v for k, v in mc.violation_frequency.items() if k != "p95_ms"}
    flags["unrelated"] = 0.0
    p = e.prediction.model_copy(
        update={
            "p95_ms": None,
            "monte_carlo": mc.model_copy(update={"violation_frequency": flags}),
        }
    )
    missing = Entry(prediction=p, throughput_kind="forecast", seconds=0)
    assert missing.verdict(report.request) == "insufficient"
    assert "workflow.latency_ms" in missing_slos(missing, report.request)


def test_pqw(tmp_path):
    x = query(SINGLE, limits=(declared(),))
    baseline = qualification(tmp_path, x, "B1")
    boot = qualification(tmp_path, x, "B1", "uncertainty")
    tool = [
        "agentloadlab",
        "predict",
        "report",
        str(baseline),
        "--with-bootstrap",
        str(boot),
        "--json",
    ]
    original = (baseline / "predictions.json").read_bytes()
    first, second = (
        subprocess.check_output(tool, env=dict(os.environ, PYTHONHASHSEED=str(key)))
        for key in (12, 42)
    )
    assert first == second and original == (baseline / "predictions.json").read_bytes()
    u = json.loads(first)
    assert (
        u["source_workflows"] == 5
        and u["assessments"][0]["bootstrap"]["requested"] == 20
    )
    invoke(
        "report", baseline, "--with-bootstrap", boot, "--with-bootstrap", boot, code=2
    )
    changed = qualification(
        tmp_path, query(SINGLE, limits=(declared(workers=2),)), "B1", "uncertainty"
    )
    assert "features_digest" in invoke(
        "report", baseline, "--with-bootstrap", changed, code=2
    )
    file = tmp_path / "input.json"
    file.write_text(x.features.model_dump_json())
    different = invoke(
        "uncertainty",
        file,
        "--estimator",
        "B1",
        "--concurrency",
        2,
        "--output",
        tmp_path,
        "--json",
    )["directory"]
    assert "operating point" in invoke(
        "report", baseline, "--with-bootstrap", different, code=2
    )
    (baseline / "predictions.json").write_bytes(original + b" ")
    assert "digest" in invoke("report", baseline, code=2)


def test_t_guard(tmp_path):
    path = tmp_path / "input.json"
    path.write_text(request().features.model_dump_json())
    run = invoke(
        "run",
        path,
        "--estimator",
        "B4",
        "--max-events",
        1,
        "--concurrency",
        1,
        "--output",
        tmp_path,
        "--json",
        code=4,
    )
    report = invoke("report", run["directory"], "--json", code=4)
    a = report["assessments"][0]
    assert a["execution"] == "guard_termination"
    assert (
        a["prediction"]["throughput_per_s"] is None and a["monte_carlo"]["failed"] > 0
    )


def test_cr_example():
    output = subprocess.check_output(
        [sys.executable, "examples/evidence_report.py"], text=True
    )
    assert "[30.0, 30.0] | 70% valid | 30% abstained" in output
    assert "empirical coverage unavailable" in output
    assert "right_censored" in output


@given(
    st.lists(st.integers(0, 200), min_size=1, max_size=10),
    st.lists(st.integers(0, 200), max_size=10),
)
@settings(max_examples=25)
def test_v_finite_envelope_and_quantile(a, b):
    def values(items):
        return {str(i): float(v) for i, v in enumerate(items)}

    small = envelope(values(a), 0)
    large = envelope(values(a + b), 0)
    assert small.relative is large.relative is None
    assert (
        large.low <= small.low <= small.high <= large.high
        and large.width >= small.width >= 0
    )
    metric = summarize(None, list(map(float, a)), len(a), 0, 0.9)
    assert metric.valid + metric.unavailable == len(a)
    if metric.lower is not None:
        assert metric.lower <= metric.median <= metric.upper
    json.dumps(large.model_dump(), allow_nan=False)
