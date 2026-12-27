import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from agentloadlab.config import ConfigurationError, config_hash, load_config
from agentloadlab.manifests import ManifestError, RunManifest, create_run, transition
from agentloadlab.randomness import derive_seed, random_stream
from agentloadlab.schemas import ExecutionTrace, ExperimentConfig, ServiceSpec

SAMPLE = Path("configs/invoice-inference.json")


@pytest.mark.parametrize("path", sorted(SAMPLE.parent.glob("*.json")))
def test_config(path):
    cfg = load_config(path)
    full = ExperimentConfig.model_validate_json(cfg.model_dump_json())
    assert full == cfg
    assert config_hash(full) == config_hash(cfg)
    data = json.loads(path.read_text())
    assert config_hash(
        ExperimentConfig.model_validate_json(json.dumps(data, sort_keys=True))
    ) == config_hash(cfg)
    data["seed"] += 1
    assert config_hash(
        ExperimentConfig.model_validate_json(json.dumps(data))
    ) != config_hash(cfg)


@pytest.mark.parametrize(
    "keys,value",
    [
        (["schema_version"], "2"),
        (["seed"], True),
        (["workflow", "nodes", 0, "node_id"], "db"),
        (["workflow", "nodes", 0, "depends_on"], ["verify"]),
        (["workflow", "nodes", 1, "depends_on"], ["absent"]),
        (["workflow", "nodes", 0, "retry"], {"max_retries": -1}),
        (["simulation", "services", 0, "service_time_ms"], -1),
        (["simulation", "services", 0, "worker_count"], 0),
        (["simulation", "services", 0, "failure_probability"], 1.2),
        (["simulation", "limits", "min_agents"], 33),
        (["slo", "latency_limit_ms"], float("inf")),
        (["slo", "qualty_floor"], 1),
    ],
)
def test_invalid(tmp_path, keys, value):
    data = json.loads(SAMPLE.read_text())
    obj = data
    for key in keys[:-1]:
        obj = obj[key]
    obj[keys[-1]] = value
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ConfigurationError):
        load_config(path)


@given(st.integers(1, 100), st.floats(min_value=0, max_value=1))
def test_service_roundtrip(workers, p):
    service = ServiceSpec(
        service_id="erp",
        service_time_ms=10,
        worker_count=workers,
        failure_probability=p,
    )
    assert ServiceSpec.model_validate_json(service.model_dump_json()) == service


@given(st.integers(0, 2**64), st.text())
def test_streams(seed, identity):
    one = random_stream(seed, "retry", identity)
    expected = random_stream(seed, "latency", identity)
    actual = random_stream(seed, "latency", identity)
    for _ in range(3):
        one.random()
        assert actual.random() == expected.random()
    assert derive_seed(seed, "retry", identity) != derive_seed(
        seed, "latency", identity
    )


def test_cross_process():
    cmd = "from agentloadlab.randomness import derive_seed; print(derive_seed(3,'service','erp'))"
    assert int(subprocess.check_output([sys.executable, "-c", cmd])) == derive_seed(
        3, "service", "erp"
    )


@pytest.mark.parametrize("final", ["completed", "failed", "interrupted"])
def test_manifest(tmp_path, final):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    cfg = load_config(SAMPLE)
    first = create_run(tmp_path, cfg, tmp_path)
    second = create_run(tmp_path, cfg, tmp_path)
    assert first.git_commit is None and first.git_dirty is False
    assert first.experiment_id == second.experiment_id and first.run_id != second.run_id
    directory = tmp_path / first.experiment_id / str(first.run_id)
    path = directory / "manifest.json"
    with (
        patch("agentloadlab.manifests.os.replace", side_effect=OSError),
        pytest.raises(OSError),
    ):
        transition(directory, "running")
    assert RunManifest.model_validate_json(path.read_bytes()) == first
    transition(directory, "running")
    end = transition(
        directory, final, failure_code="timeout" if final == "failed" else None
    )
    assert end.completed_at and end.started_at
    assert RunManifest.model_validate_json(path.read_bytes()) == end
    with pytest.raises(ManifestError):
        transition(directory, "running")


@pytest.mark.parametrize(
    "changes",
    [
        {"event_id": "a"},
        {"timestamp_ns": 0},
        {"timestamp_ns": -1},
        {"workflow_id": "other"},
        {"parent_event_id": "unknown"},
    ],
)
def test_trace(changes):
    event = {
        "run_id": "r",
        "workflow_id": "w",
        "event_id": "a",
        "logical_agent_id": "agent",
        "task_id": "task",
        "timestamp_ns": 1,
        "event_type": "task_ready",
        "provenance": "simulated",
        "status": "ok",
    }
    second = dict(event, event_id="b", parent_event_id="a")
    trace = {"run_id": "r", "workflow_id": "w", "events": [event, second]}
    assert len(ExecutionTrace.model_validate_json(json.dumps(trace)).events) == 2
    second.update(changes)
    with pytest.raises(ValidationError):
        ExecutionTrace.model_validate_json(json.dumps(trace))


@pytest.mark.parametrize(
    "args",
    [["--help"], ["--version"], ["validate", str(SAMPLE)], ["inspect", str(SAMPLE)]],
)
def test_cli(args):
    subprocess.run(["agentloadlab", *args], capture_output=True, check=True)
