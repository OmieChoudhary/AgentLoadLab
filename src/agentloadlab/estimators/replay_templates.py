"""Compile immutable, case-relative B3 templates from approved observations."""

from dataclasses import dataclass

from ..evaluation import Attempt, Case, EstimatorInput, NodeEvent


@dataclass(frozen=True, slots=True)
class ReplayCall:
    attempt: Attempt
    predecessors: tuple[int, ...]
    successors: tuple[int, ...]
    # Delay after the last predecessor. For retries this is the actual backoff.
    gap_ns: int


@dataclass(frozen=True, slots=True)
class ReplayTemplate:
    source_workflow: int
    source_agent: int
    observed_ns: int
    outcome: str | None
    calls: tuple[ReplayCall, ...]
    nodes: tuple[NodeEvent, ...]
    roots: tuple[int, ...]
    tail_ns: int
    censored: bool

    @property
    def duration_s(self) -> float | None:
        return None if self.censored else self.observed_ns / 1e9

    @property
    def operations(self) -> tuple[Attempt, ...]:
        return tuple(call.attempt for call in self.calls)

    @property
    def branches(self) -> tuple[tuple[str, bool], ...]:
        return tuple(
            (n.node, n.value)
            for n in self.nodes
            if n.kind == "branch" and isinstance(n.value, bool)
        )

    @property
    def ambiguous_roots(self) -> bool:
        # A delayed parentless call could be a new root or a missing edge.
        return len({self.calls[i].gap_ns for i in self.roots}) > 1


def _relative(a: Attempt, start: int) -> Attempt:
    return a.model_copy(
        update={
            "offered_ns": a.offered_ns - start,
            "sent_ns": None if a.sent_ns is None else a.sent_ns - start,
            "end_ns": None if a.end_ns is None else a.end_ns - start,
        }
    )


def _compile(w: Case, cutoff_ns: int) -> ReplayTemplate:
    nodes = tuple(
        n.model_copy(update={"time_ns": n.time_ns - w.start_ns}) for n in w.nodes
    )
    choices: dict[str, NodeEvent] = {}
    for n in nodes:
        if n.kind == "branch":
            if n.node in choices:
                raise ValueError(
                    f"workflow {w.workflow}: duplicate decision at {n.node}"
                )
            choices[n.node] = n

    attempts = tuple(_relative(a, w.start_ns) for a in w.attempts)
    # Case validates topological order, retry numbering, time bounds and parent
    # success. No edge is inferred from timestamp order or operation names.
    latest: dict[str, int] = {}
    parents: list[tuple[int, ...]] = []
    children: list[list[int]] = [[] for _ in attempts]
    gaps: list[int] = []
    for i, a in enumerate(attempts):
        decision = choices.get(a.operation)
        if decision and (not decision.value or decision.time_ns > a.offered_ns):
            raise ValueError(
                f"workflow {w.workflow}: inconsistent branch for {a.operation}"
            )
        deps: tuple[int, ...]
        if a.number > 1:
            prior = latest[a.operation]
            if attempts[prior].outcome in ("incomplete", "cancelled"):
                raise ValueError(
                    f"workflow {w.workflow}: retry after withdrawal at {a.operation}"
                )
            if set(attempts[prior].parents) != set(a.parents):
                raise ValueError(
                    f"workflow {w.workflow}: retry changed parents of {a.operation}"
                )
            deps = (prior,)
        else:
            deps = tuple(latest[p] for p in a.parents)
        for j in deps:
            children[j].append(i)
        ready = max((attempts[j].end_ns or 0 for j in deps), default=0)
        parents.append(deps)
        gaps.append(a.offered_ns - ready)
        latest[a.operation] = i

    elapsed = (cutoff_ns if w.end_ns is None else w.end_ns) - w.start_ns
    censored = w.outcome in (None, "incomplete") or any(
        a.outcome in (None, "incomplete") for a in attempts
    )
    if (
        w.outcome == "successful"
        and not censored
        and (
            any(attempts[i].outcome != "completed" for i in latest.values())
            or any(n.kind == "resolved" and n.value == "failed" for n in nodes)
        )
    ):
        raise ValueError(f"workflow {w.workflow}: success after unresolved failure")
    return ReplayTemplate(
        source_workflow=w.workflow,
        source_agent=w.agent,
        observed_ns=elapsed,
        outcome=w.outcome,
        calls=tuple(
            ReplayCall(a, parents[i], tuple(children[i]), gaps[i])
            for i, a in enumerate(attempts)
        ),
        nodes=nodes,
        roots=tuple(i for i, deps in enumerate(parents) if not deps),
        tail_ns=elapsed - max((a.end_ns or 0 for a in attempts), default=0),
        censored=censored,
    )


def templates(inp: EstimatorInput) -> tuple[ReplayTemplate, ...]:
    """Keep failed, timed-out and right-censored cases in the source population."""
    dataset = inp.features.dataset
    return tuple(_compile(w, dataset.cutoff_ns) for w in dataset.workflows)
