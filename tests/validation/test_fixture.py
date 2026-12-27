import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from hypothesis import given
from hypothesis import strategies as st

from agentloadlab.config import load_config
from agentloadlab.fixture import (
    Diagnostics,
    Driver,
    PublicTrace,
    Summary,
    measure,
    quantiles,
)
from agentloadlab.local_backend import LocalBackend, Pool
from agentloadlab.manifests import RunManifest
from agentloadlab.randomness import random_stream
from agentloadlab.schemas import ExperimentConfig, ServiceSpec

CONFIG = Path("configs/invoice-inference.json")


def test_shared_pool_and_exception_cleanup():
    async def run():
        a = ServiceSpec(
            service_id="api",
            worker_count=1,
            shared_pool="shared",
            queue_limit=0,
            service_time_ms=10000,
        )
        b = a.model_copy(update={"service_id": "erp"})
        backend = LocalBackend((a, b), 1, 2)
        with pytest.raises(RuntimeError, match="stop"):
            async with backend.listen():
                async with asyncio.timeout(1), asyncio.TaskGroup() as group:
                    task = group.create_task(backend.call("api", "w1n1"))
                    while not backend.pools["api"].active:
                        await asyncio.sleep(0)
                    assert (await backend.call("erp", "w2n1"))[0] == 429
                    task.cancel()
                raise RuntimeError("stop")
        assert not backend.handlers
        with pytest.raises(OSError):
            await asyncio.open_connection("127.0.0.1", backend.port)

    asyncio.run(run())


@given(st.lists(st.integers(0, 10), min_size=1, max_size=30))
def test_percentile_order(values):
    p, q, r = quantiles(values)
    assert min(values) <= p <= q <= r == max(values)


def test_percentile_convention():
    assert quantiles([]) == (None, None, None)
    assert quantiles([3, 2, 1, 4]) == (2, 4, 4)


def test_pool_accounting():
    async def exercise():
        p = Pool(
            ServiceSpec(
                service_id="erp", worker_count=1, queue_limit=1, service_time_ms=10000
            ),
            1,
            3,
        )
        first = asyncio.create_task(p.serve("one"))
        second = asyncio.create_task(p.serve("two"))
        await asyncio.sleep(0)
        assert (p.pending, p.active) == (2, 1)
        assert await p.serve("overflow") == 429
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert p.active == 1 and p.visits[1].queued_ns is not None
        second.cancel()
        await asyncio.gather(second, return_exceptions=True)
        assert (p.pending, p.active) == (0, 0)
        assert [v.outcome for v in p.visits] == ["cancelled", "cancelled", "rejected"]

    asyncio.run(exercise())


@pytest.mark.parametrize("path", sorted(CONFIG.parent.glob("invoice-*.json")))
def test_measured_artifacts(tmp_path, path):
    cfg = load_config(path)
    directory = asyncio.run(measure(cfg, tmp_path, 0.12, 2))

    def read(name, cls):
        return cls.model_validate_json((directory / name).read_bytes())

    trace = read("observations.json", PublicTrace)
    summary = read("summary.json", Summary)
    diag = read("diagnostics.json", Diagnostics)
    assert read("manifest.json", RunManifest).status == "completed"
    assert (
        sum(summary.workflow_counts.values()) == summary.offered == len(trace.workflows)
    )
    assert summary.workflow_counts["ok"] >= 1 and summary.retry_amplification == 1
    assert len({r.request_id for r in trace.requests}) == len(trace.requests)
    assert (
        sum(summary.request_counts.values()) == len(trace.requests) == len(diag.visits)
    )
    for row in trace.requests:
        assert not {
            "queue_limit",
            "worker_count",
            "queued_at_entry",
            "active_at_start",
            "configuration",
            "failure_probability",
            "utilization",
        }.intersection(row.model_dump())
    for w in trace.workflows:
        rows = [r for r in trace.requests if r.workflow_id == w.workflow_id]
        missing = random_stream(cfg.seed, "workflow", w.workflow_id).random() < 0.5
        assert sum(r.service_id == "api" for r in rows) == 1 + missing
        siblings = [r for r in rows if r.service_id in {"erp", "crm", "docs"}]
        assert max(r.offered_ns for r in siblings) < min(
            r.terminal_ns for r in siblings
        )
    assert all(
        v["active_at_start"]
        <= next(
            s.worker_count
            for s in cfg.simulation.services
            if s.service_id == v["service"]
        )
        for v in diag.visits
    )


def test_timeout_backend_ownership():
    async def exercise():
        backend = LocalBackend(
            (ServiceSpec(service_id="erp", worker_count=1, service_time_ms=10000),),
            1,
            1,
        )
        async with backend.listen():
            task = asyncio.create_task(backend.call("erp", "w1n1"))
            async with asyncio.timeout(1):
                while not backend.pools["erp"].active:
                    await asyncio.sleep(0)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            assert backend.pools["erp"].active == 1
        assert not backend.handlers and backend.pools["erp"].pending == 0

    asyncio.run(exercise())


def test_retry_and_propagation(tmp_path):
    data = load_config(CONFIG).model_dump()
    for s in data["simulation"]["services"]:
        if s["service_id"] == "erp":
            s["failure_probability"] = 1.0
    cfg = ExperimentConfig.model_validate(data)
    directory = asyncio.run(measure(cfg, tmp_path, 0.1, 1, 1.0))
    trace = PublicTrace.model_validate_json(
        (directory / "observations.json").read_bytes()
    )
    assert [r.attempt for r in trace.requests if r.service_id == "erp"] == [1, 2, 3]
    assert all(r.service_id != "llm" for r in trace.requests)
    assert [w.outcome for w in trace.workflows] == ["failed"]
    summary = Summary.model_validate_json((directory / "summary.json").read_bytes())
    assert summary.retry_amplification == len(trace.requests) / (
        len(trace.requests) - 2
    )


def test_client_timeout_and_cancellation():
    async def exercise():
        cfg = load_config(CONFIG)
        data = cfg.model_dump()
        data["workflow"]["nodes"][0]["timeout_ms"] = 1.0
        cfg = ExperimentConfig.model_validate(data)
        backend = LocalBackend(cfg.simulation.services, 1, 1)
        driver = Driver(cfg, backend)
        started = asyncio.Event()

        async def stall(*args):
            started.set()
            await asyncio.Future()

        with patch.object(backend, "call", AsyncMock(side_effect=stall)):
            await driver.workflow(1, 1)
            assert driver.requests[0].outcome == "timeout"
            started.clear()
            task = asyncio.create_task(driver.workflow(2, 1))
            await started.wait()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            assert driver.workflows[-1].outcome == "incomplete"

    asyncio.run(exercise())
