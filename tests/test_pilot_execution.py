"""Independent arithmetic and experiment-boundary tests."""

import json
from math import sqrt
from pathlib import Path

import pytest

from agentloadlab.config import config_hash, load_config
from agentloadlab.fixture_observations import Observation, PublicTrace, Workflow
from agentloadlab.manifests import write_record
from agentloadlab.pilot import Freeze, Protocol, RunSlot, schedule
from agentloadlab.pilot_adapters import (
    Exposure,
    MeasurementResult,
    ObservationWindow,
    calibration,
    controlled,
    gray_features,
    normalize,
    queries,
)
from agentloadlab.pilot_run import (
    _execute,
    assert_sealed,
    build,
    collect,
    execute,
    prediction_seal,
    verify_receipt,
)
from agentloadlab.pilot_scoring import (
    aggregate,
    bound_diagnostic,
    crossing,
    decision_scores,
    error,
    joint_slo,
    operational,
    primary,
    topology_mae,
    unanimous,
)

PROTOCOL = Path("research/pilot_protocol.json")
CONFIGS = Path("configs")


@pytest.fixture
def protocol():
    return Protocol.model_validate_json(PROTOCOL.read_bytes())


def test_error_examples():
    rows = [error(p, 100) for p in (90, 100, 130)]
    assert [r.signed for r in rows] == [-10, 0, 30]
    stats = aggregate(rows)
    assert stats["mae"] == pytest.approx(40 / 3)
    assert stats["bias"] == pytest.approx(20 / 3)
    assert stats["rmse"] == pytest.approx(sqrt(1000 / 3))
    assert stats["median_rae"] == 0.1
    assert error(10, 0).relative is None
    assert aggregate([])["mae"] is None


def test_equal_weight_and_registered_gain(protocol):
    assert (
        sum(
            topology_mae(
                {
                    ("a", 2, 1): error(10, 0),
                    ("a", 2, 2): error(10, 0),
                    ("b", 2, 1): error(20, 0),
                    ("c", 2, 1): error(60, 0),
                }
            ).values()
        )
        / 3
        == 30
    )
    keys = {
        (t, n, b) for t in ("a", "b", "c") for n in (2, 4, 6, 8, 10) for b in (1, 2, 3)
    }
    observed = {k[:2]: 100 for k in keys}
    baseline = dict.fromkeys(keys, 120)
    candidate = dict.fromkeys(keys, 118)
    result = primary(keys, observed, baseline, candidate, protocol.acceptance)
    assert (len(observed), result["matched"], result["verdict"]) == (15, 45, "pass")
    assert result["relative_improvement"] == pytest.approx(0.1)
    assert result["absolute_improvement"] == 2
    assert (
        primary(
            keys, observed, dict.fromkeys(keys, 100), candidate, protocol.acceptance
        )["relative_improvement"]
        is None
    )
    weak = {k: v for k, v in candidate.items() if k[0] != "c" or k[1] in (2, 4, 6)}
    assert (
        primary(keys, observed, baseline, weak, protocol.acceptance)["verdict"]
        == "inconclusive"
    )


def test_exposure_bound_and_inventory(protocol):
    slot = next(s for s in schedule(protocol) if s.phase == "calibration")
    exposure = Exposure(concurrency=1, measurement_ns=5_000_000_000, successes=100)
    assert exposure.predict(8) == 160
    grid = queries(slot, (2, 4, 6, 8, 10), (5, 10, 25))
    assert (
        sum(q.concurrency == 8 and q.method == "B0" and q.size is None for q in grid)
        == 1
    )
    assert len(grid) == 125
    assert bound_diagnostic(80, 100) == {
        "exceeded": True,
        "excess": 20.0,
        "tightness": 1.25,
    }
    assert bound_diagnostic(0, 0)["tightness"] is None


def test_joint_violations_and_references():
    rows = [(True, False, False), (False, True, False)] + [(False, False, False)] * 8
    result = joint_slo(rows, 10, 0.1)
    assert (result.latency, result.failure, result.joint, result.decision) == (
        0.1,
        0.1,
        0.2,
        "fail",
    )
    assert joint_slo(rows[1:] + [(False, False, False)], 10, 0.1).decision == "pass"
    assert joint_slo(rows[1:] + [None], 10, 0.1).decision == "unknown"
    assert unanimous(["pass", "fail", "pass"], 3) == "unknown"
    assert unanimous(["pass", "pass"], 3) == "unknown"
    assert unanimous(["fail", "fail", "fail"], 3) == "fail"


def test_threshold_exact_and_minimum(protocol):
    row = MeasurementResult(
        exposure=Exposure(concurrency=8, measurement_ns=5_000_000_000, successes=99),
        offered=100,
        rejected=0,
        admitted=100,
        failures=1,
        terminals=100,
        unresolved=0,
        drain_successes=0,
        spill_workflows=0,
        spill_attempts=0,
        attempts=100,
        initial_attempts=100,
        attempt_timeouts=0,
        mean_ms=100,
        p95_ms=250,
        max_loop_lag_ms=0,
    )
    assert row.verdict(protocol) == "pass"
    assert row.model_copy(update={"p95_ms": 250.001}).verdict(protocol) == "fail"
    assert row.model_copy(update={"terminals": 49}).verdict(protocol) == "unknown"
    assert row.model_copy(update={"unresolved": 1}).verdict(protocol) == "unknown"


def test_decision_denominators_and_crossings(protocol):
    observed = {
        ("erp", 2): "pass",
        ("erp", 4): "fail",
        ("erp", 6): "unknown",
        ("erp", 8): "fail",
    }
    predicted = {("erp", 2): "fail", ("erp", 4): "pass", ("erp", 6): "pass"}
    row = decision_scores(predicted, observed)
    assert row["false_safe_cells"] == [("erp", 4)] and row["false_safe_fraction"] == 1
    assert row["missed_violation"] == 0.5 and row["false_alarm_fraction"] == 1
    assert row["decision_coverage"] == pytest.approx(2 / 3)
    assert row["unresolved_reference_fraction"] == 0.25
    assert decision_scores({}, observed)["false_safe_fraction"] is None
    assert (
        operational(predicted, observed, protocol.acceptance)["verdict"]
        == "inconclusive"
    )
    assert crossing({2: "pass", 4: "pass"})["status"] == "right_censored"
    assert crossing({2: "fail", 4: "fail"})["status"] == "left_censored"
    assert crossing({2: "pass", 4: "fail"})["bracket"] == (2, 4)
    assert crossing({2: "fail", 4: "pass", 6: "unknown"})["status"] == "non_monotonic"
    assert crossing({2: "pass", 4: "unknown", 6: "fail"})["status"] == "incomplete"


def test_cutoff_and_nested_public_calibration(protocol, tmp_path):
    wf = tuple(
        Workflow(
            workflow_id=f"invoice{i}",
            agent_id=0,
            start_ns=i * 1000,
            end_ns=i * 1000 + 999,
            outcome="ok",
        )
        for i in range(1, 26)
    )
    requests = tuple(
        Observation(
            request_id=f"w{i}n1a1",
            parent_request_id=None,
            workflow_id=w.workflow_id,
            agent_id=0,
            service_id="docs",
            attempt=1,
            offered_ns=w.start_ns,
            sent_ns=w.start_ns,
            terminal_ns=w.end_ns,
            outcome="ok",
        )
        for i, w in enumerate(wf, 1)
    )
    stop = 5_000_000_000
    extra = Workflow(
        workflow_id="invoice26",
        agent_id=0,
        start_ns=stop - 1,
        end_ns=stop + 1_000_000_001,
        outcome="ok",
    )
    trace = PublicTrace(run_id="case", requests=requests, workflows=(*wf, extra))
    window = ObservationWindow(
        run_id="case",
        start_ns=0,
        stop_ns=stop,
        drain_end_ns=extra.end_ns,
        offered=26,
        dropped=0,
        max_loop_lag_ms=0,
        request_counts={"ok": 25},
        workflow_counts={"ok": 26},
    )
    slot = RunSlot(phase="calibration", topology="erp", concurrency=1, block=1, seed=42)
    metrics = normalize(trace, window, slot, protocol)
    assert (
        metrics.exposure.successes == 25
        and metrics.unresolved == 1
        and metrics.spill_workflows == 1
    )
    path = tmp_path / "observations.json"
    write_record(path, trace)
    samples = calibration(path, window, protocol, slot)
    assert samples[5][1].selected == samples[25][1].selected[:5]
    assert samples[10][1].selected == samples[25][1].selected[:10]
    assert samples[25][0].reference_concurrency is None
    spec = controlled(load_config(CONFIGS / "invoice-erp.json"))
    assert spec.provenance == "controlled_generator_declaration"
    assert all(
        d.failure_probability is None and d.queue_limit is None for d in spec.limits
    )
    features = gray_features(samples[25][0], spec)
    assert features.declared_missing_probability is None
    assert any(w.nodes for w in features.dataset.workflows)
    with pytest.raises(ValueError, match="N=1"):
        calibration(
            path, window, protocol, slot.model_copy(update={"phase": "reference"})
        )
    with pytest.raises(ValueError, match="identity"):
        normalize(trace, window.model_copy(update={"run_id": "other"}), slot, protocol)


def test_seal_rejects_tampering_and_incompatible_mode(protocol, tmp_path):
    formal = build(protocol, CONFIGS, "formal")
    development = build(protocol, CONFIGS, "development")
    assert {s.seed for s in formal.slots}.isdisjoint(s.seed for s in development.slots)
    assert len(formal.queries) == 1125 and len(development.slots) == 6
    assert config_hash(formal) != config_hash(development)
    with pytest.raises(ValueError, match="freeze receipt"):
        execute(tmp_path / "formal", formal, protocol, CONFIGS, None)
    assert not (tmp_path / "formal").exists()
    with pytest.raises(ValueError, match="seal"):
        assert_sealed(tmp_path, development)
    prediction = tmp_path / "predictions" / "control.json"
    prediction.parent.mkdir()
    prediction.write_text(json.dumps({"payload": 42}))
    write_record(
        tmp_path / "prediction-seal.json", prediction_seal(tmp_path, development)
    )
    assert_sealed(tmp_path, development)
    with pytest.raises(ValueError, match="seal"):
        assert_sealed(tmp_path, formal)
    prediction.write_text(json.dumps({"payload": 43}))
    with pytest.raises(ValueError, match="seal"):
        assert_sealed(tmp_path, development)


def test_freeze_identity_and_unsealed_reference_rejected(protocol, tmp_path):
    bench = build(protocol, CONFIGS, "formal")
    dev = build(protocol, CONFIGS, "development")
    receipt = Freeze(
        protocol_digest=config_hash(protocol),
        implementation_revision=protocol.implementation_revision,
        approval_record="test-receipt",
        benchmark_manifest_digest=config_hash(bench),
        analysis_revision=bench.analysis_revision,
        approved=protocol.outstanding_approvals,
    )
    verify_receipt(protocol, bench, receipt, CONFIGS)
    for wrong in (
        dev,
        bench.model_copy(update={"analysis_revision": "0" * 40}),
        bench.model_copy(update={"declarations": {}}),
        bench.model_copy(update={"slots": bench.slots[:-1]}),
    ):
        with pytest.raises(ValueError, match="benchmark identity"):
            verify_receipt(protocol, wrong, receipt, CONFIGS)
    (tmp_path / "reference").mkdir()
    with pytest.raises(ValueError, match="without a prediction seal"):
        _execute(tmp_path, dev, protocol, CONFIGS)


def test_started_slot_resumes_without_running_again(protocol, tmp_path, monkeypatch):
    bench = build(protocol, CONFIGS, "development")
    slot = bench.slots[0]
    folder = tmp_path / slot.phase / slot.identity
    folder.mkdir(parents=True)

    def fail(*args, **kwargs):
        pytest.fail("fixture must not be restarted")

    monkeypatch.setattr("agentloadlab.pilot_run.subprocess.run", fail)
    first = collect(tmp_path, bench, protocol, slot, CONFIGS)
    assert first.status == "interrupted"
    assert collect(tmp_path, bench, protocol, slot, CONFIGS) == first
