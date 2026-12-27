"""Assessment-only metrics for observed advisory sequences."""

from itertools import pairwise
from statistics import fmean
from typing import Self

from pydantic import NonNegativeFloat, NonNegativeInt, PositiveInt, model_validator

from .advisor import Decision, Observation, Settings, Timing, checks
from .schemas import Contract, Id


class Step(Contract):
    condition: Id
    observation: Observation | None
    decision: Decision
    timing: Timing

    @model_validator(mode="after")
    def evidence(self) -> Self:
        obs = self.observation
        if self.decision.cohort != (obs.cohort if obs else None) or (
            obs
            and (
                obs.available_ns > self.decision.time_ns
                or obs.concurrency != self.decision.current
            )
        ):
            raise ValueError("decision and assessment cohort disagree")
        return self


class Metrics(Contract):
    windows: NonNegativeInt
    measured_windows: NonNegativeInt
    successful_work: NonNegativeInt | None
    throughput_per_s: NonNegativeFloat | None
    slo_evaluable_windows: NonNegativeInt
    violation_windows: NonNegativeInt
    violation_window_seconds: NonNegativeFloat
    predicted_passes_evaluable: NonNegativeInt
    false_safe: NonNegativeInt
    false_safe_rate: NonNegativeFloat | None
    decisions: NonNegativeInt
    abstentions: NonNegativeInt
    decision_coverage: NonNegativeFloat | None
    scale_actions: NonNegativeInt
    applied_scale_actions: NonNegativeInt
    reversals: NonNegativeInt
    observed_action_reversals: NonNegativeInt
    recovery_seconds: tuple[NonNegativeFloat, ...]
    average_concurrency: NonNegativeFloat | None
    peak_concurrency: PositiveInt | None
    forecast_queries: NonNegativeInt
    forecast_seconds: NonNegativeFloat
    decision_seconds: NonNegativeFloat
    throughput_regret: None = None
    unnecessary_scale_down: None = None


def evaluate(rows: tuple[Step, ...], settings: Settings) -> Metrics:
    """Use the next observed same-condition window only when it ran at the proposal."""
    if any(a.decision.time_ns >= b.decision.time_ns for a, b in pairwise(rows)):
        raise ValueError("assessment requires chronological decisions")
    observations = [o for r in rows if (o := r.observation) and o.valid]

    def violation(o: Observation | None) -> bool | None:
        if (
            o is None
            or not o.valid
            or o.duration_ns < settings.criteria.min_window_ns
            or o.completed is None
            or o.completed < settings.criteria.min_completed
        ):
            return None
        states = checks(o.metrics(), settings.limits()).values()
        return True if "fail" in states else None if "unknown" in states else False

    outcomes = [violation(r.observation) for r in rows]
    evaluable = false_safe = 0
    for before, after in pairwise(rows):
        d, obs = before.decision, after.observation
        if (
            d.proposed is None
            or obs is None
            or obs.concurrency != d.proposed
            or obs.start_ns < d.time_ns
            or before.condition != after.condition
            or not any(
                c.concurrency == d.proposed and c.state == "pass" for c in d.candidates
            )
        ):
            continue
        outcome = violation(obs)
        if outcome is not None:
            evaluable += 1
            false_safe += outcome
    recovery = []
    degraded: int | None = None
    for row, outcome in zip(rows, outcomes, strict=True):
        obs = row.observation
        if obs and outcome is True and degraded is None:
            degraded = obs.start_ns
        if obs and outcome is False and degraded is not None:
            recovery.append((obs.end_ns - degraded) / 1e9)
            degraded = None
    actions = [
        r.decision.action
        for r in rows
        if r.decision.action in ("SCALE_UP", "SCALE_DOWN")
    ]
    actual = [
        b.concurrency - a.concurrency
        for a, b in pairwise(observations)
        if a.concurrency != b.concurrency
    ]
    exposure = sum(o.duration_ns for o in observations)
    complete_work = (
        sum(o.successful or 0 for o in observations)
        if (observations and all(o.successful is not None for o in observations))
        else None
    )
    return Metrics(
        windows=len(rows),
        measured_windows=len(observations),
        successful_work=complete_work,
        throughput_per_s=complete_work * 1e9 / exposure
        if complete_work is not None and exposure
        else None,
        slo_evaluable_windows=sum(v is not None for v in outcomes),
        violation_windows=sum(v is True for v in outcomes),
        violation_window_seconds=sum(
            r.observation.duration_ns / 1e9
            for r, v in zip(rows, outcomes, strict=True)
            if v and r.observation
        ),
        predicted_passes_evaluable=evaluable,
        false_safe=false_safe,
        false_safe_rate=false_safe / evaluable if evaluable else None,
        decisions=len(rows),
        abstentions=sum(r.decision.action == "ABSTAIN" for r in rows),
        decision_coverage=fmean(r.decision.action != "ABSTAIN" for r in rows)
        if rows
        else None,
        scale_actions=len(actions),
        applied_scale_actions=sum(
            a.decision.proposed == b.decision.current
            and a.decision.current != b.decision.current
            for a, b in pairwise(rows)
        ),
        reversals=sum(a != b for a, b in pairwise(actions)),
        observed_action_reversals=sum(a * b < 0 for a, b in pairwise(actual)),
        recovery_seconds=tuple(recovery),
        average_concurrency=sum(o.concurrency * o.duration_ns for o in observations)
        / exposure
        if exposure
        else None,
        peak_concurrency=max((o.concurrency for o in observations), default=None),
        forecast_queries=sum(r.decision.forecast_queries for r in rows),
        forecast_seconds=sum(r.timing.forecast_seconds for r in rows),
        decision_seconds=sum(r.timing.decision_seconds for r in rows),
    )
