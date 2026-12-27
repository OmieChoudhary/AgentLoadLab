import json
import subprocess
import sys
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from agentloadlab.advisor import Advisor, Calibration, Epoch, Observation, Settings
from agentloadlab.advisor_cli import Sequence, run
from agentloadlab.advisor_evaluation import Step, evaluate
from agentloadlab.config import config_hash
from agentloadlab.controller_study import build, settings, verify_freeze
from agentloadlab.estimators.stochastic import Options
from agentloadlab.evaluation import Case, Dataset, Features, Prediction
from agentloadlab.prediction_runs import Entry


def policy(identifier="C3", **changes):
    default = settings(identifier, 1)
    values = {
        "grid": (1, 4, 8, 12, 16, 20, 32),
        "minimum": 1,
        "maximum": 32,
        "max_up": 24,
        "max_down": 31,
        "increase": 4,
        "cooldown_ns": 0,
        "forecast_headroom_ms": 0.0,
        "reactive_headroom_ms": 25.0,
    }
    values.update(changes)
    return Settings.model_validate({**default.model_dump(), **values})


def epoch(i=0, current=8, p95=100.0, *, valid=True, missing=False):
    start = i * 2 * 10**9
    end = start + 10**9
    obs = Observation(
        cohort=f"cohort-{i}",
        origin="synthetic",
        concurrency=current,
        start_ns=start,
        end_ns=end,
        available_ns=end + 1,
        offered=12,
        completed=12,
        successful=12,
        failures=0,
        rejections=0,
        attempts=12,
        timeouts=0,
        workflow_timeouts=0,
        mean_ms=75,
        p95_ms=p95,
        valid=valid,
    )
    return Epoch(time_ns=end + 2, current=current, observation=None if missing else obs)


def calibration(**changes):
    view = Features(
        regime="black",
        dataset=Dataset(
            origin="simulated",
            size=5,
            measurement_duration_ns=100,
            cutoff_ns=100,
            workflows=tuple(
                Case(
                    workflow=i,
                    agent=i,
                    start_ns=0,
                    end_ns=1,
                    outcome="successful",
                    attempts=(),
                    nodes=(),
                )
                for i in range(5)
            ),
        ),
    )
    return Calibration(
        **{
            "dataset_id": "sample",
            "available_ns": 0,
            "features": view,
            "options": Options(repetitions=2, max_workflows=500),
            **changes,
        }
    )


def forecasts(points):
    def predict(req, features):
        output = []
        for target in req.targets:
            rate, tail, status = points.get(
                target.concurrency, (None, None, "non_identifiable")
            )
            output.append(
                Entry(
                    throughput_kind="forecast",
                    seconds=0.1,
                    prediction=Prediction(
                        estimator=req.methods[0],
                        version="1.0",
                        regime=features.regime,
                        target=target,
                        status=status,
                        assumptions=(),
                        validity_limits=(),
                        throughput_per_s=rate,
                        p95_ms=tail,
                        failure_rate=0 if rate is not None else None,
                        timeout_rate=0 if rate is not None else None,
                        rejection_rate=0 if rate is not None else None,
                        reasons=()
                        if rate is not None
                        else ("fixture_test_support_missing",),
                    ),
                )
            )
        return tuple(output)

    return predict


def candidate_policy(values, **kwargs):
    advisor = Advisor(
        policy(grid=(4, 8, 12, 16), minimum=4, maximum=16, **kwargs),
        calibration(),
        predictor=forecasts(values),
    )
    return advisor.decide(epoch())[0]


def rates(throughputs, tails=(100, 150, 220, 310)):
    return {
        n: (t, p, "predicted")
        for n, t, p in zip((4, 8, 12, 16), throughputs, tails, strict=True)
    }


def test_a_fixed():
    d, _ = Advisor(policy("C0", fixed=8)).decide(epoch())
    assert (d.action, d.proposed) == ("HOLD", 8)


def test_b_bounded_increase():
    values = {
        8: (50, 110, "predicted"),
        12: (80, 120, "predicted"),
        20: (180, 130, "predicted"),
    }
    d, _ = Advisor(policy(max_up=4), calibration(), predictor=forecasts(values)).decide(
        epoch()
    )
    assert d.proposed == 12
    assert next(c for c in d.candidates if c.concurrency == 20).reasons == (
        "outside_action_bounds",
    )


def test_e_throughput_constrained_choice():
    s = policy().criteria
    d = candidate_policy(
        rates((40, 75, 95, 105)),
        criteria=s.model_copy(
            update={"slo": s.slo.model_copy(update={"latency_limit_ms": 250})}
        ),
    )
    assert d.proposed == 12 and d.action == "SCALE_UP"
    assert d.candidates[-1].state == "fail"


def test_f_missing_tail_is_unknown():
    d = candidate_policy(rates((40, 75, 95, 105), (100, 150, None, None)))
    assert d.proposed == 8 and d.candidates[2].checks["p95_ms"] == "unknown"


@pytest.mark.parametrize("values", [(40, 75, 70, 68), (40, 75, 75, 68)])
def test_g_h_non_monotonic_and_lower_tie(values):
    assert candidate_policy(rates(values, (80, 90, 100, 110))).proposed == 8


def test_minimum_throughput_objective():
    assert (
        candidate_policy(
            rates((40, 75, 95, 105), (80, 90, 100, 110)),
            objective="min_concurrency",
            throughput_target=75,
        ).proposed
        == 8
    )


@pytest.mark.parametrize(("name", "expected"), [("C1", 12), ("C2", 8)])
def test_i_j_observed_decrease(name, expected):
    assert (
        Advisor(policy(name, max_down=8 if name == "C2" else 4))
        .decide(epoch(current=16, p95=181))[0]
        .proposed
        == expected
    )


def test_k_cooldown_and_observed_override():
    advisor = Advisor(policy("C1", cooldown_ns=8 * 10**9, max_down=4))
    assert advisor.decide(epoch())[0].action == "SCALE_UP"
    assert advisor.decide(epoch(1, 12))[0].action == "HOLD"
    d, _ = advisor.decide(epoch(2, 12, 181))
    assert d.proposed == 8 and d.cooldown_remaining_ns > 0


def test_l_stale_and_missing_do_not_increase():
    advisor = Advisor(policy("C1", freshness_ns=1))
    assert advisor.decide(epoch())[0].action == "ABSTAIN"
    assert advisor.decide(epoch(1, missing=True))[0].action == "ABSTAIN"


def test_m_observed_failure_precedes_forecast():
    def forbidden(*_):
        pytest.fail("observed violation should take precedence")

    advisor = Advisor(policy("C5", max_down=4), calibration(), predictor=forbidden)
    decision, _ = advisor.decide(epoch(p95=200))
    assert decision.action == "SCALE_DOWN" and decision.forecast_queries == 0


def test_n_future_information_does_not_change_prior_decision():
    first = epoch()
    settings_ = policy("C1")
    a = run(Sequence(settings=settings_, epochs=(first, epoch(1, 12, 181))))
    b = run(Sequence(settings=settings_, epochs=(first, epoch(1, 12, 100))))
    assert a.decisions[0] == b.decisions[0] and a.decisions[1] != b.decisions[1]
    cal_a = calibration(available_ns=10**12)
    cal_b = calibration(available_ns=10**12, dataset_id="later")
    assert (
        Advisor(policy(), cal_a).decide(first)[0]
        == Advisor(policy(), cal_b).decide(first)[0]
    )
    with pytest.raises(ValidationError, match="future"):
        Epoch(time_ns=1, current=8, observation=first.observation)


@pytest.mark.parametrize("status", ["non_identifiable", "failed"])
def test_o_p_structural_and_execution_guards(status):
    result = candidate_policy({8: (None, None, status)})
    assert result.action == "ABSTAIN"
    assert ("forecast_guard" in result.candidates[1].reasons) == (status == "failed")


def test_q_reversal_detection_and_recovery():
    advisor = Advisor(policy("C1", max_down=4))
    epochs = tuple(
        epoch(i, n, 190 if i % 2 else 90) for i, n in enumerate((8, 12, 8, 12, 8))
    )
    rows = []
    for e in epochs:
        d, time = advisor.decide(e)
        rows.append(
            Step(
                condition="constant", observation=e.observation, decision=d, timing=time
            )
        )
    # Two reversals suppress a fresh increase. Downward violation responses still run.
    assert rows[-1].decision.action == "HOLD"
    assert rows[-1].decision.reversals >= 2
    score = evaluate(tuple(rows), advisor.settings)
    assert score.observed_action_reversals == 3
    assert score.recovery_seconds


def test_r_no_evaluable_forecast_pass():
    advisor = Advisor(policy("C1"))
    e = epoch()
    d, timing = advisor.decide(e)
    score = evaluate(
        (
            Step(
                condition="nominal",
                observation=e.observation,
                decision=d,
                timing=timing,
            ),
        ),
        advisor.settings,
    )
    assert score.predicted_passes_evaluable == 0 and score.false_safe_rate is None


def test_s_input_immutability_and_duplicate_window():
    data = calibration()
    old = config_hash(data)
    advisor = Advisor(policy(), data, predictor=forecasts({}))
    first = epoch()
    advisor.decide(first)
    with pytest.raises(ValueError, match="duplicate"):
        advisor.decide(first.model_copy(update={"time_ns": first.time_ns + 100}))
    assert config_hash(data) == old


def test_t_fresh_process_cli_decisions(tmp_path):
    spec = Sequence(settings=policy("C1"), epochs=(epoch(), epoch(1, 12, 181)))
    path = tmp_path / "sequence.json"
    path.write_text(spec.model_dump_json())
    command = [
        sys.executable,
        "-c",
        "from agentloadlab.cli import main; raise SystemExit(main())",
        "advise",
        "run",
        str(path),
        "--json",
    ]
    a = json.loads(subprocess.check_output(command))
    b = json.loads(subprocess.check_output(command))
    assert a["decisions"] == b["decisions"]
    assert a["decisions_digest"] == b["decisions_digest"]


@given(
    current=st.integers(1, 32),
    maximum_up=st.integers(1, 8),
    maximum_down=st.integers(1, 8),
    failed=st.booleans(),
)
def test_c_d_integer_ramps_and_limits(current, maximum_up, maximum_down, failed):
    setting = policy(
        "C2",
        grid=tuple(range(1, 33)),
        increase=8,
        max_up=maximum_up,
        max_down=maximum_down,
    )
    d, _ = Advisor(setting).decide(epoch(current=current, p95=181 if failed else 100))
    assert d.proposed is not None
    assert max(1, current - maximum_down) <= d.proposed <= min(32, current + maximum_up)


def test_formal_draft_cannot_collect_without_receipt():
    manifest = build("formal", Path("configs"))
    assert manifest.study.slot_count == 124
    with pytest.raises(ValueError, match="scientific approval"):
        verify_freeze(manifest, None)


def test_offer_budget_withholds_queries():
    def forbidden(*_):
        pytest.fail("forecast budget must be checked before execution")

    d, _ = Advisor(
        policy(), calibration(max_decision_offers=1), predictor=forbidden
    ).decide(epoch())
    assert d.action == "ABSTAIN" and d.reasons == ("decision_forecast_budget",)
    assert d.forecast_queries == 0


@pytest.mark.parametrize("offer_cap", [500, 10])
def test_b3_canonical_replay_across_processes(tmp_path, offer_cap):
    from agentloadlab.evaluation import Attempt, DeclaredLimit

    dataset = Dataset(
        origin="simulated",
        size=5,
        measurement_duration_ns=1_000_000_000,
        cutoff_ns=1_000_000_000,
        workflows=tuple(
            Case(
                workflow=i,
                agent=0,
                start_ns=i * 10_000_000,
                end_ns=(i + 1) * 10_000_000,
                outcome="successful",
                nodes=(),
                attempts=(
                    Attempt(
                        operation="op",
                        number=1,
                        service="tool",
                        parents=(),
                        offered_ns=i * 10_000_000,
                        sent_ns=i * 10_000_000,
                        end_ns=(i + 1) * 10_000_000,
                        outcome="completed",
                    ),
                ),
            )
            for i in range(5)
        ),
    )
    cal = Calibration(
        dataset_id=config_hash(dataset),
        available_ns=0,
        features=Features(
            regime="gray",
            dataset=dataset,
            declared=(
                DeclaredLimit(
                    service="tool",
                    workers=2,
                    holding_time_ns=10_000_000,
                    source="operator_declaration",
                ),
            ),
        ),
        options=Options(seed=9, max_workflows=offer_cap, max_events=20_000),
    )
    s = policy(grid=(4, 8, 12), minimum=4, maximum=12)
    path = tmp_path / "actual-forecast.json"
    path.write_text(
        Sequence(settings=s, calibration=cal, epochs=(epoch(),)).model_dump_json()
    )
    command = [
        sys.executable,
        "-c",
        "from agentloadlab.cli import main; raise SystemExit(main())",
        "advise",
        "run",
        str(path),
        "--json",
    ]
    a, b = (json.loads(subprocess.check_output(command)) for _ in range(2))
    assert a["decisions"] == b["decisions"]
    assert a["decisions"][0]["forecast_queries"] == 3
    candidates = a["decisions"][0]["candidates"]
    if offer_cap == 10:
        assert a["decisions"][0]["action"] == "ABSTAIN"
        assert all(
            row["state"] == "unknown" and "forecast_guard" in row["reasons"]
            for row in candidates
        )
    else:
        assert all(row["state"] == "pass" for row in candidates)


def test_false_safe_counts_only_applied_same_condition():
    advisor = Advisor(
        policy(max_up=4),
        calibration(),
        predictor=forecasts({12: (110, 110, "predicted")}),
    )
    first, second = epoch(), epoch(1, 12, 181)
    steps = []
    for e in (first, second):
        d, timing = advisor.decide(e)
        steps.append(
            Step(
                condition="nominal",
                observation=e.observation,
                decision=d,
                timing=timing,
            )
        )
    result = evaluate(tuple(steps), advisor.settings)
    assert result.predicted_passes_evaluable == result.false_safe == 1
    assert result.false_safe_rate == 1 and result.applied_scale_actions == 1
    switched = steps[1].model_copy(update={"condition": "reduced"})
    assert evaluate((steps[0], switched), advisor.settings).false_safe_rate is None
