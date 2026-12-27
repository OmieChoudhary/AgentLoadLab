"""Virtual workflow clients. Only the service kernel owns backend work."""

from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from functools import partial
from graphlib import TopologicalSorter
from typing import Any

from ..randomness import random_stream
from ..schemas import POSITIVE_BRANCH_RULES, ExperimentConfig, TaskSpec
from .demand import Demand, milliseconds_to_ns
from .kernel import Event, EventKind
from .metrics import Occupancy, Result
from .request import BackendState, Outcome, Request
from .runner import Simulation
from .workload import Evidence, Workload, latency, validate

type Sink = Callable[[str, dict[str, Any]], None]


def fixed_arrival(index: int, rate: Fraction) -> int:
    """First integer tick at or after the scheduled absolute arrival time."""
    return (
        index * 1_000_000_000 * rate.denominator + rate.numerator - 1
    ) // rate.numerator


class State(StrEnum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    RETRY = "waiting_for_retry"
    SUCCESS = "successful"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


@dataclass
class Call:
    node: TaskSpec
    number: int
    id: str
    offered: int
    timer: Event | None = None
    request: Request | None = None


@dataclass
class Instance:
    id: str
    agent: str
    start: int
    states: dict[str, State]
    calls: dict[str, Call] = field(default_factory=dict)
    timers: dict[str, Event] = field(default_factory=dict)
    evidence: Evidence = field(default_factory=Evidence)
    missing: bool | None = None
    timeout: bool = False


class WorkflowSimulation:
    def __init__(
        self,
        config: ExperimentConfig,
        work: Workload,
        sink: Sink | None = None,
        *,
        demands: dict[str, Demand] | None = None,
        pool_capacities: dict[str, int] | None = None,
    ):
        self.cap = validate(config, work)
        self.cfg, self.work, self.sink = config, work, sink
        self.window = work.window
        self.sim = Simulation(
            config.simulation,
            seed=config.seed,
            window=self.window,
            max_events=work.max_events,
            on_retire=self.retired,
            demands=demands,
            pool_capacities=pool_capacities,
        )
        self.clock = self.sim.kernel
        nodes = {n.node_id: n for n in config.workflow.nodes}
        order = TopologicalSorter(
            {k: v.depends_on for k, v in nodes.items()}
        ).static_order()
        self.nodes = tuple(nodes[k] for k in order)
        self.service_nodes = {n.node_id for n in self.nodes if n.service}
        self.active: dict[str, Instance] = {}
        self.logical = Occupancy(self.cap)
        self.waiters: dict[str, tuple[Instance, Call]] = {}
        self.slots = 0
        self.count: Counter[str] = Counter()
        self.workflow_latency: Counter[int] = Counter()
        self.service_latency: dict[str, Counter[int]] = {
            s.service_id: Counter() for s in config.simulation.services
        }
        self.arrival_rng = random_stream(config.seed, "workload", "arrivals")

    @property
    def now(self) -> int:
        return self.clock.now_ns

    def emit(
        self, channel: str, event: str, w: Instance | None = None, **fields: Any
    ) -> None:
        if self.sink:
            row = dict(
                schema_version="1.0",
                provenance="simulated",
                event=event,
                timestamp_ns=self.now,
                **fields,
            )
            if w:
                row.update(workflow_id=w.id, agent_id=w.agent)
            self.sink(channel, row)

    def retired(self, r: Request) -> None:
        if r.state == BackendState.COMPLETED and r.outcome is not None:
            self.count["late_backend_completions"] += 1
        if r.request_id.startswith("bg/"):
            self.count["background_retired"] += 1
        elif r.submitted_ns is not None:
            self.count["backend_calls"] += 1
        if r.state == BackendState.INCOMPLETE and r.outcome in (
            Outcome.CANCELLED,
            Outcome.TIMED_OUT,
        ):
            self.count["abandoned_backends_at_cutoff"] += 1
        self.emit(
            "backend",
            "retired",
            attempt_id=r.request_id,
            service_id=r.service_id,
            submitted_ns=r.submitted_ns,
            started_ns=r.started_ns,
            backend_end_ns=r.backend_end_ns,
            queue_wait_ns=r.wait_ns,
            execution_ns=r.service_ns,
            state=r.state,
            backend_failed=r.backend_failed,
            prior_client_outcome=r.outcome,
        )

    def arrival_time(self, index: int) -> int:
        assert self.work.arrival_rate
        rate = Fraction(Decimal(str(self.work.arrival_rate)))
        if self.work.arrivals == "poisson":
            gap = self.arrival_rng.expovariate(1.0)
            return self.now + round(Fraction(gap) * 1_000_000_000 / rate)
        return fixed_arrival(index, rate)

    def offer(self, agent: str | None = None) -> None:
        if self.work.max_workflows and self.count["offered"] >= self.work.max_workflows:
            return
        i = self.count["offered"]
        self.count["offered"] += 1
        if agent is None:
            self.next_offer(self.arrival_time(i + 1), None)
            agent = f"a{i}"
        wid = f"w{i}"
        if len(self.active) >= self.cap:
            self.count["rejected"] += 1
            self.emit("workflows", "rejected", workflow_id=wid, agent_id=agent)
            return
        w = Instance(
            wid, agent, self.now, {n.node_id: State.PENDING for n in self.nodes}
        )
        self.active[wid] = w
        self.logical.change(self.now, self.window, workers=1)
        self.count["admitted"] += 1
        self.count[
            "warmup_admissions"
            if self.now < self.window.warmup_ns
            else "measurement_admissions"
        ] += 1
        self.emit("workflows", "admitted", w)
        if self.work.deadline_ns:
            w.timers[""] = self.clock.schedule_after(
                self.work.deadline_ns,
                EventKind.CLIENT_DEADLINE,
                partial(self.finish, w, "timed_out"),
            )
        self.advance(w)

    def initial_agent(self, index: int) -> None:
        if index + 1 < min(self.cap, self.work.max_workflows or self.cap):
            self.clock.schedule_at(
                0, EventKind.REQUEST_ARRIVAL, partial(self.initial_agent, index + 1)
            )
        self.offer(f"a{index}")

    def next_offer(self, time: int, agent: str | None) -> None:
        if time < self.window.admission_end_ns and (
            not self.work.max_workflows
            or self.count["offered"] < self.work.max_workflows
        ):
            self.clock.schedule_at(
                time, EventKind.REQUEST_ARRIVAL, partial(self.offer, agent)
            )

    def missing(self, w: Instance) -> bool:
        if w.missing is None:
            w.missing = (
                random_stream(self.cfg.seed, "workflow", w.id, "receipt").random()
                < self.work.missing_probability
            )
        return w.missing

    def advance(self, w: Instance) -> None:
        for n in self.nodes:
            if w.states[n.node_id] != State.PENDING:
                continue
            parents = [w.states[key] for key in n.depends_on]
            if any(p in (State.FAILED, State.CANCELLED) for p in parents):
                w.states[n.node_id] = State.CANCELLED
                continue
            if any(p not in (State.SUCCESS, State.SKIPPED) for p in parents):
                continue
            if (
                n.service
                and self.work.deadline_ns
                and self.now >= w.start + self.work.deadline_ns
            ):
                # The pending workflow deadline resolves the client in its phase.
                continue
            w.states[n.node_id] = State.READY
            self.emit("workflows", "ready", w, node_id=n.node_id)
            if n.branch_rule:
                take = (n.branch_rule in POSITIVE_BRANCH_RULES) == self.missing(w)
                self.emit("workflows", "branch", w, node_id=n.node_id, selected=take)
                if not take:
                    w.states[n.node_id] = State.SKIPPED
                    continue
            if n.service:
                self.count["operations"] += 1
                self.attempt(w, n, 1)
            else:
                passed = (
                    n.kind != "verify"
                    or not self.cfg.workflow.quality_checks
                    or w.evidence.matches(w.id)
                )
                w.states[n.node_id] = State.SUCCESS if passed else State.FAILED
                self.emit(
                    "workflows",
                    "resolved",
                    w,
                    node_id=n.node_id,
                    state=w.states[n.node_id],
                )
        if all(
            state in (State.SUCCESS, State.FAILED, State.SKIPPED, State.CANCELLED)
            for state in w.states.values()
        ):
            self.finish(
                w,
                ("timed_out" if w.timeout else "failed")
                if State.FAILED in w.states.values()
                else "successful",
            )

    def attempt(self, w: Instance, n: TaskSpec, number: int) -> None:
        w.timers.pop(n.node_id, None)
        w.states[n.node_id] = State.RUNNING
        call = Call(n, number, f"{w.id}/{n.node_id}/{number}", self.now)
        w.calls[n.node_id] = call
        self.count["initial_attempts" if number == 1 else "retry_attempts"] += 1
        timeout = milliseconds_to_ns(n.timeout_ms or 1000)
        self.emit(
            "requests",
            "offered",
            w,
            **self.identity(w, call),
            parent_operations=[
                f"{w.id}/{k}"
                for k in n.depends_on
                if w.states[k] == State.SUCCESS and k in self.service_nodes
            ],
        )
        self.waiters[call.id] = w, call
        call.timer = self.clock.schedule_after(
            timeout,
            EventKind.CLIENT_DEADLINE,
            partial(self.resolve, w, call, Outcome.TIMED_OUT),
        )
        self.dispatch()

    def identity(self, w: Instance, c: Call) -> dict[str, Any]:
        return {
            "operation_id": f"{w.id}/{c.node.node_id}",
            "node_id": c.node.node_id,
            "service_id": c.node.service,
            "attempt_id": c.id,
            "attempt": c.number,
        }

    def dispatch(self) -> None:
        while self.waiters and self.slots < self.cfg.simulation.limits.max_requests:
            key = next(iter(self.waiters))
            w, c = self.waiters.pop(key)
            assert c.timer and c.node.service
            remaining = milliseconds_to_ns(c.node.timeout_ms or 1000) - (
                self.now - c.offered
            )
            # A slot released in the completion phase may coincide with a waiting deadline.
            if remaining <= 0 or (
                self.work.deadline_ns and self.now >= w.start + self.work.deadline_ns
            ):
                # Leave the already scheduled client deadline in its causal phase.
                continue
            c.timer.cancel()
            self.slots += 1
            c.request = self.sim.submit(
                c.id,
                c.node.service,
                timeout_ns=remaining,
                continuation=True,
                on_outcome=partial(self.response, w, c),
            )
            self.emit("requests", "sent", w, **self.identity(w, c))

    def response(self, w: Instance, c: Call, r: Request) -> None:
        assert r.outcome
        self.slots -= 1
        if w.id in self.active:
            self.resolve(w, c, r.outcome)
        if not self.clock.termination:
            self.dispatch()

    def resolve(self, w: Instance, c: Call, outcome: Outcome) -> None:
        del w.calls[c.node.node_id]
        self.waiters.pop(c.id, None)
        self.attempt_end(w, c, outcome)
        if self.clock.termination:
            return
        n = c.node
        if outcome == Outcome.COMPLETED:
            if self.cfg.workflow.quality_checks and n.service:
                w.evidence.record(w.id, n.service, partial(self.missing, w))
            w.states[n.node_id] = State.SUCCESS
        elif (
            outcome in (Outcome.FAILED, Outcome.REJECTED, Outcome.TIMED_OUT)
            and c.number <= n.retry.max_retries
        ):
            w.states[n.node_id] = State.RETRY
            w.timers[n.node_id] = self.clock.schedule_after(
                milliseconds_to_ns(n.retry.backoff_ms),
                EventKind.RETRY_ELIGIBLE,
                partial(self.attempt, w, n, c.number + 1),
            )
            return
        else:
            w.states[n.node_id] = State.FAILED
            w.timeout |= outcome == Outcome.TIMED_OUT
        self.advance(w)

    def attempt_end(self, w: Instance, c: Call, outcome: Outcome) -> None:
        elapsed = self.now - c.offered
        self.count[f"attempt_{outcome}"] += 1
        assert c.node.service
        if outcome != Outcome.INCOMPLETE:
            self.service_latency[c.node.service][elapsed] += 1
        self.emit(
            "requests",
            "ended",
            w,
            **self.identity(w, c),
            outcome=outcome,
            latency_ns=elapsed,
        )

    def finish(self, w: Instance, status: str) -> None:
        del self.active[w.id]
        self.logical.change(self.now, self.window, workers=-1)
        for timer in w.timers.values():
            timer.cancel()
        for c in w.calls.values():
            self.waiters.pop(c.id, None)
            if c.timer:
                c.timer.cancel()
            if c.request and not self.clock.termination:
                self.sim.cancel(c.request)
            self.attempt_end(
                w,
                c,
                Outcome.INCOMPLETE if self.clock.termination else Outcome.CANCELLED,
            )
        for key, state in w.states.items():
            if state in (State.PENDING, State.READY, State.RUNNING, State.RETRY):
                w.states[key] = State.CANCELLED
        self.count[status] += 1
        elapsed = self.now - w.start
        if status != "incomplete":
            if w.start >= self.window.warmup_ns:
                self.workflow_latency[elapsed] += 1
            if self.window.warmup_ns <= self.now <= self.window.admission_end_ns:
                self.count["measurement_completions"] += 1
                self.count["measurement_successes"] += int(status == "successful")
            if self.now > self.window.admission_end_ns:
                self.count["drain_completions"] += 1
        self.emit(
            "workflows",
            "terminal",
            w,
            outcome=status,
            latency_ns=elapsed,
            censored=status == "incomplete",
            node_states=dict(w.states),
            censored_at_measurement_end=(
                self.now > self.window.admission_end_ns or status == "incomplete"
            )
            if self.now >= self.window.admission_end_ns
            else (None if status == "incomplete" else False),
        )
        if self.work.concurrency and not self.clock.termination:
            think = self.work.think_ns
            if think and self.work.exponential_think:
                think = round(
                    think
                    * random_stream(self.cfg.seed, "agent", w.agent, w.id).expovariate(
                        1
                    )
                )
            self.next_offer(self.now + max(think, int(elapsed == 0)), w.agent)

    def background(self, service: str, number: int) -> None:
        self.sim.submit(f"bg/{service}/{number}", service)
        time = fixed_arrival(
            number + 1, Fraction(Decimal(str(self.work.background_per_s[service])))
        )
        if time < self.window.admission_end_ns:
            self.clock.schedule_at(
                time,
                EventKind.REQUEST_ARRIVAL,
                partial(self.background, service, number + 1),
            )

    def run(self) -> dict[str, Any]:
        if self.work.concurrency:
            self.clock.schedule_at(
                0, EventKind.REQUEST_ARRIVAL, partial(self.initial_agent, 0)
            )
        else:
            self.next_offer(self.arrival_time(0), None)
        for service in sorted(self.work.background_per_s):
            self.clock.schedule_at(
                0, EventKind.REQUEST_ARRIVAL, partial(self.background, service, 0)
            )
        # Snapshot after processing the inclusive H tick, before later drain events.
        self.clock.run(until_ns=self.window.admission_end_ns)
        outstanding = (
            len(self.active)
            if self.now == self.window.admission_end_ns and not self.clock.termination
            else None
        )
        result = self.sim.run()
        for w in tuple(self.active.values()):
            self.finish(w, "incomplete")
        self.logical.advance(self.now, self.window)
        return self.summary(result, outstanding)

    def summary(self, result: Result, outstanding: int | None) -> dict[str, Any]:
        c = self.count
        keys = [
            "offered",
            "admitted",
            "rejected",
            "successful",
            "failed",
            "timed_out",
            "cancelled",
            "incomplete",
            "warmup_admissions",
            "measurement_admissions",
            "measurement_completions",
            "measurement_successes",
            "drain_completions",
            "operations",
            "initial_attempts",
            "retry_attempts",
            "late_backend_completions",
            "background_retired",
            "backend_calls",
            "abandoned_backends_at_cutoff",
        ]
        keys.extend(f"attempt_{outcome}" for outcome in Outcome)
        attempts = c["initial_attempts"] + c["retry_attempts"]
        services = {}
        for key, usage in result.services.items():
            counts = result.measured_by_service[key]
            services[key] = dict(
                **asdict(usage),
                utilization=usage.utilization,
                mean_queue_depth=usage.average_queue_depth,
                counts=asdict(counts),
                backend_successes=counts.backend_completed - counts.backend_failed,
                attempt_latency=latency(self.service_latency[key]),
            )
        return {
            "provenance": "simulated",
            "mode": "closed" if self.work.concurrency else "open",
            "counts": {key: c[key] for key in keys},
            "attempts": attempts,
            "termination": result.reason,
            "elapsed_ns": self.now,
            "events": result.events,
            "diagnostic": result.diagnostic,
            "measurement_ns": self.logical.measured_ns,
            "drain_ns": max(0, self.now - self.window.admission_end_ns),
            "outstanding_at_measurement_end": outstanding,
            "backend_unsubmitted": result.unsubmitted,
            "latency": latency(self.workflow_latency),
            "peak_backend_execution": self.sim.execution.peak_active,
            "peak_agents": self.logical.peak_active,
            "mean_agents": self.logical.busy_ns / self.logical.measured_ns
            if self.logical.measured_ns
            else None,
            "throughput_per_s": c["measurement_successes"]
            * 1e9
            / self.logical.measured_ns
            if self.logical.measured_ns
            else None,
            "success_rate": c["successful"] / c["admitted"] if c["admitted"] else None,
            "retry_amplification": attempts / c["initial_attempts"]
            if c["initial_attempts"]
            else None,
            "attempts_per_workflow": attempts / c["admitted"]
            if c["admitted"]
            else None,
            "backend_calls_per_workflow": c["backend_calls"] / c["admitted"]
            if c["admitted"]
            else None,
            "attempt_success_rate": c["attempt_completed"] / attempts
            if attempts
            else None,
            "backend": asdict(result.all_requests),
            "services": services,
            "pools": {
                k: dict(**asdict(v), utilization=v.utilization)
                for k, v in result.pools.items()
            },
        }
