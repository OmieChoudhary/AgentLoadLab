import pytest

from agentloadlab.simulation.kernel import EventKind as Kind
from agentloadlab.simulation.kernel import Kernel, StopReason


def test_pause_cancel_and_advance():
    clock = Kernel()
    seen = []

    def record():
        seen.append(clock.now_ns)

    late = clock.schedule_at(99, Kind.REQUEST_ARRIVAL, record)
    first = clock.schedule_after(2, Kind.REQUEST_ARRIVAL, record)
    assert clock.pending == 2
    assert clock.step() == StopReason.BATCH_LIMIT
    assert not first.cancel()
    assert late.cancel() and not late.cancel()
    assert clock.pending == 0
    assert clock.run(until_ns=7) == StopReason.UNTIL
    assert clock.now_ns == 7
    clock.schedule_after(2, Kind.REQUEST_ARRIVAL, record)
    clock.schedule_at(9, Kind.CLIENT_DEADLINE, record)
    assert clock.run(until_ns=9) == StopReason.UNTIL
    assert clock.run() == StopReason.EMPTY
    assert clock.processed == 3 and seen == [2, 9, 9]
    with pytest.raises(ValueError, match="past"):
        clock.schedule_at(8, Kind.REQUEST_ARRIVAL, record)
    with pytest.raises(ValueError, match="past"):
        clock.run(until_ns=8)


def test_causal_rounds_and_stable_phase_order():
    trace = []
    clock = Kernel(trace=lambda *entry: trace.append(entry))
    order = []

    def arrival():
        order.append("first")
        clock.schedule_after(0, Kind.SERVICE_COMPLETION, lambda: order.append("child"))
        clock.schedule_after(0, Kind.REQUEST_ARRIVAL, lambda: order.append("third"))

    clock.schedule_at(2, Kind.REQUEST_ARRIVAL, arrival)
    clock.schedule_at(2, Kind.REQUEST_ARRIVAL, lambda: order.append("second"))
    for kind in reversed(list(Kind)[:-1]):
        clock.schedule_at(2, kind, lambda k=kind: order.append(k.name))
    clock.run(max_events=6)
    # Scheduling after a pause must also respect the last dispatched phase.
    clock.schedule_at(2, Kind.CLIENT_DEADLINE, lambda: order.append("deadline"))
    clock.run()
    assert order == [
        "SERVICE_COMPLETION",
        "CLIENT_CANCELLATION",
        "CLIENT_DEADLINE",
        "QUEUE_DISPATCH",
        "RETRY_ELIGIBLE",
        "first",
        "second",
        "third",
        "child",
        "deadline",
    ]
    assert trace == sorted(trace)
    assert [turn for _, turn, _, _ in trace] == [0] * 8 + [1, 1]


@pytest.mark.parametrize("value", [-1, True, 0.5, float("nan"), float("inf"), None])
def test_invalid_ticks(value):
    kernel = Kernel()
    for schedule in (kernel.schedule_at, kernel.schedule_after):
        with pytest.raises(ValueError):
            schedule(value, Kind.CLIENT_DEADLINE, lambda: None)
    assert kernel.processed == kernel.pending == kernel.now_ns == 0


@pytest.mark.parametrize(
    "options", [{"max_events": 0}, {"max_same_time_events": -1}, {"max_time_ns": False}]
)
def test_invalid_limits(options):
    with pytest.raises(ValueError):
        Kernel(**options)


def test_zero_delay_guard_across_batches():
    kernel = Kernel(max_same_time_events=5)

    def loop():
        kernel.schedule_after(0, Kind.REQUEST_ARRIVAL, loop)

    loop()
    assert kernel.run(max_events=2) == StopReason.BATCH_LIMIT
    assert kernel.run() == kernel.termination == StopReason.SAME_TIME_LIMIT
    assert kernel.processed == 5 and kernel.pending == 0
    assert "0 ns" in kernel.diagnostic and "zero-delay" in kernel.diagnostic
    with pytest.raises(RuntimeError, match="terminated"):
        loop()


def test_virtual_time_limit_and_explicit_stop():
    clock = Kernel(max_time_ns=3)
    for t in (3, 4):
        clock.schedule_at(t, Kind.REQUEST_ARRIVAL, lambda: None)
    assert clock.run() == StopReason.MAX_TIME
    assert (clock.now_ns, clock.processed) == (3, 1)
    assert Kernel(max_time_ns=3).run(until_ns=4) == StopReason.MAX_TIME
    clock = Kernel()
    clock.schedule_after(1, Kind.REQUEST_ARRIVAL, clock.stop)
    later = clock.schedule_after(2, Kind.REQUEST_ARRIVAL, lambda: None)
    assert clock.run() == clock.run() == StopReason.STOPPED
    assert not later.pending and clock.processed == 1


def test_total_budget_across_steps_and_heap_compaction():
    kernel = Kernel(max_events=2)
    handles = [
        kernel.schedule_at(i, Kind.REQUEST_ARRIVAL, lambda: None) for i in range(500)
    ]
    for event in handles[3:]:
        assert event.cancel()
    assert kernel.pending == 3
    kernel.step()
    assert kernel.run() == StopReason.MAX_EVENTS
    assert kernel.processed == 2 and kernel.now_ns == 1
    assert not any(e.pending for e in handles)
