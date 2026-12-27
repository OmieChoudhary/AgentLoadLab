"""Bounded local 4C.1 sanity check. Timing wraps the simulator externally."""

import platform
from time import perf_counter, process_time

from agentloadlab.schemas import ResourceLimits, ServiceSpec, SimulationConfig
from agentloadlab.simulation import Simulation, StopReason, milliseconds_to_ns


def measure(requests: int) -> None:
    burst, workers = 32, 8
    if requests <= 0 or requests % workers:
        raise ValueError("expected a positive number of full worker waves")
    routes = ("a", "b")
    config = SimulationConfig(
        backend_id="sanity",
        limits=ResourceLimits(max_agents=32, max_requests=32),
        services=tuple(
            ServiceSpec(
                service_id=route,
                worker_count=workers,
                shared_pool="p",
                queue_limit=16,
                service_time_ms=1.0,
            )
            for route in routes
        ),
    )
    sim = Simulation(config, seed=41, max_events=100_000, max_same_time_events=100)
    interval_ns = milliseconds_to_ns(4)
    timeout_ns = milliseconds_to_ns(6)
    cpu_start = process_time()
    start = perf_counter()
    for i in range(requests):
        sim.submit(
            str(i), routes[i % 2], at_ns=i // burst * interval_ns, timeout_ns=timeout_ns
        )
    result = sim.run()
    elapsed = perf_counter() - start
    cpu_seconds = process_time() - cpu_start

    # The last burst can be shorter. Only its first wave starts without dispatch.
    waves = requests // workers
    bursts = (requests + burst - 1) // burst
    wait_ms = sum(i % (burst // workers) for i in range(waves))
    assert result.reason == StopReason.EMPTY
    assert result.measured.completed == requests
    assert result.elapsed_ns == waves * milliseconds_to_ns(1)
    assert result.events == requests * 2 + waves - bursts
    assert result.pools["p"].utilization == 1
    assert result.measured.queue_wait.mean_ns == milliseconds_to_ns(wait_ms) / waves
    assert sim.outstanding == sim.kernel.pending == 0
    print(
        f"{result.measured.completed:,} simulated requests, {result.events:,} events, "
        f"{result.elapsed_ns:,} virtual ns, {elapsed:.6f} wall s, {cpu_seconds:.6f} CPU s, "
        f"{result.events / elapsed:,.0f} events/s including scheduling"
    )


def main() -> None:
    print(f"Python {platform.python_version()} on {platform.platform()}")
    for requests in (1_000, 10_000, 32_768):
        measure(requests)


if __name__ == "__main__":
    main()
