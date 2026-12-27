"""Hand-derived reference cases. All times are in ns."""

from fractions import Fraction
from itertools import pairwise

from agentloadlab.simulation import BackendState, EventKind, Outcome, StopReason, Window


def test_a_single_worker_fifo(network, service):
    sim = network(service())
    jobs = [sim.submit(str(i), "s") for i in range(3)]
    result = sim.run()
    assert [job.started_ns for job in jobs] == [0, 10, 20]
    assert [job.client_end_ns for job in jobs] == [10, 20, 30]
    assert [job.wait_ns for job in jobs] == [0, 10, 20]
    assert result.measured.queue_wait.mean_ns == 10
    assert result.measured.service_time.mean_ns == 10
    assert result.measured.end_to_end.mean_ns == 20
    assert result.services["s"].utilization == 1
    assert result.elapsed_ns == 30 and result.measured.completed == 3


def test_b_two_workers(network, service):
    sim = network(service(workers=2))
    jobs = [sim.submit(str(i), "s") for i in range(4)]
    result = sim.run()
    assert [job.client_end_ns for job in jobs] == [10, 10, 20, 20]
    assert [job.wait_ns for job in jobs] == [0, 0, 10, 10]
    assert result.measured.queue_wait.mean_ns == 5
    assert result.services["s"].utilization == 1
    assert result.services["s"].busy_ns == 40


def test_c_bounded_fifo(network, service):
    sim = network(service(limit=1))
    jobs = [sim.submit(name, "s") for name in ("z", "b", "a")]
    sim.kernel.run(until_ns=0)
    assert [job.state for job in jobs] == [
        BackendState.EXECUTING,
        BackendState.QUEUED,
        BackendState.REJECTED,
    ]
    assert jobs[2].outcome == Outcome.REJECTED and jobs[2].started_ns is None
    result = sim.run()
    assert (
        result.measured.submitted,
        result.measured.admitted,
        result.measured.rejected,
    ) == (3, 2, 1)
    assert result.services["s"].max_queue_depth == 1
    assert result.measured.queue_wait.count == 2


def test_d_timeout_does_not_return_worker(network, service):
    sim = network(service(duration=20))
    outcomes = []
    first = sim.submit(
        "a", "s", timeout_ns=5, on_outcome=lambda r: outcomes.append(r.outcome)
    )
    second = sim.submit("b", "s")
    sim.kernel.run(until_ns=5)
    assert first.outcome == Outcome.TIMED_OUT and first.client_end_ns == 5
    assert first.state == BackendState.EXECUTING
    assert sim.service_stats("s").active == 1 and sim.service_stats("s").releases == 0
    sim.kernel.run(until_ns=20)
    assert first.backend_end_ns == 20 and second.started_ns == 20
    assert sim.service_stats("s").releases == 1
    result = sim.run()
    assert outcomes == [Outcome.TIMED_OUT]
    assert first.end_to_end_ns == 5 and first.service_ns == 20
    assert result.measured.late_completions == result.measured.timed_out == 1
    assert result.measured.completed == 1 and result.measured.backend_completed == 2
    assert result.services["s"].releases == 2


def test_e_oldest_eligible_shared_head(network, service):
    sim = network(service("a", pool="p"), service("b", pool="p", duration=4))
    jobs = [sim.submit(str(i), route) for i, route in enumerate(("a", "b", "a", "b"))]
    sim.kernel.run(until_ns=9)
    assert sim.pool_stats("p").active == sim.service_stats("a").active == 1
    assert sim.service_stats("b").active == 0 and sim.service_stats("b").queued == 2
    result = sim.run()
    assert [j.wait_ns for j in jobs] == [0, 10, 14, 24]
    assert [j.backend_end_ns for j in jobs] == [10, 14, 24, 28]
    pool = result.pools["p"]
    assert pool.peak_active == 1 and pool.acquisitions == pool.releases == 4
    assert pool.utilization == 1 and pool.busy_ns == 28
    assert result.services["a"].busy_ns == 20 and result.services["b"].busy_ns == 8


def test_f_integrals_on_unequal_intervals(network, service):
    # Busy [1,10). Queue areas 1*2 + 2*2 + 1*2 on [3,5), [5,7), [7,9).
    durations = {"a": 6, "b": 2, "c": 1}
    sim = network(service(), window=Window(12), demands={"s": durations.__getitem__})
    for name, when in zip(durations, (1, 3, 5), strict=True):
        sim.submit(name, "s", at_ns=when)
    result = sim.run()
    stats = result.services["s"]
    assert stats.measured_ns == result.elapsed_ns == 12
    assert stats.busy_ns == 9 and stats.utilization == 3 / 4
    assert stats.queue_ns == 8 and stats.average_queue_depth == 2 / 3
    assert stats.max_queue_depth == 2 and result.measured.queue_wait.total_ns == 8


def test_g_censor_in_service_and_waiting(network, service):
    sim = network(service(), window=Window(7))
    first = sim.submit("a", "s", at_ns=2)
    second = sim.submit("b", "s", at_ns=3)
    result = sim.run()
    assert result.reason == StopReason.HORIZON
    assert first.state == second.state == BackendState.INCOMPLETE
    assert first.outcome == second.outcome == Outcome.INCOMPLETE
    assert first.backend_end_ns == first.client_end_ns == 7
    assert second.started_ns is None and second.wait_ns is None
    counts = result.measured
    assert counts.incomplete == counts.backend_incomplete == 2
    assert counts.clients_censored == counts.backends_censored == 2
    assert counts.service_time.mean_ns is counts.end_to_end.mean_ns is None
    stats = result.services["s"]
    assert stats.utilization == 5 / 7 and stats.average_queue_depth == 4 / 7
    assert stats.acquisitions == stats.releases == 1
    assert sim.kernel.pending == sim.outstanding == stats.active == stats.queued == 0


def test_h_completion_then_cancellation_deadline_dispatch_retry_arrival(
    network, service
):
    trace = []
    sim = network(service(limit=3), trace=lambda t, _, k, __: trace.append((t, k)))
    first = sim.submit("a", "s", timeout_ns=10)
    cancelled = sim.submit("b", "s", timeout_ns=10)
    expires = sim.submit("c", "s", timeout_ns=10, cancel_on_timeout=True)
    queued = sim.submit("d", "s")
    arrival = sim.submit("e", "s", at_ns=10)
    sim.cancel(first, at_ns=10, cancel_backend=True)
    sim.cancel(cancelled, at_ns=10, cancel_backend=True)
    sim.kernel.schedule_at(10, EventKind.RETRY_ELIGIBLE, lambda: None)
    result = sim.run()
    assert [k for t, k in trace if t == 10] == [
        EventKind.SERVICE_COMPLETION,
        EventKind.CLIENT_CANCELLATION,
        EventKind.CLIENT_DEADLINE,
        EventKind.QUEUE_DISPATCH,
        EventKind.RETRY_ELIGIBLE,
        EventKind.REQUEST_ARRIVAL,
    ]
    assert first.outcome == Outcome.COMPLETED and first.client_end_ns == 10
    assert (
        cancelled.outcome == Outcome.CANCELLED and expires.outcome == Outcome.TIMED_OUT
    )
    assert cancelled.started_ns is expires.started_ns is None
    assert queued.started_ns == 10 and arrival.started_ns == 20
    assert result.measured.backend_cancelled == 2 and result.measured.completed == 3


def test_explicit_backend_cancel_invalidates_old_completion(network, service):
    demands = {"a": 20, "b": 30}
    sim = network(service(), demands={"s": demands.__getitem__})
    outcomes = []

    def record(job):
        outcomes.append((job.request_id, job.outcome, sim.kernel.now_ns))

    a = sim.submit("a", "s", on_outcome=record)
    b = sim.submit("b", "s", at_ns=2, on_outcome=record)
    assert sim.cancel(a, at_ns=5, cancel_backend=True)
    sim.kernel.run(until_ns=4)
    assert a.started_ns == 0 and b.state == BackendState.QUEUED
    assert sim.service_stats("s").releases == 0

    for tick in (5, 20, 34):
        sim.kernel.run(until_ns=tick)
        assert a.state == BackendState.CANCELLED and a.backend_end_ns == 5
        assert b.started_ns == 5 and b.wait_ns == 3
        assert b.state == BackendState.EXECUTING and b.backend_end_ns is None
        assert outcomes == [("a", Outcome.CANCELLED, 5)]
        usage = sim.service_stats("s")
        assert (usage.acquisitions, usage.releases, usage.active) == (2, 1, 1)

    result = sim.run()
    usage = result.services["s"]
    assert outcomes == [("a", Outcome.CANCELLED, 5), ("b", Outcome.COMPLETED, 35)]
    assert b.backend_end_ns == 35 and b.service_ns == 30
    assert result.measured.backend_cancelled == result.measured.backend_completed == 1
    assert usage.peak_active == 1 and usage.acquisitions == usage.releases == 2
    assert usage.active == usage.queued == sim.outstanding == sim.kernel.pending == 0


def test_idle_time_on_both_sides_of_service(network, service):
    sim = network(service(duration=5), window=Window(20))
    job = sim.submit("a", "s", at_ns=10)
    usage = sim.run().services["s"]
    assert job.started_ns == 10 and job.backend_end_ns == job.client_end_ns == 15
    assert usage.measured_ns == 20 and usage.busy_ns == 5
    assert usage.measured_ns - usage.busy_ns == 15
    assert usage.utilization == 0.25 and usage.average_queue_depth == 0


def test_finite_window_queue_and_system_identities(network, service):
    demands = {"a": 10, "b": 5, "c": 5}
    sim = network(service(), window=Window(25), demands={"s": demands.__getitem__})
    jobs = [
        sim.submit(name, "s", at_ns=t)
        for name, t in zip(demands, (0, 2, 6), strict=True)
    ]

    # Integrate snapshots over known constant-state intervals before reading durations.
    queue_area = system_area = 0
    for left, right in pairwise((0, 2, 6, 10, 15, 20, 25)):
        sim.kernel.run(until_ns=left)
        usage = sim.service_stats("s")
        queue_area += usage.queued * (right - left)
        system_area += (usage.queued + usage.active) * (right - left)

    result = sim.run()
    usage, counts = result.services["s"], result.measured
    assert [job.backend_end_ns for job in jobs] == [10, 15, 20]
    assert [job.wait_ns for job in jobs] == [0, 8, 9]
    assert [job.end_to_end_ns for job in jobs] == [10, 13, 14]
    assert queue_area == usage.queue_ns == counts.queue_wait.total_ns == 17
    assert (
        system_area
        == usage.busy_ns + usage.queue_ns
        == counts.end_to_end.total_ns
        == 37
    )
    assert counts.completed == counts.admitted == 3 and usage.measured_ns == 25
    throughput = Fraction(counts.completed, usage.measured_ns)
    sojourn = Fraction(sum(job.end_to_end_ns for job in jobs), counts.completed)
    wait = Fraction(sum(job.wait_ns for job in jobs), counts.completed)
    assert throughput == Fraction(3, 25) and sojourn == Fraction(37, 3)
    assert counts.end_to_end.mean_ns == float(sojourn)
    assert (
        Fraction(system_area, usage.measured_ns)
        == throughput * sojourn
        == Fraction(37, 25)
    )
    assert (
        Fraction(queue_area, usage.measured_ns) == throughput * wait == Fraction(17, 25)
    )
    assert usage.average_queue_depth == 0.68
