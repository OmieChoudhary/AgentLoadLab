"""Small services whose durations are stated in whole virtual nanoseconds."""

import pytest

from agentloadlab.schemas import ResourceLimits, ServiceSpec, SimulationConfig
from agentloadlab.simulation import Simulation


@pytest.fixture(scope="module")
def service():
    def make(name="s", *, duration=10, workers=1, limit=8, pool=None, **options):
        return ServiceSpec(
            service_id=name,
            worker_count=workers,
            service_time_ms=duration / 1_000_000,
            queue_limit=limit,
            shared_pool=pool,
            **options,
        )

    return make


@pytest.fixture(scope="module")
def network():
    def make(*services, seed=41, **options):
        config = SimulationConfig(
            backend_id="test",
            services=services,
            limits=ResourceLimits(max_agents=32, max_requests=64),
        )
        return Simulation(config, seed=seed, **options)

    return make
