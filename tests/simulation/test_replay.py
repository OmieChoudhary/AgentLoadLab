"""Canonical in-memory output, also executable in a clean interpreter."""

import ast
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from agentloadlab import simulation
from agentloadlab.schemas import ResourceLimits, ServiceSpec, SimulationConfig
from agentloadlab.simulation import Simulation, Window


def canonical(seed=41, stochastic=True):
    config = SimulationConfig(
        backend_id="replay",
        limits=ResourceLimits(max_agents=10, max_requests=12),
        services=tuple(
            ServiceSpec(
                service_id=name,
                worker_count=2,
                shared_pool="p",
                queue_limit=6,
                latency_distribution="exponential" if stochastic else "constant",
                service_time_ms=0.00001,
                failure_probability=0.4 if stochastic else 0.0,
            )
            for name in ("alpha", "beta")
        ),
    )
    events = []
    sim = Simulation(
        config,
        seed=seed,
        window=Window(32, warmup_ns=2, drain_ns=10),
        trace=lambda *event: events.append(event),
    )
    jobs = [
        sim.submit(f"id-{i}", ("alpha", "beta")[i % 2], at_ns=i // 2, timeout_ns=18)
        for i in range(24)
    ]
    sim.cancel(jobs[2], at_ns=6, cancel_backend=True)
    result = sim.run()
    records = [
        (
            r.request_id,
            r.service_id,
            r.state,
            r.outcome,
            r.submitted_ns,
            r.started_ns,
            r.client_end_ns,
            r.backend_end_ns,
            r.backend_failed,
        )
        for r in jobs
    ]
    return json.dumps(
        {"result": asdict(result), "requests": records, "events": events},
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def test_replay_and_seed_sensitivity():
    assert canonical() == canonical()
    assert canonical(41) != canonical(42)
    assert canonical(41, False) == canonical(42, False)


def test_fresh_process_replay():
    expected = canonical()
    for hash_seed in ("15", "313"):
        output = subprocess.check_output(
            [sys.executable, __file__],
            text=True,
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
        )
        assert output.strip() == expected


def test_no_fixture_or_realtime_execution_imports():
    prohibited = {
        "fixture",
        "local_backend",
        "asyncio",
        "threading",
        "time",
        "socket",
        "http",
        "urllib",
        "requests",
        "random",
    }
    for source in Path(simulation.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(source.read_text())):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names]
                if isinstance(node, ast.ImportFrom) and node.module:
                    names.append(node.module)
                for name in names:
                    assert not prohibited.intersection(name.split(".")), (source, name)


if __name__ == "__main__":
    print(canonical())
    assert not {"agentloadlab.fixture", "agentloadlab.local_backend"}.intersection(
        sys.modules
    )
