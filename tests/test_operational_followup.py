"""Registered invariants for the higher-concurrency operational follow-up."""

import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest

from agentloadlab.config import config_hash, load_config
from agentloadlab.fixture import measure
from agentloadlab.pilot import Protocol, plan, schedule
from agentloadlab.pilot_run import SlotTiming, build, verify_receipt
from agentloadlab.pilot_scoring import compare_crossings


def protocol(name: str) -> Protocol:
    return Protocol.model_validate_json(Path(f"research/{name}.json").read_bytes())


def test_independent_approved_inventory():
    original = protocol("pilot_protocol")
    followup = protocol("operational_followup")
    assert config_hash(original) == (
        "6ef65fa3832d3ddc147b78cb1f05ffb9df79f90001b708588ebc4ab6f2055fe3"
    )
    assert original.topologies == followup.topologies
    assert original.acceptance == followup.acceptance
    assert original.measurement == followup.measurement
    assert original.slo == followup.slo
    assert {s.seed for s in schedule(original)}.isdisjoint(
        {s.seed for s in schedule(followup)}
    )
    allocation = plan(followup)
    assert (
        allocation.reference_runs,
        allocation.calibration_groups,
        allocation.audit_runs,
    ) == (72, 9, 8)
    assert allocation.predictions_by_estimator == {"B0": 72, "B3": 72, "B4": 72}
    formal = build(followup, Path("configs"), "formal")
    dev = build(followup, Path("configs"), "development")
    assert len(formal.queries) == allocation.predictions == 216
    assert max(s.concurrency for s in formal.slots) == 32
    assert {s.seed for s in formal.slots}.isdisjoint({s.seed for s in dev.slots})
    assert all(
        q.size == 25 and q.regime == "gray" or q.method == "B0" and q.size is None
        for q in formal.queries
    )
    with pytest.raises(ValueError, match="freeze"):
        verify_receipt(followup, formal, None, Path("configs"))


def test_higher_cap_requires_opt_in_and_closed_loop(tmp_path):
    cfg = load_config(Path("configs/invoice-shared.json"))
    with pytest.raises(ValueError, match="1–10"):
        asyncio.run(measure(cfg, tmp_path, 5, 32))
    with pytest.raises(ValueError, match="1–32"):
        asyncio.run(measure(cfg, tmp_path, 5, 33, extended_closed_loop=True))
    with pytest.raises(ValueError, match="closed-loop"):
        asyncio.run(measure(cfg, tmp_path, 5, 32, 4, extended_closed_loop=True))
    with patch(
        "agentloadlab.fixture.LocalBackend", side_effect=RuntimeError("backend reached")
    ) as backend:
        with pytest.raises(RuntimeError, match="backend reached"):
            asyncio.run(measure(cfg, tmp_path, 5, 32, extended_closed_loop=True))
        assert backend.call_args.args[-1] == cfg.simulation.limits.max_requests


@pytest.mark.parametrize(
    ("utc", "mono", "ok"),
    [
        (5_000_000_000, 5_000_000_000, True),
        (5_110_000_000, 5_000_000_000, False),
        (900_000_000_000, 5_000_000_000, False),
        (12_001_000_000, 12_001_000_000, False),
        (-1, 5_000_000_000, False),
    ],
)
def test_clock_guard(utc, mono, ok):
    timing = SlotTiming(
        utc_start_ns=10**18,
        utc_end_ns=10**18 + utc,
        monotonic_start_ns=10**9,
        monotonic_end_ns=10**9 + mono,
    )
    assert timing.valid(12) is ok


def test_compares_first_failure_without_inventing_crossings():
    ref = {2: "pass", 4: "pass", 8: "fail", 12: "fail"}
    assert compare_crossings(ref, ref)["first_failure_comparison"] == "match"
    pred = {**ref, 8: "pass"}
    assert compare_crossings(pred, ref)["first_failure_comparison"] == "different"
    assert (
        compare_crossings({**ref, 8: "unknown"}, ref)["first_failure_comparison"]
        == "unresolved"
    )
    assert (
        compare_crossings({**ref, 12: "pass"}, ref)["first_failure_comparison"]
        == "unresolved"
    )
