"""Measured-local workflow driver, observable records and measurement summaries."""

import asyncio
import math
from collections import Counter
from dataclasses import asdict
from graphlib import TopologicalSorter
from pathlib import Path
from time import monotonic_ns
from typing import Literal

from .fixture_observations import NodeObservation, Observation, PublicTrace, Workflow
from .local_backend import LocalBackend
from .manifests import create_run, transition, write_record
from .randomness import derive_seed, random_stream
from .schemas import Contract, ExperimentConfig, Id, TaskSpec


def quantiles(values: list[float]) -> tuple[float | None, ...]:
    ordered = sorted(values)
    return tuple(
        ordered[math.ceil(len(ordered) * p) - 1] if ordered else None
        for p in (0.5, 0.95, 0.99)
    )


class Summary(Contract):
    run_id: Id
    start_ns: int
    stop_ns: int
    drain_end_ns: int
    offered: int
    dropped: int
    success_per_s: float
    offered_per_s: float
    achieved_per_s: float
    workflow_counts: dict[str, int]
    workflow_latency_ms: tuple[float | None, ...]
    request_counts: dict[str, int]
    error_fraction: float | None
    timeout_fraction: float | None
    rejection_fraction: float | None
    retry_amplification: float | None
    per_service_latency_ms: dict[str, tuple[float | None, ...]]
    max_client_wait_ms: float
    max_arrival_lag_ms: float
    max_loop_lag_ms: float


class Driver:
    def __init__(self, cfg: ExperimentConfig, backend: LocalBackend):
        self.cfg = cfg
        self.backend = backend
        self.slots = asyncio.Semaphore(cfg.simulation.limits.max_requests)
        self.requests: list[Observation] = []
        self.workflows: list[Workflow] = []
        self.nodes: list[NodeObservation] = []
        self.family = cfg.workflow.workflow_id
        self.rich = self.family != "invoice"
        self.positions = {n.node_id: i for i, n in enumerate(cfg.workflow.nodes)}
        self.order = (
            tuple(
                TopologicalSorter(
                    {n.node_id: n.depends_on for n in cfg.workflow.nodes}
                ).static_order()
            )
            if self.rich
            else tuple(self.positions)
        )

    async def workflow(self, index: int, agent: int) -> None:
        wid = f"{self.family}{index}"
        start = monotonic_ns()
        status: Literal["ok", "failed", "incomplete"] = "incomplete"
        jobs: dict[str, asyncio.Task[bool]] = {}
        evidence: dict[str, str] = {}
        values: dict[str, str] = {}
        skipped: set[str] = set()
        missing = random_stream(self.cfg.seed, "workflow", wid).random() < 0.5

        async def node(n: TaskSpec) -> bool:
            parents = [await jobs[d] for d in n.depends_on]
            if not all(parents):
                return False
            selected = missing if n.branch_rule == "selected" else None
            if self.rich:
                self.nodes.append(
                    NodeObservation(
                        workflow_id=wid,
                        node=n.node_id,
                        timestamp_ns=monotonic_ns(),
                        predecessors=tuple(d for d in n.depends_on if d not in skipped),
                        selected=selected,
                    )
                )
                if selected is False:
                    skipped.add(n.node_id)
                    return True
            if n.kind == "verify" and not self.rich:
                expected = (
                    "missing_receipt"
                    if values.get("docs") == "absent"
                    else "price_mismatch"
                )
                return (
                    all(d in evidence for d in n.depends_on)
                    and values.get("llm") == expected
                    and values.get("erp") != values.get("db")
                )
            if (
                not self.rich
                and n.branch_rule
                and (n.branch_rule == "missing_receipt") != missing
            ):
                return True
            if not n.service:
                return True
            predecessors = tuple(evidence[d] for d in n.depends_on if d in evidence)
            parent = next(iter(predecessors), None)
            for attempt in range(1, n.retry.max_retries + 2):
                rid = f"w{index}n{self.positions[n.node_id]}a{attempt}"
                offered = monotonic_ns()
                sent = None
                outcome: Literal[
                    "ok",
                    "failure",
                    "timeout",
                    "rejected",
                    "cancelled",
                    "connection_error",
                ] = "cancelled"
                try:
                    async with (
                        asyncio.timeout((n.timeout_ms or 1000) / 1000),
                        self.slots,
                    ):
                        sent = monotonic_ns()
                        code, body = await self.backend.call(n.service, rid)
                        source, _, value = body.partition(":")
                        if source != str(index) or (self.rich and value != n.service):
                            code = 503
                        values[n.node_id] = value
                        outcome = (
                            "ok"
                            if code == 200
                            else "rejected"
                            if code == 429
                            else "failure"
                        )
                except TimeoutError:
                    outcome = "timeout"
                except ConnectionError:
                    outcome = "connection_error"
                finally:
                    self.requests.append(
                        Observation(
                            request_id=rid,
                            parent_request_id=parent,
                            operation=n.node_id if self.rich else None,
                            predecessors=predecessors if self.rich else None,
                            workflow_id=wid,
                            agent_id=agent,
                            service_id=n.service,
                            attempt=attempt,
                            offered_ns=offered,
                            sent_ns=sent,
                            terminal_ns=monotonic_ns(),
                            outcome=outcome,
                        )
                    )
                if outcome == "ok":
                    evidence[n.node_id] = rid
                    return True
                if attempt <= n.retry.max_retries:
                    await asyncio.sleep(n.retry.backoff_ms / 1000)
            return False

        try:
            async with asyncio.TaskGroup() as group:
                for key in self.order:
                    jobs[key] = group.create_task(
                        node(self.cfg.workflow.nodes[self.positions[key]])
                    )
            status = "ok" if all(job.result() for job in jobs.values()) else "failed"
        finally:
            self.workflows.append(
                Workflow(
                    workflow_id=wid,
                    agent_id=agent,
                    start_ns=start,
                    end_ns=monotonic_ns(),
                    outcome=status,
                )
            )


class Diagnostics(Contract):
    configuration: ExperimentConfig
    visits: list[dict[str, object]]
    utilization: dict[str, float]
    concurrency: int
    arrival_rate: float | None
    workload_seed_example: int


async def measure(
    cfg: ExperimentConfig,
    root: Path,
    duration: float,
    concurrency: int,
    rate: float | None = None,
    *,
    extended_closed_loop: bool = False,
) -> Path:
    invoice = cfg.workflow.workflow_id == "invoice"
    rules = (
        (None, "missing_receipt", "price_mismatch") if invoice else (None, "selected")
    )
    if (
        (not invoice and cfg.workflow.quality_checks)
        or any(
            n.branch_rule not in rules
            or n.retry.max_retries > 5
            or (
                not invoice
                and (
                    n.kind == "delegate"
                    or (n.kind in ("llm", "tool") and not n.service)
                )
            )
            for n in cfg.workflow.nodes
        )
        or any(s.dependencies for s in cfg.simulation.services)
    ):
        raise ValueError("unsupported fixture workflow, branches or service policy")
    cap = 32 if extended_closed_loop else 10
    if extended_closed_loop and rate is not None:
        raise ValueError("extended fixture mode supports closed-loop workload only")
    if (
        not 0.05 <= duration <= 10
        or not cfg.simulation.limits.min_agents
        <= concurrency
        <= min(cap, cfg.simulation.limits.max_agents)
        or concurrency < 1
        or (rate is not None and not 0.1 <= rate <= 100)
    ):
        raise ValueError(
            f"duration 0.05–10 s, concurrency 1–{cap} within configured bounds, arrival rate 0.1–100/s"
        )
    backend = LocalBackend(
        cfg.simulation.services,
        cfg.seed,
        cfg.simulation.limits.max_requests,
        invoice=invoice,
    )
    driver = Driver(cfg, backend)
    run = create_run(root, cfg, Path.cwd())
    rid = str(run.run_id)
    directory = root / run.experiment_id / rid
    transition(directory, "running")
    offered = dropped = 0
    lag = 0.0
    loop_lag = 0.0
    try:
        async with backend.listen():
            start = monotonic_ns()
            stop = start + int(duration * 1e9)

            async def closed(agent: int) -> None:
                nonlocal offered
                while monotonic_ns() < stop:
                    offered += 1
                    await driver.workflow(offered, agent)

            async with asyncio.TaskGroup() as group:

                async def monitor() -> None:
                    nonlocal loop_lag
                    while monotonic_ns() < stop:
                        due = monotonic_ns() + 10_000_000
                        await asyncio.sleep(0.01)
                        loop_lag = max(loop_lag, (monotonic_ns() - due) / 1e6)

                group.create_task(monitor())
                tasks = []
                if rate is None:
                    tasks = [group.create_task(closed(i)) for i in range(concurrency)]
                else:
                    active: set[asyncio.Task[None]] = set()
                    while (due := start + int(offered / rate * 1e9)) < stop:
                        await asyncio.sleep(max(0, (due - monotonic_ns()) / 1e9))
                        lag = max(lag, (monotonic_ns() - due) / 1e6)
                        offered += 1
                        if len(active) >= concurrency or monotonic_ns() >= stop:
                            dropped += 1
                            continue
                        task = group.create_task(driver.workflow(offered, offered))
                        active.add(task)
                        task.add_done_callback(active.discard)
                    tasks = list(active)
                await asyncio.sleep(max(0, (stop - monotonic_ns()) / 1e9))
                if tasks:
                    _, pending = await asyncio.wait(tasks, timeout=1)
                    for task in pending:
                        task.cancel()
        end = monotonic_ns()
        trace = PublicTrace(
            run_id=rid,
            instrumentation="client_dag_v1" if driver.rich else None,
            workflow_family=driver.family if driver.rich else None,
            nodes=tuple(driver.nodes),
            requests=tuple(driver.requests),
            workflows=tuple(driver.workflows),
        )
        counts = Counter(r.outcome for r in trace.requests)
        total = len(trace.requests)
        first = sum(r.attempt == 1 for r in trace.requests)
        summary = Summary(
            run_id=rid,
            start_ns=start,
            stop_ns=stop,
            drain_end_ns=end,
            offered=offered,
            dropped=dropped,
            offered_per_s=offered / duration,
            achieved_per_s=sum(
                w.end_ns <= stop and w.outcome != "incomplete" for w in trace.workflows
            )
            / duration,
            success_per_s=sum(
                w.end_ns <= stop and w.outcome == "ok" for w in trace.workflows
            )
            / duration,
            workflow_counts=dict(Counter(w.outcome for w in trace.workflows)),
            workflow_latency_ms=quantiles(
                [
                    (w.end_ns - w.start_ns) / 1e6
                    for w in trace.workflows
                    if w.outcome != "incomplete"
                ]
            ),
            request_counts={str(k): v for k, v in counts.items()},
            error_fraction=(total - counts["ok"]) / total if total else None,
            timeout_fraction=counts["timeout"] / total if total else None,
            rejection_fraction=counts["rejected"] / total if total else None,
            retry_amplification=total / first if first else None,
            per_service_latency_ms={
                s: quantiles(
                    [
                        (r.terminal_ns - r.offered_ns) / 1e6
                        for r in trace.requests
                        if r.service_id == s
                    ]
                )
                for s in backend.pools
            },
            max_client_wait_ms=max(
                (
                    (r.sent_ns - r.offered_ns) / 1e6
                    for r in trace.requests
                    if r.sent_ns is not None
                ),
                default=0,
            ),
            max_arrival_lag_ms=lag,
            max_loop_lag_ms=loop_lag,
        )
        diag = Diagnostics(
            configuration=cfg,
            concurrency=concurrency,
            arrival_rate=rate,
            workload_seed_example=derive_seed(
                cfg.seed, "workflow", f"{driver.family}1"
            ),
            visits=[asdict(v) for p in backend.pools.values() for v in p.visits],
            utilization={
                s: sum(
                    max(0, min(stop, v.end_ns or end) - max(start, v.start_ns))
                    for v in p.visits
                    if v.start_ns
                )
                / (stop - start)
                / p.spec.worker_count
                for s, p in backend.pools.items()
            },
        )
        records: dict[str, Contract] = {
            "observations": trace,
            "diagnostics": diag,
            "summary": summary,
        }
        for name, record in records.items():
            write_record(directory / f"{name}.json", record)
        transition(
            directory,
            "completed",
            artifacts=("observations.json", "diagnostics.json", "summary.json"),
        )
    except asyncio.CancelledError:
        transition(directory, "interrupted")
        raise
    except Exception as exc:
        transition(directory, "failed", failure_code=type(exc).__name__)
        raise
    return directory
