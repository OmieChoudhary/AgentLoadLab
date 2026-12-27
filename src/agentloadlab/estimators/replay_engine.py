"""Virtual clients for B3. Only the existing service kernel owns resources."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from functools import partial
from typing import Literal

from ..evaluation import ReplayStats
from ..randomness import random_stream
from ..simulation import Event, EventKind, Outcome, Request, Simulation, StopReason
from ..simulation.workflows import fixed_arrival
from ..simulation.workload import Workload
from .replay_templates import ReplayTemplate

type Timing = Literal["observed", "declared"]


@dataclass(frozen=True, slots=True)
class ReplayEvent:
    """Optional streaming trace. Source identities appear only on natural completion."""

    time_ns: int
    kind: Literal["admitted", "offered", "ended", "terminal", "rejected"]
    workflow: int
    agent: int
    source_workflow: int | None
    operation: str | None = None
    number: int | None = None
    service: str | None = None
    outcome: str | None = None
    branches: tuple[tuple[str, bool], ...] = ()

    @property
    def attempt_id(self) -> str | None:
        if self.number is None:
            return None
        return f"r{self.workflow}/{self.operation}/{self.number}"


type Trace = Callable[[ReplayEvent], None]


@dataclass(slots=True)
class _Instance:
    workflow: int
    agent: int
    start: int
    template: ReplayTemplate
    resolved: int = 0
    arrived: Counter[int] = field(default_factory=Counter)
    pending: dict[int, Event] = field(default_factory=dict)
    running: dict[int, tuple[int, Event | None]] = field(default_factory=dict)
    deadline: Event | None = None


class Replay:
    def __init__(
        self,
        source: tuple[ReplayTemplate, ...],
        work: Workload,
        simulation: Simulation,
        timing: Timing,
        seed: int,
        max_instances: int,
        trace: Trace | None,
        measured_services: set[str],
    ) -> None:
        self.source = source
        self.work = work
        self.window = work.window
        self.sim = simulation
        self.clock = simulation.kernel
        self.timing = timing
        self.seed = seed
        self.max_instances = max_instances
        self.trace = trace
        self.pick = random_stream(seed, "replay", "B3-template-v1")
        self.arrivals = random_stream(seed, "workload", "B3-arrivals-v1")
        self.rate = (
            Fraction(Decimal(str(work.arrival_rate))) if work.arrival_rate else None
        )
        self.active: dict[int, _Instance] = {}
        self.drawn: set[int] = set()
        self.count: Counter[str] = Counter()
        self.durations: Counter[int] = Counter()
        self.responses: dict[str, Counter[int]] = {
            s: Counter() for s in measured_services
        }
        self.censored_services: set[str] = set()
        self.stopped: str | None = None

    def _stop(self, reason: str) -> None:
        self.stopped = reason
        self.clock.stop()

    def _offer_at(self, when: int, agent: int | None) -> None:
        if when < self.window.admission_end_ns and (
            not self.work.max_workflows
            or self.count["offered"] < self.work.max_workflows
        ):
            self.clock.schedule_at(
                when, EventKind.REQUEST_ARRIVAL, partial(self._offer, agent)
            )

    def _open(self, index: int) -> None:
        assert self.rate is not None
        if self.work.arrivals == "poisson":
            gap = Fraction(self.arrivals.expovariate(1.0)) * 1_000_000_000 / self.rate
            when = self.clock.now_ns + round(gap)
        else:
            when = fixed_arrival(index, self.rate)
        self._offer_at(when, None)

    def _initial(self, agent: int, population: int) -> None:
        # Lazy even for a population much larger than the event budget.
        if agent + 1 < population:
            self.clock.schedule_at(
                0,
                EventKind.REQUEST_ARRIVAL,
                partial(self._initial, agent + 1, population),
            )
        self._offer(agent)

    def _offer(self, agent: int | None) -> None:
        wid = self.count["offered"]
        if self.work.max_workflows and wid >= self.work.max_workflows:
            return
        now = self.clock.now_ns
        if agent is None:
            agent = wid
            if not self.work.max_workflows or wid + 1 < self.work.max_workflows:
                self._open(wid + 1)
        if self.work.admission_limit and len(self.active) >= self.work.admission_limit:
            self.count["offered"] += 1
            self.count["rejected"] += 1
            if self.trace:
                self.trace(ReplayEvent(now, "rejected", wid, agent, None))
            return
        if self.count["admitted"] >= self.max_instances:
            self._stop("max_instances")
            return
        template = self.pick.choice(self.source)
        self.drawn.add(template.source_workflow)
        self.count["offered"] += 1
        self.count["admitted"] += 1
        w = _Instance(wid, agent, now, template)
        self.active[wid] = w
        self.count["peak"] = max(self.count["peak"], len(self.active))
        if self.trace:
            self.trace(ReplayEvent(now, "admitted", wid, agent, None))
        if self.work.deadline_ns:
            w.deadline = self.clock.schedule_after(
                self.work.deadline_ns,
                EventKind.CLIENT_DEADLINE,
                partial(self._finish, w, "timed_out"),
            )
        if not template.calls:
            self._tail(w)
            return
        for i in template.roots:
            if not self._ready(w, i):
                return

    def _ready(self, w: _Instance, i: int) -> bool:
        # Bound fan-out in memory as well as the total processed-event count.
        if self.clock.pending >= self.work.max_events:
            self._stop("pending_event_limit")
            return False
        call = w.template.calls[i]
        kind = (
            EventKind.RETRY_ELIGIBLE
            if call.attempt.number > 1
            else EventKind.REQUEST_ARRIVAL
        )
        w.pending[i] = self.clock.schedule_after(
            call.gap_ns, kind, partial(self._attempt, w, i)
        )
        return True

    def _emit_attempt(self, w: _Instance, i: int, outcome: str | None = None) -> None:
        if self.trace:
            a = w.template.calls[i].attempt
            self.trace(
                ReplayEvent(
                    self.clock.now_ns,
                    "ended" if outcome else "offered",
                    w.workflow,
                    w.agent,
                    None,
                    a.operation,
                    a.number,
                    a.service,
                    outcome,
                )
            )

    def _attempt(self, w: _Instance, i: int) -> None:
        del w.pending[i]
        a = w.template.calls[i].attempt
        self.count["attempts"] += 1
        self.count["operations"] += int(a.number == 1)
        self._emit_attempt(w, i)
        if self.timing == "observed":
            assert a.end_ns is not None
            timer = self.clock.schedule_after(
                a.end_ns - a.offered_ns,
                EventKind.SERVICE_COMPLETION,
                partial(self._resolve, w, i),
            )
        else:
            timer = None
            self.sim.submit(
                f"r{w.workflow}/{a.operation}/{a.number}",
                a.service,
                continuation=True,
                on_outcome=partial(self._service_end, w, i),
            )
        w.running[i] = (self.clock.now_ns, timer)

    def _service_end(self, w: _Instance, i: int, request: Request) -> None:
        if self.clock.termination or w.workflow not in self.active:
            return
        if request.outcome == Outcome.REJECTED:
            # A new rejection invalidates the sampled continuation. There is
            # no trace evidence for what this client would do next.
            self._stop("unobserved_backend_rejection")
            return
        self._resolve(w, i)

    def _resolve(self, w: _Instance, i: int) -> None:
        start, _ = w.running.pop(i)
        call = w.template.calls[i]
        a = call.attempt
        if a.service in self.responses:
            if a.outcome == "cancelled":
                self.censored_services.add(a.service)
            else:
                self.responses[a.service][self.clock.now_ns - start] += 1
        self._emit_attempt(w, i, call.attempt.outcome)
        w.resolved += 1
        for j in call.successors:
            w.arrived[j] += 1
            if w.arrived[j] == len(w.template.calls[j].predecessors):
                del w.arrived[j]
                if not self._ready(w, j):
                    return
        if w.resolved == len(w.template.calls):
            self._tail(w)

    def _tail(self, w: _Instance) -> None:
        assert w.template.outcome is not None
        if w.template.tail_ns:
            w.pending[-1] = self.clock.schedule_after(
                w.template.tail_ns,
                EventKind.SERVICE_COMPLETION,
                partial(self._finish, w, w.template.outcome, natural=True),
            )
        else:
            self._finish(w, w.template.outcome, natural=True)

    def _finish(self, w: _Instance, outcome: str, *, natural: bool = False) -> None:
        del self.active[w.workflow]
        if w.deadline:
            w.deadline.cancel()
        for event in w.pending.values():
            event.cancel()
        for i, (_, timer) in w.running.items():
            # Client withdrawal never frees a declared worker early.
            if timer:
                timer.cancel()
            self.censored_services.add(w.template.calls[i].attempt.service)
            self._emit_attempt(
                w, i, "incomplete" if outcome == "incomplete" else "cancelled"
            )
        now = self.clock.now_ns
        elapsed = now - w.start
        self.count[outcome] += 1
        if self.trace:
            self.trace(
                ReplayEvent(
                    now,
                    "terminal",
                    w.workflow,
                    w.agent,
                    w.template.source_workflow if natural else None,
                    outcome=outcome,
                    branches=w.template.branches if natural else (),
                )
            )
        if outcome == "incomplete":
            return
        if w.start >= self.window.warmup_ns:
            self.durations[elapsed] += 1
        if now >= self.window.warmup_ns:
            phase = "measurement" if now <= self.window.admission_end_ns else "drain"
            self.count[phase] += 1
            self.count[phase + "_success"] += int(outcome == "successful")
        if self.work.concurrency:
            self._offer_at(now + max(self.work.think_ns, int(elapsed == 0)), w.agent)

    def run(self) -> ReplayStats:
        if self.work.concurrency:
            n = self.work.concurrency
            population = min(
                n, self.work.admission_limit or n, self.work.max_workflows or n
            )
            self.clock.schedule_at(
                0, EventKind.REQUEST_ARRIVAL, partial(self._initial, 0, population)
            )
        else:
            self._open(0)
        result = self.sim.run()
        for w in tuple(self.active.values()):
            self._finish(w, "incomplete")
        if result.reason != StopReason.HORIZON and not self.stopped:
            self.stopped = result.reason.value
        return self.stats(self.stopped or result.reason.value)

    def stats(self, reason: str) -> ReplayStats:
        c = self.count
        return ReplayStats(
            timing=self.timing,
            replay_seed=self.seed,
            source_workflows=len(self.source),
            censored_sources=sum(t.censored for t in self.source),
            distinct_drawn=len(self.drawn),
            warmup_ns=self.work.warmup_ns,
            measurement_ns=self.work.duration_ns,
            drain_ns=self.work.drain_ns,
            offered=c["offered"],
            admitted=c["admitted"],
            rejected=c["rejected"],
            successful=c["successful"],
            failed=c["failed"],
            timed_out=c["timed_out"],
            cancelled=c["cancelled"],
            incomplete=c["incomplete"],
            measurement_completions=c["measurement"],
            measurement_successes=c["measurement_success"],
            drain_completions=c["drain"],
            drain_successes=c["drain_success"],
            latency_samples=self.durations.total(),
            operations=c["operations"],
            attempts=c["attempts"],
            peak_active=c["peak"],
            peak_backend=self.sim.execution.peak_active
            if self.timing == "declared" and self.clock.processed
            else None,
            events=self.clock.processed,
            termination=reason,
        )
