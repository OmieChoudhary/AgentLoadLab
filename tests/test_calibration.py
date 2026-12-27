"""Whole-run adapters, information boundaries, cutoff and sampling invariants."""

import json
import subprocess
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from agentloadlab.calibration import InsufficientData, measured, sample, simulated
from agentloadlab.config import load_config
from agentloadlab.evaluation import DeclaredLimit, Features, WhiteModel
from agentloadlab.simulation.workload import Workload
from agentloadlab.simulation_artifacts import execute


def public(n):
    """One observed 10 ms operation per workflow, no overlaps."""
    flows = []
    calls = []
    for i in range(n):
        t = i * 20_000_000
        wid = f"invoice{i}"
        flows.append(
            {
                "workflow_id": wid,
                "agent_id": 0,
                "start_ns": t,
                "end_ns": t + 10_000_000,
                "outcome": "ok",
            }
        )
        calls.append(
            {
                "workflow_id": wid,
                "agent_id": 0,
                "request_id": f"w{i}n0a1",
                "parent_request_id": None,
                "service_id": "store",
                "attempt": 1,
                "offered_ns": t,
                "sent_ns": t,
                "terminal_ns": t + 10_000_000,
                "outcome": "ok",
            }
        )
    return {
        "run_id": "private-run",
        "provenance": "measured_local",
        "requests": calls,
        "workflows": flows,
    }


def build(tmp, trace, n=5, cut=999_999_999):
    path = tmp / "observations.json"
    path.write_text(json.dumps(trace))
    data, sel = sample(measured(path), n, 11, 0, 1_000_000_000, cut)
    return Features(regime="black", dataset=data), sel


def test_nested_and_units(tmp_path):
    tr = public(30)
    sizes = [build(tmp_path, tr, n) for n in (5, 10, 25)]
    assert all(
        len(x.dataset.workflows) == n
        for n, (x, _) in zip((5, 10, 25), sizes, strict=True)
    )
    assert sizes[0][1].selected == sizes[2][1].selected[:5]
    assert sizes[1][1].selected == sizes[2][1].selected[:10]
    with pytest.raises(InsufficientData, match="only 4"):
        build(tmp_path, public(4))


def test_retry_parent_and_partial_cutoff(tmp_path):
    tr = public(5)
    first = tr["requests"][-1]
    first.update(outcome="timeout", terminal_ns=82_000_000)
    retry = dict(
        first,
        request_id="w4n0a2",
        attempt=2,
        offered_ns=83_000_000,
        sent_ns=84_000_000,
        terminal_ns=85_000_000,
        outcome="ok",
    )
    child = dict(
        retry,
        request_id="w4n1a1",
        attempt=1,
        parent_request_id="w4n0a2",
        service_id="lookup",
        offered_ns=86_000_000,
        sent_ns=86_000_000,
        terminal_ns=87_000_000,
    )
    tr["requests"].extend((retry, child))
    tr["workflows"][-2]["outcome"] = "failed"
    tr["workflows"][-1]["outcome"] = "incomplete"
    full, _ = build(tmp_path, tr)
    w = full.dataset.workflows[-1]
    assert w.outcome == "incomplete" and w.attempts[-1].parents == ("n0",)
    assert full.dataset.workflows[-2].outcome == "failed"
    early, _ = build(tmp_path, tr, cut=83_000_000)
    w = early.dataset.workflows[-1]
    assert w.outcome is w.end_ns is None and len(w.attempts) == 2
    assert (
        w.attempts[0].outcome == "timed_out"
        and w.attempts[1].sent_ns is w.attempts[1].outcome is None
    )
    tr["workflows"][-1]["outcome"] = "ok"
    child["outcome"] = "failure"
    assert build(tmp_path, tr, cut=83_000_000)[0] == early


@pytest.mark.parametrize(
    "field",
    ["configuration_hash", "seed", "workers", "reference_capacity", "run_directory"],
)
def test_input_fields_closed(tmp_path, field):
    features, _ = build(tmp_path, public(5))
    for obj in (
        features,
        features.dataset,
        features.dataset.workflows[0],
        features.dataset.workflows[0].attempts[0],
    ):
        with pytest.raises(ValidationError, match="Extra inputs"):
            type(obj).model_validate({**obj.model_dump(), field: 1})


@pytest.mark.parametrize(
    "private_a,private_b",
    [
        ({"workers": 1}, {"workers": 10}),
        ({"queue_ms": 2, "execution_ms": 8}, {"queue_ms": 0, "execution_ms": 10}),
        ({"rare_branch_probability": 0.001}, {"rare_branch_probability": 0.2}),
        ({"shared_pool": None}, {"shared_pool": "hidden"}),
        ({"p99_ms": 10}, {"p99_ms": 200}),
    ],
)
def test_hidden_worlds(tmp_path, private_a, private_b):
    inputs = []
    for i, metadata in enumerate((private_a, private_b)):
        directory = tmp_path / f"hidden-{i}"
        directory.mkdir()
        (directory / "diagnostics.json").write_text(json.dumps(metadata))
        tr = public(5)
        tr["run_id"] = f"secret-{i}"
        x, _ = build(directory, tr)
        inputs.append(x.model_dump_json())
    assert inputs[0] == inputs[1] and "secret" not in inputs[0]
    tr["requests"][0]["terminal_ns"] -= 1
    assert build(directory, tr)[0].model_dump_json() != inputs[0]


def test_gray_white_contracts(tmp_path):
    black, _ = build(tmp_path, public(5))
    limit = DeclaredLimit(service="store", workers=1, source="operator_declaration")
    with pytest.raises(ValidationError):
        Features(regime="black", dataset=black.dataset, declared=(limit,))
    assert Features(
        regime="gray", dataset=black.dataset, declared=(limit,)
    ).declared == (limit,)
    cfg = load_config(Path("configs/invoice-erp.json"))
    model = WhiteModel(
        source="declared_simulation_model",
        workflow=cfg.workflow,
        services=cfg.simulation.services,
        limits=cfg.simulation.limits,
        workload=Workload(concurrency=1, duration_ns=10),
    )
    for regime in ("gray", "white"):
        with pytest.raises(ValidationError):
            Features(regime=regime, dataset=black.dataset, model=model)
    assert (
        Features(
            regime="white",
            dataset=black.dataset.model_copy(update={"origin": "simulated"}),
            model=model,
        ).model
        == model
    )


@pytest.mark.parametrize(
    "defect",
    [
        "duplicate",
        "orphan",
        "clock",
        "foreign_field",
        "duplicate_workflow",
        "bad_agent",
    ],
)
def test_corrupt_fixture(tmp_path, defect):
    tr = public(5)
    if defect == "duplicate":
        tr["requests"].append(tr["requests"][0])
    elif defect == "duplicate_workflow":
        tr["workflows"].append(tr["workflows"][0])
    elif defect == "orphan":
        tr["requests"][0]["parent_request_id"] = "missing"
    elif defect == "clock":
        tr["requests"][0]["sent_ns"] = 200_000_000
    elif defect == "bad_agent":
        tr["requests"][0]["agent_id"] = 2
    else:
        tr["requests"][0]["worker_count"] = 1
    with pytest.raises(ValueError):
        build(tmp_path, tr)


def cli(*args, check=True):
    return subprocess.run(
        ["agentloadlab", "calibrate", *map(str, args)],
        capture_output=True,
        text=True,
        check=check,
    )


def test_cli_real_simulation(tmp_path):
    cfg = load_config(Path("configs/invoice-erp.json"))
    directory = execute(
        cfg, Workload(concurrency=1, duration_ns=1_500_000_000), tmp_path, True
    )
    observable = directory / "observable"
    args = (
        "build",
        observable / "workflows.jsonl",
        "--requests",
        observable / "requests.jsonl",
        "--origin",
        "simulated",
        "--size",
        "25",
        "--sampling-seed",
        "7",
        "--start-ns",
        "0",
        "--end-ns",
        "1500000000",
        "--cutoff-ns",
        "1500000000",
        "--json",
    )
    outputs = []
    for i in range(2):
        out = tmp_path / f"set{i}"
        assert json.loads(cli(*args, "--output", out).stdout)["status"] == "built"
        data = (out / "features.json").read_bytes()
        outputs.append(data)
        x = Features.model_validate_json(data)
        assert x.dataset.origin == "simulated" and any(
            w.nodes for w in x.dataset.workflows
        )
        assert cli("inspect", out / "features.json", "--json").returncode == 0
        assert cli("validate", out / "features.json").returncode == 0
    assert outputs[0] == outputs[1]
    req = observable / "requests.jsonl"
    lines = req.read_text().splitlines()
    r = json.loads(lines[0])
    r["configuration_hash"] = "secret"
    req.write_text("\n".join([json.dumps(r), *lines[1:]]))
    with pytest.raises(ValueError):
        simulated(observable / "workflows.jsonl", req)


@settings(max_examples=20, deadline=None)
@given(st.integers(0, 10000), st.integers(5, 35))
def test_sampling_without_replacement(seed, n):
    from agentloadlab.calibration import Observations, RawCase

    obs = Observations(
        "simulated", "private", {str(i): RawCase(str(i), i) for i in range(n)}
    )
    x, s = sample(obs, 5, seed, 0, 40, 40)
    assert len(set(s.selected)) == 5 and all(w.outcome is None for w in x.workflows)
    assert sample(obs, 5, seed, 0, 40, 40) == (x, s)
