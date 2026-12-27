"""Strict observable adapters and nested workflow-level calibration sampling."""

import re
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import NonNegativeInt, PositiveInt, TypeAdapter

from .evaluation import Attempt, Case, Dataset, NodeEvent, Origin, Size
from .fixture_observations import PublicTrace
from .randomness import random_stream
from .schemas import Contract, Id


class Event(Contract):
    schema_version: Literal["1.0"]
    run_id: Id
    provenance: Literal["simulated"]
    workflow_id: Id
    agent_id: Id
    timestamp_ns: NonNegativeInt


class Admission(Event):
    event: Literal["admitted", "rejected"]


class Ready(Event):
    event: Literal["ready"]
    node_id: Id


class Branch(Event):
    event: Literal["branch"]
    node_id: Id
    selected: bool


class Resolved(Event):
    event: Literal["resolved"]
    node_id: Id
    state: Literal["successful", "failed"]


class Terminal(Event):
    event: Literal["terminal"]
    outcome: Literal["successful", "failed", "timed_out", "incomplete", "cancelled"]
    latency_ns: NonNegativeInt
    censored: bool
    node_states: dict[Id, Literal["successful", "failed", "cancelled", "skipped"]]
    censored_at_measurement_end: bool | None


class Call(Event):
    operation_id: str
    node_id: Id
    service_id: Id
    attempt_id: str
    attempt: PositiveInt


class Offered(Call):
    event: Literal["offered"]
    parent_operations: tuple[str, ...]


class Sent(Call):
    event: Literal["sent"]


class Ended(Call):
    event: Literal["ended"]
    outcome: Literal[
        "completed", "failed", "timed_out", "rejected", "cancelled", "incomplete"
    ]
    latency_ns: NonNegativeInt


def rows[T: Event](path: Path, schema: TypeAdapter[T]) -> Iterator[T]:
    last = 0
    with path.open("rb") as stream:
        for number, line in enumerate(stream, 1):
            row = schema.validate_json(line)
            if row.timestamp_ns < last:
                raise ValueError(f"unordered observable stream at line {number}")
            last = row.timestamp_ns
            yield row


@dataclass
class RawCase:
    agent: str
    start: int
    end: int | None = None
    outcome: str | None = None
    nodes: list[NodeEvent] = field(default_factory=list)
    attempts: dict[str, Attempt] = field(default_factory=dict)


@dataclass
class Observations:
    origin: Origin
    run_id: str
    cases: dict[str, RawCase]


def simulated(workflows: Path, requests: Path) -> Observations:
    cases: dict[str, RawCase] = {}
    seen: set[str] = set()
    run_id = ""
    for e in rows(
        workflows, TypeAdapter(Admission | Ready | Branch | Resolved | Terminal)
    ):
        run_id = run_id or e.run_id
        if run_id != e.run_id:
            raise ValueError("mixed runs")
        if isinstance(e, Admission):
            if e.workflow_id in seen:
                raise ValueError("duplicate admission")
            seen.add(e.workflow_id)
            if e.event == "admitted":
                cases[e.workflow_id] = RawCase(e.agent_id, e.timestamp_ns)
            continue
        w = cases.get(e.workflow_id)
        if not w or w.agent != e.agent_id or w.end is not None:
            raise ValueError("orphan or duplicate workflow event")
        if isinstance(e, Terminal):
            if e.latency_ns != e.timestamp_ns - w.start or e.censored != (
                e.outcome == "incomplete"
            ):
                raise ValueError("inconsistent workflow terminal")
            w.end, w.outcome = e.timestamp_ns, e.outcome
        else:
            w.nodes.append(
                NodeEvent(
                    node=e.node_id,
                    time_ns=e.timestamp_ns,
                    kind=e.event,
                    value=e.selected
                    if isinstance(e, Branch)
                    else e.state
                    if isinstance(e, Resolved)
                    else None,
                )
            )
    for r in rows(requests, TypeAdapter(Offered | Sent | Ended)):
        w = cases.get(r.workflow_id)
        if (
            not w
            or r.run_id != run_id
            or w.agent != r.agent_id
            or r.operation_id != f"{r.workflow_id}/{r.node_id}"
            or r.attempt_id != f"{r.operation_id}/{r.attempt}"
        ):
            raise ValueError("inconsistent attempt identity")
        old = w.attempts.get(r.attempt_id)
        if isinstance(r, Offered):
            if old or any(
                not p.startswith(r.workflow_id + "/") for p in r.parent_operations
            ):
                raise ValueError("duplicate or unrelated attempt")
            w.attempts[r.attempt_id] = Attempt(
                operation=r.node_id,
                number=r.attempt,
                service=r.service_id,
                parents=tuple(p.split("/", 1)[1] for p in r.parent_operations),
                offered_ns=r.timestamp_ns,
                sent_ns=None,
                end_ns=None,
                outcome=None,
            )
        elif not old or old.end_ns is not None or old.service != r.service_id:
            raise ValueError("orphan, duplicate or inconsistent attempt event")
        elif isinstance(r, Sent):
            if old.sent_ns is not None:
                raise ValueError("duplicate send")
            w.attempts[r.attempt_id] = old.model_copy(
                update={"sent_ns": r.timestamp_ns}
            )
        else:
            if r.latency_ns != r.timestamp_ns - old.offered_ns:
                raise ValueError("inconsistent attempt latency")
            w.attempts[r.attempt_id] = old.model_copy(
                update={"end_ns": r.timestamp_ns, "outcome": r.outcome}
            )
    return Observations("simulated", run_id, cases)


def measured(path: Path, *, sparse: bool = False) -> Observations:
    return fixture_cases(
        PublicTrace.model_validate_json(path.read_bytes()), sparse=sparse
    )


def fixture_cases(trace: PublicTrace, *, sparse: bool = False) -> Observations:
    rich = trace.instrumentation is not None
    family = trace.workflow_family or "invoice"
    cases = {}
    for w in sorted(trace.workflows, key=lambda x: (x.start_ns, x.workflow_id)):
        if w.workflow_id in cases:
            raise ValueError("duplicate workflow")
        cases[w.workflow_id] = RawCase(
            str(w.agent_id),
            w.start_ns,
            w.end_ns,
            "successful" if w.outcome == "ok" else w.outcome,
        )
    reached: dict[tuple[str, str], tuple[int, bool | None]] = {}
    for node in trace.nodes:
        case = cases.get(node.workflow_id)
        key = (node.workflow_id, node.node)
        if (
            not case
            or case.end is None
            or not case.start <= node.timestamp_ns <= case.end
            or key in reached
            or len(set(node.predecessors)) != len(node.predecessors)
            or any(
                (parent := reached.get((node.workflow_id, dep))) is None
                or parent[1] is False
                or parent[0] > node.timestamp_ns
                for dep in node.predecessors
            )
        ):
            raise ValueError("invalid client node observation")
        reached[key] = (node.timestamp_ns, node.selected)
        if not sparse and node.selected is not None:
            case.nodes.append(
                NodeEvent(
                    node=node.node,
                    time_ns=node.timestamp_ns,
                    kind="branch",
                    value=node.selected,
                )
            )
    for r in sorted(trace.requests, key=lambda x: x.offered_ns):
        case = cases.get(r.workflow_id)
        addr = re.fullmatch(r"w(\d+)n(\d+)a(\d+)", r.request_id)
        if (
            not case
            or case.agent != str(r.agent_id)
            or not addr
            or r.workflow_id != family + addr[1]
            or int(addr[3]) != r.attempt
            or r.request_id in case.attempts
        ):
            raise ValueError("invalid fixture attempt identity")
        decision = reached.get((r.workflow_id, r.operation)) if r.operation else None
        if rich and (
            decision is None or decision[1] is False or decision[0] > r.offered_ns
        ):
            raise ValueError("attempt without active node")
        parent_ids = r.predecessors if rich and not sparse else None
        parents = []
        for parent_id in (
            parent_ids
            if parent_ids is not None
            else ((r.parent_request_id,) if r.parent_request_id else ())
        ):
            p = case.attempts.get(parent_id)
            if (
                not p
                or p.outcome != "completed"
                or p.end_ns is None
                or p.end_ns > r.offered_ns
            ):
                raise ValueError("invalid fixture parent")
            parents.append(p.operation)
        case.attempts[r.request_id] = Attempt.model_validate(
            {
                "operation": (r.operation if not sparse else None) or "n" + addr[2],
                "number": r.attempt,
                "service": r.service_id,
                "parents": tuple(parents),
                "offered_ns": r.offered_ns,
                "sent_ns": r.sent_ns,
                "end_ns": r.terminal_ns,
                "outcome": {
                    "ok": "completed",
                    "failure": "failed",
                    "timeout": "timed_out",
                }.get(r.outcome, r.outcome),
            }
        )
    return Observations("measured_local", trace.run_id, cases)


class InsufficientData(ValueError):
    def __init__(self, size: int, available: int):
        self.available = available
        super().__init__(
            f"requested {size} distinct workflows; only {available} eligible"
        )


class Selection(Contract):
    """Administrative sidecar. Never a feature field."""

    source_run: str
    sampling_seed: NonNegativeInt
    measurement_start_ns: NonNegativeInt
    measurement_end_ns: PositiveInt
    cutoff_ns: NonNegativeInt
    selected: tuple[str, ...]


def sample(
    obs: Observations, size: Size, seed: int, start: int, end: int, cutoff: int
) -> tuple[Dataset, Selection]:
    if (
        start < 0
        or end <= start
        or cutoff < start
        or seed < 0
        or size not in (5, 10, 25)
    ):
        raise ValueError("invalid sampling size, seed or window")
    eligible = []
    validated = {}
    for key, w in obs.cases.items():
        # Validate even unselected rows. Revalidate immutable updates from the adapter.
        case = Case.model_validate(
            {
                "workflow": 0,
                "agent": 0,
                "start_ns": w.start,
                "end_ns": w.end,
                "outcome": w.outcome,
                "attempts": tuple(a.model_dump() for a in w.attempts.values()),
                "nodes": tuple(w.nodes),
            }
        )
        if start <= case.start_ns < end and case.start_ns <= cutoff:
            eligible.append(key)
            validated[key] = case
    if len(eligible) < size:
        raise InsufficientData(size, len(eligible))
    random_stream(seed, "calibration", "workflow-sample-v1").shuffle(eligible)
    selection = Selection(
        source_run=obs.run_id,
        sampling_seed=seed,
        measurement_start_ns=start,
        measurement_end_ns=end,
        cutoff_ns=cutoff,
        selected=tuple(eligible[:size]),
    )
    starts = sorted(w.start for w in obs.cases.values())
    ends = sorted(w.end for w in obs.cases.values() if w.end is not None)
    agents: dict[str, int] = {}
    cases: list[Case] = []
    # Restore admission order; sampling rank is administrative metadata.
    chosen = set(selection.selected)
    for key in (k for k in validated if k in chosen):
        case = validated[key]
        agent = obs.cases[key].agent
        done = case.end_ns is not None and case.end_ns <= cutoff
        attempts = []
        for a in case.attempts:
            if a.offered_ns <= cutoff:
                attempts.append(
                    a.model_copy(
                        update={
                            "offered_ns": a.offered_ns - start,
                            "sent_ns": a.sent_ns - start
                            if a.sent_ns is not None and a.sent_ns <= cutoff
                            else None,
                            "end_ns": a.end_ns - start
                            if a.end_ns is not None and a.end_ns <= cutoff
                            else None,
                            "outcome": a.outcome
                            if a.end_ns is not None and a.end_ns <= cutoff
                            else None,
                        }
                    )
                )
        cases.append(
            Case.model_validate(
                {
                    "workflow": len(cases),
                    "agent": agents.setdefault(agent, len(agents)),
                    "trace_active_at_start": bisect_right(starts, case.start_ns)
                    - bisect_right(ends, case.start_ns),
                    "start_ns": case.start_ns - start,
                    "end_ns": case.end_ns - start
                    if done and case.end_ns is not None
                    else None,
                    "outcome": case.outcome if done else None,
                    "attempts": tuple(attempts),
                    "nodes": tuple(
                        n.model_copy(update={"time_ns": n.time_ns - start})
                        for n in case.nodes
                        if n.time_ns <= cutoff
                    ),
                }
            )
        )
    return Dataset(
        origin=obs.origin,
        size=size,
        measurement_duration_ns=end - start,
        cutoff_ns=cutoff - start,
        workflows=tuple(cases),
    ), selection
