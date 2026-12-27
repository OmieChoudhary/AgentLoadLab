"""Planning contracts use configuration and arithmetic only."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from agentloadlab.config import config_hash
from agentloadlab.pilot import (
    Design,
    Freeze,
    Protocol,
    pilot_seed,
    plan,
    require_frozen,
    schedule,
    verify_topologies,
)

SOURCE = Path("research/pilot_protocol.json")


@pytest.fixture
def protocol() -> Protocol:
    return Protocol.model_validate_json(SOURCE.read_bytes())


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("measurement", "duration_s", -1),
        ("measurement", "duration_s", float("nan")),
        ("measurement", "warmup_s", 1),
        ("measurement", "hard_wall_s", 6),
        ("design", "operating_points", [1, 2, 3, 4, 5]),
        ("design", "operating_points", [2, 4, 6, 8, 11]),
        ("design", "operating_points", [2, 4, 4, 8, 10]),
        ("design", "operating_points", list(range(1, 100))),
        ("slo", "percentile", 99),
        ("slo", "workflow_failure", 1.1),
        ("slo", "min_b4_repetitions", 11),
        ("slo", "required_reference_repetitions", 4),
        ("acceptance", "min_reference_points_per_topology", 6),
        ("acceptance", "min_relative_mae_reduction", -0.2),
        ("acceptance", "min_resolved_failures", 12),
        ("budget", "max_predictions", 1000),
        ("budget", "max_total_events", 10_000_000),
        ("budget", "max_compressed_bytes", 100_000_000),
        (None, "seed_root", -1),
        (None, "seed_root", 2**64),
        (None, "primary_metric", "imaginary"),
        (None, "estimators", ["B0", "B1", "B2", "B3", "B9"]),
        (None, "regimes", ["black", "white"]),
        (None, "status", "frozen"),
        (None, "outstanding_approvals", []),
    ],
)
def test_invalid_contract(section, field, value):
    raw = json.loads(SOURCE.read_bytes())
    record = raw[section] if section else raw
    record[field] = value
    with pytest.raises(ValueError):
        Protocol.model_validate_json(json.dumps(raw))


def test_required_fields_and_canonical_identity(protocol):
    raw = json.loads(SOURCE.read_bytes())
    raw.pop("design")
    with pytest.raises(ValueError, match="design"):
        Protocol.model_validate_json(json.dumps(raw))
    reordered = Protocol.model_validate_json(
        json.dumps(json.loads(SOURCE.read_bytes()), sort_keys=True)
    )
    assert protocol == reordered and config_hash(protocol) == config_hash(reordered)
    assert config_hash(protocol) != config_hash(
        protocol.model_copy(update={"seed_root": protocol.seed_root + 1})
    )


@pytest.mark.parametrize(
    ("grid", "reps", "reference", "predictions", "time", "bytes_"),
    [
        ((2, 4, 6, 8, 10), 3, 45, 1125, 413, 747_000_000),
        ((2, 3, 4, 6, 8, 10), 5, 90, 1350, 756, 1_184_000_000),
        (tuple(range(2, 11)), 5, 135, 2025, 1106, 1_719_000_000),
    ],
)
def test_exact_accounting(protocol, grid, reps, reference, predictions, time, bytes_):
    d = Design(operating_points=grid, calibration_batches=3, reference_repetitions=reps)
    p = plan(protocol, d)
    assert p.calibration_groups == 9
    assert p.reference_runs == reference
    assert p.total_fixture_runs == 9 + reference + (reference + 9) // 10
    assert p.predictions == predictions
    assert sum(p.predictions_by_estimator.values()) == predictions
    assert p.stochastic_realizations == p.predictions_by_estimator["B4"] * 10
    assert p.replay_realizations == p.predictions_by_estimator["B3"]
    assert p.estimated_collection_s == time
    assert p.estimated_compressed_bytes == bytes_


def test_independent_deterministic_schedule(protocol):
    rows = schedule(protocol)
    assert schedule(protocol) == rows
    assert (
        len(rows)
        == len({r.seed for r in rows})
        == len({r.identity for r in rows})
        == 59
    )
    assert [r.phase for r in rows] == ["calibration"] * 9 + ["reference"] * 45 + [
        "audit"
    ] * 5
    refs = {r.identity for r in rows if r.phase == "reference"}
    assert {r.audit_of for r in rows if r.phase == "audit"} <= refs
    assert {r.concurrency for r in rows if r.phase == "calibration"} == {1}
    assert {r.concurrency for r in rows if r.phase == "reference"} == {2, 4, 6, 8, 10}
    for block in range(1, 4):
        cells = [
            (r.topology, r.concurrency)
            for r in rows
            if r.phase == "reference" and r.block == block
        ]
        assert len(set(cells)) == 15 and cells != sorted(cells)
    with pytest.raises(ValueError, match="namespace"):
        pilot_seed(protocol, "mistyped")


def test_freeze_and_topology_integrity(protocol, tmp_path):
    configs = Path("configs")
    verify_topologies(protocol, configs)
    with pytest.raises(ValueError, match="freeze receipt"):
        require_frozen(protocol, None, configs)
    receipt = Freeze(
        protocol_digest=config_hash(protocol),
        implementation_revision=protocol.implementation_revision,
        approval_record="test-approval",
        benchmark_manifest_digest="a" * 64,
        analysis_revision="b" * 40,
        approved=protocol.outstanding_approvals,
    )
    require_frozen(protocol, receipt, configs)
    with pytest.raises(ValueError, match="protocol content"):
        require_frozen(protocol.model_copy(update={"seed_root": 9}), receipt, configs)
    for topology in protocol.topologies:
        name = f"invoice-{topology.identity}.json"
        raw = json.loads((configs / name).read_bytes())
        if topology.identity == "shared":
            raw["simulation"]["services"][0]["worker_count"] += 1
        (tmp_path / name).write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="configuration identity changed"):
        require_frozen(protocol, receipt, tmp_path)


def test_example_plans_without_estimators_or_sockets():
    code = """
import runpy
import sys

def forbid(event, args):
    if event.startswith('socket.'):
        raise AssertionError(event)

sys.addaudithook(forbid)
sys.argv = ['examples/pilot_plan.py', '--schedule']
runpy.run_path(sys.argv[0], run_name='__main__')
assert 'agentloadlab.estimators' not in sys.modules
assert 'agentloadlab.fixture' not in sys.modules
"""
    output = subprocess.check_output([sys.executable, "-c", code], text=True)
    report = json.loads(output)
    assert report["status"] == "draft"
    assert len(report["schedule"]) == 59
    blocked = subprocess.run(
        [sys.executable, "examples/pilot_plan.py", "--require-frozen"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert blocked.returncode == 2 and "freeze receipt" in blocked.stderr
