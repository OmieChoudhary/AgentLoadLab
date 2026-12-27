"""Holdout and evaluation contracts have no dependency on future estimators."""

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from agentloadlab.evaluation import (
    Bounds,
    Criteria,
    EmpiricalReference,
    Features,
    Load,
    Prediction,
    ReferenceLabel,
    ReferencePoint,
    Resource,
)
from agentloadlab.schemas import SLODefinition
from agentloadlab.splits import Assignment, Group, SplitManifest, partition


def group(i):
    return Group(
        run=f"r{i}",
        scenario=f"c{i}",
        seed_family=f"s{i}",
        infrastructure=f"i{i}",
        batch=f"batch{i}",
        branch_family=f"branch{i}",
        role="low_load",
        origin="simulated",
    )


@given(st.integers(0, 10000))
def test_grouped_split(seed):
    base = [group(i) for i in range(10)]
    base[1] = base[1].model_copy(update={"scenario": base[0].scenario})
    base[2] = base[2].model_copy(update={"branch_family": base[1].branch_family})
    result = partition(base, seed)
    assert result == partition(reversed(base), seed)
    assert result == SplitManifest.model_validate_json(result.model_dump_json())
    assert len({a.partition for a in result.assignments}) == 4
    assert len({a.partition for a in result.assignments[:3]}) == 1


@pytest.mark.parametrize(
    "key",
    ["scenario", "infrastructure", "seed_family", "batch", "branch_family", "run"],
)
def test_prohibited_overlap(key):
    a = group(1)
    b = group(2).model_copy(update={key: getattr(a, key)})
    with pytest.raises(ValidationError):
        SplitManifest(
            seed=1,
            assignments=(
                Assignment(group=a, partition="development"),
                Assignment(group=b, partition="heldout"),
            ),
        )


def test_reference_support_separation():
    a = group(1)
    b = group(2).model_copy(
        update={"scenario": a.scenario, "role": "reference", "origin": "measured_local"}
    )
    m = partition([a, b], 3)
    assert m.assignments[0].partition == m.assignments[1].partition
    with pytest.raises(ValueError, match="low-load"):
        m.support(b.run, b.origin, "calibration")
    with pytest.raises(ValidationError, match="independent seeds"):
        partition([a, b.model_copy(update={"seed_family": a.seed_family})], 3)


def common():
    return {
        "estimator": "example",
        "version": "v1",
        "regime": "black",
        "target": Load(concurrency=10),
        "assumptions": (),
        "validity_limits": (),
    }


def test_abstention_no_fake_zero():
    p = Prediction(**common(), status="non_identifiable", reasons=("hidden_workers",))
    assert p.capacity is p.nominal_coverage is p.capacity_interval is None
    with pytest.raises(ValidationError):
        Prediction(**common(), status="abstained", capacity=0, reasons=("unknown",))
    with pytest.raises(ValidationError):
        Prediction(**common(), status="predicted")
    with pytest.raises(ValidationError):
        Prediction(**common(), status="predicted", failure_rate=1.2)
    assert (
        Prediction(**common(), status="predicted", failure_rate=0.0).failure_rate == 0
    )
    with pytest.raises(ValidationError):
        Bounds(lower=5, upper=2)


def criteria():
    return Criteria(
        slo=SLODefinition(
            latency_limit_ms=250, error_rate_limit=0.01, quality_floor=0.95
        ),
        violation_probability=0.0,
        timeout_limit=0.01,
        admission_rejection_limit=0.01,
        min_window_ns=100,
        min_completed=5,
        min_repetitions=1,
        max_backlog_growth_per_s=None,
    )


def point(load, passed):
    return ReferencePoint(
        load=Load(concurrency=load),
        repetition="one",
        throughput_per_s=None,
        p95_ms=None,
        p99_ms=10 if passed else 500,
        measurement_ns=200,
        observed_terminals=10,
        admitted=10,
        failed=0,
        timed_out=0,
        rejected_offers=0,
        incomplete=0,
        verdict="pass" if passed else "fail",
        violated_slos=() if passed else ("p99",),
    )


def reference(points, status, bounds):
    return EmpiricalReference(
        origin="measured_local",
        criteria=criteria(),
        points=points,
        status=status,
        capacity_bounds=bounds,
        label=ReferenceLabel(
            status="unidentified", resources=(), evidence=("no intervention",)
        ),
        limitations=(),
    )


def test_censored_references_and_unknowns():
    good, bad = point(10, True), point(20, False)
    r = reference((good,), "right_censored", Bounds(lower=10, upper=None))
    assert r.capacity_bounds.upper is None and r.points[0].throughput_per_s is None
    assert reference((bad,), "left_censored", Bounds(lower=None, upper=20))
    assert reference((good, bad), "bracketed", Bounds(lower=10, upper=20))
    with pytest.raises(ValidationError):
        reference((good, bad), "right_censored", Bounds(lower=10, upper=None))
    with pytest.raises(ValidationError):
        Features.model_validate_json(r.model_dump_json())
    with pytest.raises(ValidationError):
        EmpiricalReference.model_validate({**r.model_dump(), "origin": "simulated"})
    assert reference((bad, point(32, True)), "indeterminate", None)
    with pytest.raises(ValidationError):
        reference(
            (bad, point(32, True)), "right_censored", Bounds(lower=32, upper=None)
        )


def test_insufficient_tail_observations():
    p = point(5, True).model_copy(
        update={
            "observed_terminals": 1,
            "admitted": 1,
            "p99_ms": None,
            "verdict": "indeterminate",
        }
    )
    assert reference((p,), "indeterminate", None).points[0].p99_ms is None
    with pytest.raises(ValidationError):
        reference((p,), "right_censored", Bounds(lower=5, upper=None))


def test_label_support():
    res = Resource(kind="shared_pool", identity="connections")
    with pytest.raises(ValidationError):
        ReferenceLabel(
            status="intervention_supported",
            resources=(res,),
            evidence=("high utilization",),
        )
    with pytest.raises(ValidationError):
        ReferenceLabel(status="multiple", resources=(res, res), evidence=("tie",))


def test_split_cli(tmp_path):
    import subprocess

    path = tmp_path / "groups.json"
    path.write_text(json.dumps([group(i).model_dump() for i in range(5)]))
    dest = tmp_path / "split.json"
    subprocess.run(
        ["agentloadlab", "calibrate", "split", path, "--seed", "2", "--output", dest],
        check=True,
        capture_output=True,
    )
    assert len(SplitManifest.model_validate_json(dest.read_bytes()).assignments) == 5
