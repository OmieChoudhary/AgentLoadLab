"""Black-box CLI checks and offline prediction store invariants."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_trace_replay import SINGLE, declared, query, white_model

from agentloadlab import prediction_runs
from agentloadlab.cli import main
from agentloadlab.evaluation import Features
from agentloadlab.manifests import RunManifest
from agentloadlab.prediction_cli import _crossings


@pytest.fixture
def data(tmp_path):
    path = tmp_path / "features.json"
    path.write_text(query(SINGLE).features.model_dump_json())
    return path


def invoke(*args, code=0):
    p = subprocess.run(
        ["agentloadlab", "predict", *map(str, args)],
        text=True,
        capture_output=True,
        check=False,
    )
    assert p.returncode == code, p.stderr
    if code == 2:
        assert p.stderr and not p.stdout
        return p.stderr
    if "--json" not in args:
        return p.stdout
    value = json.loads(p.stdout)
    json.dumps(value, allow_nan=False)
    return value


def test_registry_and_real_commands(data, tmp_path):
    registry = invoke("list", "--json")["estimators"]
    assert list(registry) == ["B0", "B1", "B2", "B3", "B4"]
    for method in registry:
        item = invoke(
            "run",
            data,
            "--estimator",
            method,
            "--concurrency",
            2,
            "--output",
            tmp_path,
            "--json",
        )
        assert item["summary"][0]["estimator"] == method
        assert item["summary"][0]["slo"] == "no_slo"
    assert "worker counts" in invoke(
        "run", data, "--estimator", "B1", "--concurrency", 2, "--output", tmp_path
    )


def test_compare_and_readback(data, tmp_path, monkeypatch):
    report = invoke(
        "compare",
        data,
        "--concurrency",
        2,
        "--duration",
        0.1,
        "--seed",
        7,
        "--output",
        tmp_path,
        "--json",
    )
    assert report["outcome"] == "partial"
    assert report["summary"][1]["bound_per_s"] is None
    assert report["summary"][3]["forecast_per_s"] == 200
    assert (
        report["warnings"]
        and not report["entries"][3]["prediction"]["replay"]["comparisons"]
    )
    data.unlink()
    path = Path(report["directory"])
    monkeypatch.setattr(
        prediction_runs, "_estimate", lambda *_: pytest.fail("reran estimator")
    )
    assert prediction_runs.inspect(path).request.sources == 5
    assert invoke("inspect", path, "--json") == report
    assert "Artifacts" in invoke("inspect", path)
    file = path / "predictions.json"
    assert "offered_ns" not in file.read_text()
    file.write_text(file.read_text() + " ")
    assert "digest" in invoke("inspect", path, code=2)


def test_gray_and_white(data, tmp_path):
    metadata = tmp_path / "gray.json"
    metadata.write_text("[" + declared().model_dump_json() + "]")
    args = (
        "compare",
        data,
        "--concurrency",
        2,
        "--metadata",
        metadata,
        "--output",
        tmp_path,
        "--json",
    )
    invoke(*args, code=2)
    invoke(*args, "--regime", "black", code=2)
    gray = invoke(
        *args,
        "--regime",
        "gray",
        "--estimators",
        "B1,B3,B4",
        "--replay-timing",
        "declared",
        "--duration",
        0.1,
    )
    bound, replay, mc = gray["summary"]
    assert bound["bound_per_s"] == 100 and bound["forecast_per_s"] is None
    assert replay["forecast_per_s"] == mc["forecast_per_s"] == 100
    assert "declared" in replay["basis"]
    metadata.write_text(white_model().model_dump_json())
    invoke(*args, "--regime", "gray", code=2)
    white = invoke(*args, "--regime", "white", "--estimators", "B4", "--duration", 0.1)
    assert white["request"]["regime"] == "white"
    data.write_text(
        Features(
            regime="white", dataset=query(SINGLE).features.dataset, model=white_model()
        ).model_dump_json()
    )
    invoke("compare", data, "--concurrency", 1, code=2)


@pytest.mark.parametrize(
    "args",
    [
        ["--concurrency", "0"],
        ["--concurrency", "-1"],
        ["--arrival-rate", "inf"],
        ["--concurrency", "1", "--arrival-rate", "10"],
        ["--concurrency", "1", "--arrival-mode", "fixed"],
        ["--arrival-rate", "2", "--think-time", "1"],
        ["--concurrency", "2", "--repetitions", "101"],
        ["--concurrency", "1", "--estimators", "B0", "--duration", "1"],
        ["--concurrency", "2", "--estimators", "B3", "--repetitions", "1"],
        ["--concurrency", "2", "--estimators", "B1,B1"],
        ["--concurrency", "1", "--estimators", "B5"],
        ["--concurrency", "2", "--drain", "-1"],
        ["--concurrency", "1", "--slo", "missing.json"],
    ],
)
def test_invalid_args(data, args, monkeypatch, capsys):
    monkeypatch.setattr(
        sys, "argv", ["agentloadlab", "predict", "compare", str(data), "--json", *args]
    )
    try:
        code = main()
    except SystemExit as exc:
        code = exc.code
    assert code == 2 and not capsys.readouterr().out


def test_invalid_files(data, tmp_path):
    data.write_text('{"schema_version":"9.0"}')
    invoke("run", data, "--concurrency", 1, "--estimator", "B0", code=2)
    data.write_text(query(SINGLE).features.model_dump_json())
    criteria = tmp_path / "criteria.json"
    criteria.write_text('{"violation_probability":5}')
    invoke("compare", data, "--concurrency", 2, "--slo", criteria, code=2)


def test_sweep_determinism_and_limits(data, tmp_path):
    args = ("sweep", data, "--estimators", "B4,B3", "--output", tmp_path, "--json")
    for grid in ("1,1", "", "nan", "3,1", "0,1", ",".join(map(str, range(1, 22)))):
        invoke(*args, "--arrival-rate-grid", grid, code=2)
    invoke(*args, "--concurrency-grid", "1,2,3", "--repetitions", 100, code=2)
    opts = ("--arrival-rate-grid", "1.5,10", "--seed", 11, "--arrival-mode", "poisson")
    a, b = [invoke(*args, *opts) for _ in range(2)]
    assert a["directory"] != b["directory"]
    assert [e["prediction"] for e in a["entries"]] == [
        e["prediction"] for e in b["entries"]
    ]
    assert all(v["state"] == "indeterminate" for v in a["crossings"].values())


def test_slo_and_censoring(data, tmp_path):
    criteria = tmp_path / "slo.json"
    example = json.loads(Path("examples/prediction_criteria.json").read_text())
    args = (
        "sweep",
        data,
        "--concurrency-grid",
        "1,50",
        "--estimators",
        "B3",
        "--slo",
        criteria,
        "--duration",
        0.1,
        "--output",
        tmp_path,
        "--json",
    )
    criteria.write_text(json.dumps(example))
    clipped = invoke(*args, "--max-workflows", 1)
    assert clipped["crossings"]["B3"]["state"] == "indeterminate"
    report = invoke(*args)
    assert report["crossings"]["B3"] == {
        "state": "right_censored",
        "highest_passing": 50,
        "first_failure": None,
    }
    assert all(e["prediction"]["capacity"] is None for e in report["entries"])
    example["slo"]["quality_floor"] = 0.95
    criteria.write_text(json.dumps(example))
    assert invoke(*args)["summary"][0]["slo"] == "unsupported"
    example["slo"]["latency_limit_ms"] = 1
    criteria.write_text(json.dumps(example))
    assert invoke(*args)["crossings"]["B3"]["state"] == "left_censored"
    report["summary"][0]["slo"] = "predicted_failure"
    assert _crossings(report["summary"], "B3")["state"] == "non_monotone"


def test_guard_and_manifest_identity(data, tmp_path):
    item = invoke(
        "compare",
        data,
        "--estimators",
        "B3,B4",
        "--max-events",
        1,
        "--concurrency",
        1,
        "--json",
        "--output",
        tmp_path,
        code=4,
    )
    assert item["outcome"] == "guard_stop"
    path = Path(item["directory"])
    assert invoke("inspect", path, "--json", code=4) == item
    other = path.with_name("renamed")
    path.rename(other)
    assert "identity" in invoke("inspect", other, code=2)


@pytest.mark.parametrize("exc", [KeyboardInterrupt(), RuntimeError("estimator defect")])
def test_interrupt_or_unexpected_error(data, tmp_path, monkeypatch, exc):
    def abort(*_):
        raise exc

    monkeypatch.setattr(prediction_runs, "_estimate", abort)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "agentloadlab",
            "predict",
            "run",
            str(data),
            "--estimator",
            "B0",
            "--concurrency",
            "2",
            "--output",
            str(tmp_path),
        ],
    )
    if isinstance(exc, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            main()
    else:
        assert main() == 3
    manifest = next(tmp_path.rglob("manifest.json"))
    m = RunManifest.model_validate_json(manifest.read_text())
    if isinstance(exc, KeyboardInterrupt):
        assert (
            m.status == "interrupted"
            and not (manifest.parent / "predictions.json").exists()
        )
        with pytest.raises(ValueError, match="unfinalized"):
            prediction_runs.inspect(manifest.parent)
    else:
        assert m.status == "failed" and m.failure_code == "execution_error"


def test_quick_start():
    p = subprocess.run(
        ["bash", "examples/prediction_quickstart.sh"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "Verified" in p.stdout and "non_identifiable" in p.stdout


def test_isolated_inputs_and_corrupt_status(data, tmp_path, monkeypatch):
    saved = prediction_runs._estimate
    seen = []

    def observe(req, method, inp):
        seen.append(inp.features)
        return saved(req, method, inp)

    monkeypatch.setattr(prediction_runs, "_estimate", observe)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "agentloadlab",
            "predict",
            "compare",
            str(data),
            "--estimators",
            "B0,B1",
            "--concurrency",
            "1",
            "--output",
            str(tmp_path),
        ],
    )
    assert main() == 0 and seen[0] == seen[1] and seen[0].dataset is not seen[1].dataset
    assert seen[0].declared == () and seen[1].model is None
    record = next(tmp_path.rglob("predictions.json"))
    payload = json.loads(record.read_bytes())
    payload["entries"][1]["throughput_kind"] = "forecast"
    with pytest.raises(ValueError, match="identity"):
        prediction_runs.Report.model_validate_json(json.dumps(payload))


def test_worker_budget_and_invalid_version(data, tmp_path):
    big = Features(
        regime="gray",
        dataset=query(SINGLE).features.dataset,
        declared=(declared(workers=100001),),
    )
    data.write_text(big.model_dump_json())
    assert "worker-grid" in invoke("compare", data, "--concurrency", 1, code=2)
    data.write_text(
        big.model_dump_json().replace(
            '"schema_version":"1.0"', '"schema_version":"2.0"', 1
        )
    )
    invoke("compare", data, "--concurrency", 1, code=2)
