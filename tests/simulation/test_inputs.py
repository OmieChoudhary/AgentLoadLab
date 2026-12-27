from pathlib import Path

import pytest

from agentloadlab.config import load_config
from agentloadlab.randomness import random_stream
from agentloadlab.simulation import Outcome, Simulation, Window, milliseconds_to_ns
from agentloadlab.simulation.demand import demand_model, start_spacing_ns


@pytest.mark.parametrize("path", sorted(Path("configs").glob("invoice-*.json")))
def test_pilot_resources_only(path):
    config = load_config(path)
    sim = Simulation(config.simulation, seed=config.seed)
    for s in config.simulation.services:
        for i in range(s.worker_count + 1):
            sim.submit(f"{s.service_id}-{i}", s.service_id)
    result = sim.run()
    assert result.provenance == "simulated"
    assert result.measured.completed == sum(
        s.worker_count + 1 for s in config.simulation.services
    )
    for s in config.simulation.services:
        usage = result.services[s.service_id]
        assert usage.capacity == usage.peak_active == s.worker_count
        assert usage.max_queue_depth == 1
        assert usage.queue_limit == config.simulation.limits.max_requests
        assert usage.busy_ns == (s.worker_count + 1) * milliseconds_to_ns(
            s.service_time_ms
        )


@pytest.mark.parametrize("value", [-0.1, float("nan"), float("inf"), True, "1", None])
def test_invalid_milliseconds(value):
    with pytest.raises(ValueError):
        milliseconds_to_ns(value)


def test_rounding_and_start_spacing():
    assert milliseconds_to_ns(10) == 10_000_000
    assert milliseconds_to_ns(0.00000049) == 0
    assert milliseconds_to_ns(0.0000005) == 1
    assert milliseconds_to_ns(0.0000015) == 2
    assert milliseconds_to_ns(0.1234565) == 123457
    assert start_spacing_ns(3) == 333_333_334
    assert start_spacing_ns(1e12) == 1
    assert start_spacing_ns(None) == 0


@pytest.mark.parametrize("draw", [-1, True, 2.5, float("nan"), float("inf")])
def test_invalid_custom_demand_has_no_side_effects(network, service, draw):
    sim = network(service(), demands={"s": lambda _: draw})
    with pytest.raises(ValueError, match="sampled"):
        sim.submit("bad", "s")
    assert sim.outstanding == sim.kernel.pending == 0


def test_nonfinite_exponential_sample_cannot_enter_calendar(network, service):
    # The addressed unit exponential exceeds two. Scaling it overflows a float.
    spec = service(latency_distribution="exponential").model_copy(
        update={"service_time_ms": 1e308}
    )
    sim = network(spec, seed=17)
    with pytest.raises(ValueError, match="finite"):
        sim.submit("11", "s")
    assert sim.kernel.pending == sim.outstanding == 0


def test_reject_ambiguous_propagation_and_bad_hooks(network, service):
    with pytest.raises(TypeError, match="trace"):
        network(service(), trace=True)
    with pytest.raises(TypeError, match="callable"):
        network(service(), demands={"s": 3})
    sim = network(service())
    with pytest.raises(TypeError, match="on_outcome"):
        sim.submit("bad", "s", on_outcome=1)
    with pytest.raises(TypeError, match="cancel_on_timeout"):
        sim.submit("bad", "s", timeout_ns=1, cancel_on_timeout="false")
    job = sim.submit("ok", "s")
    with pytest.raises(TypeError, match="cancel_backend"):
        sim.cancel(job, cancel_backend="false")
    assert sim.run().measured.completed == 1


def test_invalid_configuration_and_inputs(network, service):
    with pytest.raises(ValueError, match="positive mean"):
        network(service(duration=0, latency_distribution="exponential"))
    with pytest.raises(ValueError, match="capacity"):
        network(service(pool="p"), pool_capacities={"p": 0})
    with pytest.raises(ValueError, match="unknown pool"):
        network(service(), pool_capacities={"p": 2})
    with pytest.raises(ValueError, match="unknown service"):
        network(service(), demands={"typo": lambda _: 1})
    with pytest.raises(ValueError, match="seed"):
        network(service(), seed=-1)
    with pytest.raises(ValueError, match="warm-up"):
        Window(4, warmup_ns=5)
    with pytest.raises(ValueError, match="drain_ns"):
        Window(4, drain_ns=-1)
    sim = network(service())
    with pytest.raises(ValueError, match="unknown service"):
        sim.submit("typo", "other")
    with pytest.raises(ValueError, match="timeout_ns"):
        sim.submit("bad", "s", timeout_ns=float("nan"))
    assert sim.kernel.pending == sim.outstanding == 0


def test_failure_consumes_service_and_late_failure_preserves_timeout(network, service):
    sim = network(service(failure_probability=1))
    failed = sim.submit("first", "s")
    late = sim.submit("second", "s", timeout_ns=3)
    counts = sim.run().measured
    assert failed.outcome == Outcome.FAILED and failed.service_ns == 10
    assert late.outcome == Outcome.TIMED_OUT and late.backend_failed
    assert counts.failed == counts.timed_out == counts.late_completions == 1
    assert counts.backend_completed == counts.backend_failed == 2
    assert counts.completed == 0


def test_stochastic_inputs_are_addressed_per_attempt(network, service):
    spec = service(
        duration=10_000, latency_distribution="exponential", failure_probability=0.4
    )
    sample = demand_model(spec, 17)
    ids = [f"attempt-{i}" for i in range(8)]
    expected = {name: sample(name) for name in ids}
    for stream in ("workflow", "retry", "workload", "agent", "failure", "background"):
        random_stream(17, stream, "s", ids[0]).random()
    assert expected == {name: sample(name) for name in reversed(ids)}
    assert len(set(expected.values())) > 1
    assert all(type(x) is int and x >= 0 for x in expected.values())

    def run(s, order):
        sim = network(s, seed=17)
        jobs = {name: sim.submit(name, "s") for name in order}
        sim.run()
        return {
            name: (job.service_ns, job.backend_failed) for name, job in jobs.items()
        }

    inputs = run(spec, ids)
    assert inputs == run(spec, reversed(ids))
    never_fails = run(spec.model_copy(update={"failure_probability": 0.0}), ids)
    constant = run(spec.model_copy(update={"latency_distribution": "constant"}), ids)
    for name in ids:
        latency = random_stream(17, "latency", "s", name)
        failure = random_stream(17, "failure", "s", name)
        assert expected[name] == milliseconds_to_ns(
            spec.service_time_ms * latency.expovariate(1.0)
        )
        assert inputs[name][1] == (failure.random() < spec.failure_probability)
        assert inputs[name][0] == expected[name] == never_fails[name][0]
        assert inputs[name][1] == constant[name][1]
