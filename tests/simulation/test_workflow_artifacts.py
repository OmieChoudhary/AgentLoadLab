"""Artifact boundaries, independent replay and offline CLI integration."""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from agentloadlab.config import load_config
from agentloadlab.simulation.workload import Workload
from agentloadlab.simulation_artifacts import STREAMS, execute, inspect

ERP = Path("configs/invoice-erp.json")


def cli(*args, seed="5", check=True):
    return subprocess.run(
        ["agentloadlab", "simulate", *map(str, args)],
        check=check,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONHASHSEED": seed},
    )


@pytest.mark.parametrize(
    "cfg", sorted(Path("configs").glob("invoice-*.json")), ids=lambda p: p.stem
)
def test_pilot_offline(cfg, tmp_path):
    # Audit hook catches socket construction, including DNS and loopback use.
    code = """import sys
from pathlib import Path
from agentloadlab.config import load_config
from agentloadlab.simulation_artifacts import execute
from agentloadlab.simulation.workload import Workload
def audit(event,args):
    if event.startswith('socket.'):
        raise AssertionError(event)
sys.addaudithook(audit)
directory=execute(load_config(Path(sys.argv[1])),Workload(concurrency=10,duration_ns=100000000),Path(sys.argv[2]),True)
assert not {'agentloadlab.fixture','agentloadlab.local_backend'}.intersection(sys.modules)
print(directory)
"""
    directory = Path(
        subprocess.check_output(
            [sys.executable, "-c", code, str(cfg), str(tmp_path)], text=True
        ).strip()
    )
    settings, summary = inspect(directory)
    assert summary.measurements.counts["successful"] > 0
    assert settings.config.simulation.backend_id == cfg.stem.split("-")[1]
    assert (
        json.loads((directory / "manifest.json").read_text())["status"] == "completed"
    )
    assert cli("inspect", directory, "--json").returncode == 0
    forbidden = {
        "backend_failed",
        "started_ns",
        "capacity",
        "service_time_ms",
        "queue_wait_ns",
        "seed",
        "failure_probability",
    }
    for key in ("workflows", "requests"):
        for row in (directory / STREAMS[key]).read_text().splitlines():
            assert forbidden.isdisjoint(json.loads(row))
    with (directory / STREAMS["requests"]).open("ab") as handle:
        handle.write(b"{}\n")
    with pytest.raises(ValueError, match="damaged trace"):
        inspect(directory)


def test_cross_process_replay(tmp_path):
    fixture = json.loads(ERP.read_bytes())
    for spec in fixture["simulation"]["services"]:
        spec["latency_distribution"] = "exponential"
        if spec["service_id"] == "erp":
            spec["failure_probability"] = 0.65
    path = tmp_path / "synthetic.json"
    path.write_text(json.dumps(fixture))

    def sample(hash_seed, detail):
        data = json.loads(
            cli(
                "run",
                path,
                "--arrival-mode",
                "poisson",
                "--arrival-rate",
                "50",
                "--duration",
                "1",
                "--seed",
                "33",
                "--output",
                tmp_path,
                "--json",
                detail,
                seed=hash_seed,
            ).stdout
        )
        directory = Path(data["directory"])
        canonical = []
        if detail == "--detailed":
            for name in STREAMS.values():
                series = []
                for line in (directory / name).read_text().splitlines():
                    row = json.loads(line)
                    row.pop("run_id")
                    series.append(row)
                canonical.append(series)
        else:
            assert not (directory / "observable").exists()
        return data["measurements"], canonical

    first = sample("73", "--detailed")
    assert first[0]["counts"]["retry_attempts"] > 0
    assert first == sample("121", "--detailed")
    assert first[0] == sample("23", "--summary-only")[0]


@pytest.mark.parametrize(
    "args",
    [
        ["--duration", "0"],
        ["--arrival-rate", "10", "--concurrency", "1"],
        ["--arrival-mode", "fixed"],
        ["--seed", "-1"],
        ["--concurrency", "50"],
    ],
)
def test_cli_invalid(tmp_path, args):
    result = cli("run", ERP, "--output", tmp_path, *args, check=False)
    assert result.returncode and result.stderr


def test_help_invalid_config_smoke(tmp_path):
    assert "inspect" in cli("--help").stdout
    assert cli("run", tmp_path / "absent", check=False).returncode
    assert "Simulated closed" in cli("smoke", ERP, "--output", tmp_path).stdout


def test_guard_retains_censoring(tmp_path):
    proc = cli(
        "run", ERP, "--max-events", "1", "--output", tmp_path, "--json", check=False
    )
    assert proc.returncode == 2
    data = json.loads(proc.stdout)
    directory = Path(data["directory"])
    assert json.loads((directory / "manifest.json").read_text())["status"] == "failed"
    _, summary = inspect(directory)
    assert (
        summary.measurements.counts["incomplete"] == 1
        and summary.measurements.throughput_per_s is None
    )


@pytest.mark.parametrize(
    "exc,status", [(KeyboardInterrupt, "interrupted"), (ValueError, "failed")]
)
def test_partial_runs(tmp_path, exc, status):
    with (
        patch(
            "agentloadlab.simulation_artifacts.WorkflowSimulation.run", side_effect=exc
        ),
        pytest.raises(exc),
    ):
        execute(
            load_config(ERP), Workload(concurrency=1, duration_ns=100), tmp_path, True
        )
    (path,) = tmp_path.rglob("manifest.json")
    assert json.loads(path.read_text())["status"] == status
    with pytest.raises(ValueError, match=status):
        inspect(path.parent)
