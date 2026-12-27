"""Sequential advisory policies over client observations and bounded forecasts."""

from collections.abc import Callable
from itertools import pairwise
from math import floor
from time import perf_counter
from typing import Literal, Self

from pydantic import (
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveInt,
    model_validator,
)

from .config import config_hash
from .estimators import METHODS
from .estimators.stochastic import Options
from .evaluation import Criteria, Features, Load, Prediction
from .evidence_report import qualify
from .prediction_runs import Entry, Request, compute
from .schemas import Contract, Id

type Policy = Literal["C0", "C1", "C2", "C3", "C4", "C5"]
type Action = Literal["SCALE_UP", "SCALE_DOWN", "HOLD", "ABSTAIN"]
type Constraint = Literal["pass", "fail", "unknown"]
POLICIES: dict[Policy, str] = {
    "C0": "Fixed concurrency",
    "C1": "Reactive thresholds with hysteresis",
    "C2": "Additive increase and multiplicative decrease",
    "C3": "B3 throughput optimization",
    "C4": "B4 throughput optimization",
    "C5": "Evidence-aware forecast advice",
}


class Observation(Contract):
    cohort: Id
    origin: Literal["synthetic", "simulated", "measured_local"]
    start_ns: NonNegativeInt
    end_ns: PositiveInt
    available_ns: PositiveInt
    concurrency: PositiveInt
    successful: NonNegativeInt | None
    completed: NonNegativeInt | None
    offered: NonNegativeInt | None
    failures: NonNegativeInt | None
    rejections: NonNegativeInt | None
    attempts: NonNegativeInt | None
    timeouts: NonNegativeInt | None
    workflow_timeouts: NonNegativeInt | None = None
    mean_ms: NonNegativeFloat | None
    p95_ms: NonNegativeFloat | None
    valid: bool = True

    @model_validator(mode="after")
    def reconcile(self) -> Self:
        if not self.start_ns < self.end_ns <= self.available_ns:
            raise ValueError("invalid measurement or release timestamps")
        for part, whole in (
            (self.completed, self.offered),
            (self.successful, self.completed),
            (self.failures, self.completed),
            (self.rejections, self.offered),
            (self.timeouts, self.attempts),
            (self.workflow_timeouts, self.completed),
        ):
            if part is not None and whole is not None and part > whole:
                raise ValueError("observation count exceeds its denominator")
        if (
            self.successful is not None
            and self.failures is not None
            and self.completed is not None
            and self.successful + self.failures > self.completed
            or self.completed is not None
            and self.rejections is not None
            and self.offered is not None
            and self.completed + self.rejections > self.offered
            or self.completed == 0
            and (self.mean_ms is not None or self.p95_ms is not None)
        ):
            raise ValueError("inconsistent observation counts or latency cohort")
        return self

    @property
    def duration_ns(self) -> int:
        return self.end_ns - self.start_ns

    @property
    def throughput(self) -> float | None:
        return (
            self.successful * 1e9 / self.duration_ns
            if self.successful is not None
            else None
        )

    @staticmethod
    def rate(count: int | None, denominator: int | None) -> float | None:
        return count / denominator if count is not None and denominator else None

    def metrics(self) -> dict[str, float | None]:
        return {
            "p95_ms": self.p95_ms,
            "failure_rate": self.rate(self.failures, self.completed),
            "rejection_rate": self.rate(self.rejections, self.offered),
            "timeout_rate": self.rate(self.workflow_timeouts, self.completed),
        }


class Settings(Contract):
    policy: Policy = "C3"
    grid: tuple[PositiveInt, ...] = Field(min_length=1, max_length=32)
    minimum: PositiveInt
    maximum: PositiveInt = Field(le=32)
    max_up: PositiveInt
    max_down: PositiveInt
    cooldown_ns: NonNegativeInt = 0
    freshness_ns: PositiveInt
    criteria: Criteria
    fixed: PositiveInt | None = None
    increase: PositiveInt = 1
    decrease_factor: float = Field(default=0.5, gt=0, lt=1)
    reactive_headroom_ms: NonNegativeFloat = 0
    forecast_headroom_ms: NonNegativeFloat = 0
    objective: Literal["max_throughput", "min_concurrency"] = "max_throughput"
    throughput_target: NonNegativeFloat | None = None
    evidence_windows: int = Field(default=2, ge=2, le=16)
    reversal_window: int = Field(default=5, ge=3, le=32)
    evidence_estimator: Literal["B3", "B4"] = "B3"

    @model_validator(mode="after")
    def support(self) -> Self:
        c = self.criteria
        if (
            tuple(sorted(set(self.grid))) != self.grid
            or self.grid[0] < self.minimum
            or self.grid[-1] > self.maximum
            or (self.policy == "C0" and self.fixed not in self.grid)
            or (self.fixed is not None and self.fixed not in self.grid)
            or (self.objective == "min_concurrency")
            != (self.throughput_target is not None)
            or (self.method == "B3" and c.min_repetitions != 1)
            or c.slo.latency_percentile != 0.95
            or c.slo.quality_floor != 0
            or c.service_slos
            or c.max_backlog_growth_per_s is not None
            or max(self.reactive_headroom_ms, self.forecast_headroom_ms)
            >= c.slo.latency_limit_ms
        ):
            raise ValueError(
                "invalid grid, objective, or unsupported advisory constraints"
            )
        return self

    @property
    def method(self) -> Literal["B3", "B4"] | None:
        if self.policy == "C3":
            return "B3"
        if self.policy == "C4":
            return "B4"
        return self.evidence_estimator if self.policy == "C5" else None

    def limits(self, headroom: float = 0) -> dict[str, float]:
        return {
            "p95_ms": self.criteria.slo.latency_limit_ms - headroom,
            "failure_rate": self.criteria.slo.error_rate_limit,
            "rejection_rate": self.criteria.admission_rejection_limit,
            "timeout_rate": self.criteria.timeout_limit,
        }


class Calibration(Contract):
    dataset_id: Id
    available_ns: NonNegativeInt
    features: Features
    options: Options
    max_queries: int = Field(default=8, ge=1, le=32)
    max_decision_offers: int = Field(default=20_000, ge=1, le=100_000)
    max_decision_events: int = Field(default=1_000_000, ge=1, le=10_000_000)

    @model_validator(mode="after")
    def bounded(self) -> Self:
        if (
            self.options.duration_ns > 10**10
            or self.options.drain_ns > 10**9
            or self.options.warmup_ns
            or self.options.admission_limit is not None
            or self.options.repetitions > 10
        ):
            raise ValueError("advice requires a bounded cold closed-loop forecast")
        return self


class Epoch(Contract):
    time_ns: PositiveInt
    current: PositiveInt
    observation: Observation | None = None

    @model_validator(mode="after")
    def causal(self) -> Self:
        if self.observation and (
            self.observation.available_ns > self.time_ns
            or self.observation.concurrency != self.current
        ):
            raise ValueError(
                "observation is from the future or another operating point"
            )
        return self


class Candidate(Contract):
    concurrency: PositiveInt
    state: Literal["pass", "fail", "unknown", "excluded"]
    reasons: tuple[str, ...] = ()
    checks: dict[str, Constraint] = Field(default_factory=dict)
    prediction: Prediction | None = None
    qualification: tuple[str, ...] = ()
    evidence_requests: tuple[str, ...] = ()
    pressure: dict[str, float] = Field(default_factory=dict)


class Decision(Contract):
    qualification: Literal["experimental_advice_requires_independent_verification"] = (
        "experimental_advice_requires_independent_verification"
    )
    policy: Policy
    policy_version: Literal["1.0"] = "1.0"
    time_ns: PositiveInt
    current: PositiveInt
    proposed: PositiveInt | None
    action: Action
    evidence_digest: Id
    calibration_id: Id | None
    cohort: Id | None
    observation_cohorts: tuple[Id, ...]
    observed_checks: dict[str, Constraint]
    candidates: tuple[Candidate, ...]
    throughput_change_per_s: float | None = None
    p95_change_ms: float | None = None
    mean_change_ms: float | None = None
    forecast_queries: NonNegativeInt = 0
    cooldown_remaining_ns: NonNegativeInt = 0
    reversals: NonNegativeInt = 0
    reasons: tuple[str, ...]
    limitations: tuple[str, ...] = (
        "Workflow tails have been underestimated in independent local studies.",
        "Point forecasts and simulation variation do not establish predictive coverage.",
        "The invoice operational verdict remains NO-GO.",
    )


class Timing(Contract):
    forecast_seconds: NonNegativeFloat
    decision_seconds: NonNegativeFloat


class Plan(Contract):
    candidates: tuple[PositiveInt, ...]
    queries: NonNegativeInt
    maximum_events: NonNegativeInt
    maximum_offers: NonNegativeInt
    within_budget: bool


def checks(
    values: dict[str, float | None], limits: dict[str, float]
) -> dict[str, Constraint]:
    return {
        name: "unknown"
        if (value := values.get(name)) is None
        else "fail"
        if value > limit
        else "pass"
        for name, limit in limits.items()
    }


def select(settings: Settings, candidates: tuple[Candidate, ...]) -> Candidate | None:
    eligible = [
        (c, c.prediction.throughput_per_s)
        for c in candidates
        if c.state == "pass"
        and c.prediction
        and c.prediction.throughput_per_s is not None
    ]
    if settings.throughput_target is not None:
        meeting = [c for c, rate in eligible if rate >= settings.throughput_target]
        return min(meeting, key=lambda c: c.concurrency, default=None)
    best = min(eligible, key=lambda item: (-item[1], item[0].concurrency), default=None)
    return best[0] if best else None


class Advisor:
    def __init__(
        self,
        settings: Settings,
        calibration: Calibration | None = None,
        *,
        predictor: Callable[[Request, Features], tuple[Entry, ...]] | None = None,
    ):
        self.calibration = calibration.model_copy(deep=True) if calibration else None
        self.settings = settings.model_copy(deep=True)
        self._predict = predictor or (
            lambda req, features: compute(req, features).entries
        )
        self._history: list[Observation] = []
        self._decisions: list[Decision] = []
        self._cohorts: set[str] = set()
        self._identity = config_hash(calibration) if calibration else None
        self._settings_id = config_hash(settings)

    def plan(self, current: int) -> Plan:
        s, cal = self.settings, self.calibration
        if not s.minimum <= current <= s.maximum:
            raise ValueError("current concurrency outside permitted bounds")
        points = tuple(
            n
            for n in sorted({*s.grid, current})
            if current - s.max_down <= n <= current + s.max_up
        )
        q = len(points) if s.method and cal else 0
        repetitions = cal.options.repetitions if cal and s.method == "B4" else 1
        events = q * repetitions * cal.options.max_events if cal else 0
        offers = q * repetitions * cal.options.max_workflows if cal else 0
        return Plan(
            candidates=points,
            queries=q,
            maximum_events=events,
            maximum_offers=offers,
            within_budget=cal is None
            or (
                q <= cal.max_queries
                and events <= cal.max_decision_events
                and offers <= cal.max_decision_offers
            ),
        )

    def _request(
        self, points: tuple[int, ...], cal: Calibration, method: str
    ) -> Request:
        f = cal.features
        return Request(
            action="sweep",
            methods=(method,),
            targets=tuple(Load(concurrency=n) for n in points),
            features_digest=config_hash(f),
            origin=f.dataset.origin,
            regime=f.regime,
            sources=f.dataset.size,
            censored=sum(
                w.outcome in (None, "incomplete") for w in f.dataset.workflows
            ),
            reference_concurrency=f.dataset.reference_concurrency,
            window_ns=f.dataset.measurement_duration_ns,
            cutoff_ns=f.dataset.cutoff_ns,
            declarations=tuple(f"{d.service}/{d.source}" for d in f.declared),
            criteria=self.settings.criteria,
            simulation=cal.options.model_copy(
                update={
                    "timing": "resource",
                    "repetitions": 1 if method == "B3" else cal.options.repetitions,
                }
            ),
            replay_timing="declared",
        )

    def _candidate(
        self, n: int, entry: Entry, req: Request, *, raising: bool
    ) -> Candidate:
        p = entry.prediction
        assert req.simulation is not None
        cap = req.simulation.max_workflows
        assessment = qualify(entry, req, None, None, None, ())
        replay, mc = p.replay, p.monte_carlo
        capped = bool(
            (replay and replay.offered >= cap)
            or (
                mc
                and any(
                    r.counts["offered"] >= cap or r.termination != "horizon"
                    for r in mc.repetitions
                )
            )
        )
        minimum = self.settings.criteria.min_completed
        incomplete = bool(
            (
                replay
                and (
                    replay.incomplete
                    or replay.cancelled
                    or replay.timed_out
                    or replay.latency_samples < minimum
                    or replay.measurement_ns < self.settings.criteria.min_window_ns
                )
            )
            or (
                mc
                and any(
                    r.counts["incomplete"]
                    or r.counts["cancelled"]
                    or r.counts["timed_out"]
                    or r.counts["successful"] + r.counts["failed"] < minimum
                    or r.measurement_ns < self.settings.criteria.min_window_ns
                    for r in mc.repetitions
                )
            )
        )
        margin = self.settings.forecast_headroom_ms if raising else 0
        evaluated = checks(
            {
                "p95_ms": p.p95_ms,
                "failure_rate": p.failure_rate,
                "timeout_rate": p.timeout_rate,
                "rejection_rate": p.rejection_rate,
            },
            self.settings.limits(margin),
        )
        reasons = list(p.reasons)
        if entry.guarded or capped:
            reasons.append("forecast_guard")
        if incomplete:
            reasons.append("forecast_cohort_incomplete")
        if set(evaluated.values()) & {"unknown"}:
            reasons.append("required_metric_unavailable")
        if p.throughput_per_s is None:
            reasons.append("throughput_unavailable")
        if entry.error:
            reasons.append("forecast_execution_error")
        if self.settings.policy == "C5" and assessment.slo != "predicted_pass":
            reasons.append("modeled_constraint_support_missing_or_failing")
        if (
            entry.error
            or capped
            or entry.guarded
            or incomplete
            or p.status != "predicted"
            or p.throughput_per_s is None
            or "unknown" in evaluated.values()
        ):
            state: Literal["pass", "fail", "unknown", "excluded"] = "unknown"
        elif "fail" in evaluated.values() or (
            self.settings.policy == "C5" and assessment.slo == "predicted_failure"
        ):
            state = "fail"
        elif self.settings.policy == "C5" and assessment.slo != "predicted_pass":
            state = "unknown"
        else:
            state = "pass"
        return Candidate(
            concurrency=n,
            state=state,
            checks=evaluated,
            reasons=tuple(reasons),
            prediction=p,
            qualification=assessment.qualifications,
            evidence_requests=assessment.measurements,
            pressure={
                key: v.mean
                for key, v in mc.variation.items()
                if v and key.endswith(".utilization")
            }
            if mc
            else {},
        )

    def decide(self, epoch: Epoch) -> tuple[Decision, Timing]:
        started = perf_counter()
        s, obs = self.settings, epoch.observation
        plan = self.plan(epoch.current)
        if len(self._decisions) >= 128 or (
            self._decisions and epoch.time_ns <= self._decisions[-1].time_ns
        ):
            raise ValueError("duplicate, unordered or excessive decision epochs")
        if obs and (
            obs.cohort in self._cohorts
            or (self._history and obs.start_ns < self._history[-1].end_ns)
        ):
            raise ValueError("duplicate, overlapping or unordered observation cohorts")
        now, current = epoch.time_ns, epoch.current
        previous = self._decisions[-1] if self._decisions else None
        actions = [
            d
            for d in self._decisions[-s.reversal_window :]
            if d.action in ("SCALE_UP", "SCALE_DOWN")
        ]
        reversals = sum(a.action != b.action for a, b in pairwise(actions))
        last_action = next(
            (
                d
                for d in reversed(self._decisions)
                if d.action in ("SCALE_UP", "SCALE_DOWN")
            ),
            None,
        )
        cooldown = (
            max(0, s.cooldown_ns - (now - last_action.time_ns)) if last_action else 0
        )
        history = [*self._history, obs] if obs else self._history
        fresh = [
            o
            for o in history
            if self._eligible(o, now)
            and o.concurrency == current
            and (obs is not None and o.origin == obs.origin)
        ]
        used = tuple(o.cohort for o in fresh)
        evaluated = checks(
            obs.metrics() if obs and self._eligible(obs, now) else {}, s.limits()
        )
        observed_fail = bool(
            obs and self._eligible(obs, now) and "fail" in evaluated.values()
        )
        candidates = {
            n: Candidate(
                concurrency=n,
                state="excluded",
                reasons=("outside_action_bounds",)
                if n not in plan.candidates
                else ("not_queried",),
            )
            for n in sorted({*s.grid, current})
        }
        reasons: list[str] = []
        proposed: int | None = current
        chosen: Prediction | None = None
        query_count = 0
        forecast_seconds = 0.0
        if s.policy == "C0":
            fixed = s.fixed
            assert fixed is not None
            proposed = min(
                (
                    n
                    for n in plan.candidates
                    if min(current, fixed) <= n <= max(current, fixed)
                ),
                key=lambda n: (abs(n - fixed), n),
            )
            reasons.append("fixed_target")
        elif observed_fail:
            target = (
                floor(current * s.decrease_factor)
                if s.policy == "C2"
                else current - s.max_down
            )
            lower = [n for n in plan.candidates if n < current]
            proposed = (
                min(lower, key=lambda n: (abs(n - target), n)) if lower else current
            )
            reasons.append("observed_constraint_violation")
        elif not obs or not self._eligible(obs, now) or "unknown" in evaluated.values():
            proposed = None
            reasons.append("missing_stale_or_incomplete_observation")
        elif cooldown:
            reasons.append("cooldown")
        elif s.policy in ("C1", "C2"):
            if (
                obs.p95_ms is not None
                and obs.p95_ms
                < s.criteria.slo.latency_limit_ms - s.reactive_headroom_ms
            ):
                proposed = max(n for n in plan.candidates if n <= current + s.increase)
                reasons.append("observed_headroom")
            else:
                reasons.append("hysteresis")
        elif s.policy == "C5" and (
            len(fresh) < s.evidence_windows
            or fresh[-s.evidence_windows :] != history[-s.evidence_windows :]
            or any(
                d.cohort is None for d in self._decisions[-(s.evidence_windows - 1) :]
            )
            or any(
                set(checks(o.metrics(), s.limits(s.reactive_headroom_ms)).values())
                != {"pass"}
                for o in fresh[-s.evidence_windows :]
            )
        ):
            proposed = None
            reasons.append("insufficient_consistent_observed_headroom")
        elif not self.calibration or self.calibration.available_ns > now:
            proposed = None
            reasons.append("calibration_unavailable_at_epoch")
        elif not plan.within_budget:
            proposed = None
            reasons.append("decision_forecast_budget")
        else:
            assert s.method is not None
            cal = self.calibration
            points = plan.candidates
            req = self._request(points, cal, s.method)
            t = perf_counter()
            entries = self._predict(req, cal.features.model_copy(deep=True))
            forecast_seconds = perf_counter() - t
            query_count = len(points)
            for n, entry in zip(points, entries, strict=True):
                p = entry.prediction
                if (
                    p.target.concurrency != n
                    or p.estimator != s.method
                    or p.regime != cal.features.regime
                    or p.version != METHODS[s.method].version
                ):
                    raise ValueError(
                        "forecast identity does not match requested candidate"
                    )
                candidates[n] = self._candidate(n, entry, req, raising=n > current)
                if s.policy == "C5" and n > current and not s.forecast_headroom_ms:
                    candidates[n] = candidates[n].model_copy(
                        update={
                            "state": "excluded",
                            "reasons": (
                                *candidates[n].reasons,
                                "explicit_forecast_headroom_required",
                            ),
                        }
                    )
            current_candidate = candidates[current]
            baseline = current_candidate.prediction
            if s.policy == "C5" and (
                current_candidate.state != "pass"
                or baseline is None
                or baseline.p95_ms is None
                or obs.p95_ms is None
                or obs.p95_ms > baseline.p95_ms + s.forecast_headroom_ms
            ):
                proposed = None
                reasons.append("current_forecast_observation_conflict_or_missing")
            else:
                selected = select(s, tuple(candidates.values()))
                proposed = selected.concurrency if selected else None
                chosen = selected.prediction if selected else None
                reasons.append(
                    "best_eligible_candidate"
                    if selected
                    else "no_supported_objective_candidate"
                )
            if any(c.state == "unknown" for c in candidates.values()):
                reasons.append("partial_forecast_support")
        if (
            proposed is not None
            and proposed != current
            and cooldown
            and (not observed_fail or proposed > current or s.policy == "C0")
        ):
            proposed, chosen = current, None
            reasons.append("cooldown")
        if (
            proposed is not None
            and proposed > current
            and reversals >= 2
            and s.policy != "C0"
        ):
            proposed, chosen = current, None
            reasons.append("oscillation_increase_blocked")
        action: Action = (
            "ABSTAIN"
            if proposed is None
            else "SCALE_UP"
            if proposed > current
            else "SCALE_DOWN"
            if proposed < current
            else "HOLD"
        )
        decision = Decision(
            policy=s.policy,
            time_ns=now,
            current=current,
            proposed=proposed,
            action=action,
            evidence_digest=config_hash(
                _Identity(
                    epoch=config_hash(epoch),
                    calibration=self._identity
                    if self.calibration and self.calibration.available_ns <= now
                    else None,
                    settings=self._settings_id,
                    previous=config_hash(previous) if previous else None,
                )
            ),
            calibration_id=self.calibration.dataset_id
            if self.calibration and self.calibration.available_ns <= now
            else None,
            cohort=obs.cohort if obs else None,
            observation_cohorts=used,
            observed_checks=evaluated,
            candidates=tuple(candidates.values()),
            reasons=tuple(reasons),
            throughput_change_per_s=self._delta(chosen.throughput_per_s, obs.throughput)
            if chosen and obs
            else None,
            mean_change_ms=self._delta(chosen.mean_ms, obs.mean_ms)
            if chosen and obs
            else None,
            p95_change_ms=self._delta(chosen.p95_ms, obs.p95_ms)
            if chosen and obs
            else None,
            forecast_queries=query_count,
            cooldown_remaining_ns=cooldown,
            reversals=reversals,
        )
        if obs:
            self._history.append(obs)
            self._cohorts.add(obs.cohort)
        self._decisions.append(decision.model_copy(deep=True))
        return decision, Timing(
            forecast_seconds=forecast_seconds, decision_seconds=perf_counter() - started
        )

    def _eligible(self, obs: Observation, now: int) -> bool:
        s = self.settings
        return (
            obs.valid
            and 0 <= now - obs.available_ns
            and now - obs.end_ns <= s.freshness_ns
            and obs.duration_ns >= s.criteria.min_window_ns
            and obs.completed is not None
            and obs.completed >= s.criteria.min_completed
        )

    @staticmethod
    def _delta(forecast: float | None, observed: float | None) -> float | None:
        return (
            forecast - observed
            if forecast is not None and observed is not None
            else None
        )


class _Identity(Contract):
    epoch: Id
    calibration: Id | None
    settings: Id
    previous: Id | None
