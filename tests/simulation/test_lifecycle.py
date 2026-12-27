import pytest

from agentloadlab.simulation import BackendState, EventKind, Outcome, StopReason, Window


@pytest.mark.parametrize("queued", [False, True])
@pytest.mark.parametrize("propagate", [False, True])
@pytest.mark.parametrize("timeout", [False, True])
def test_client_abandonment_and_backend_ownership(
    network, service, queued, propagate, timeout
):
    sim = network(service("a", pool="p"), service("b", pool="p"))
    outcomes = []
    if queued:
        sim.submit("blocker", "b")
    target = sim.submit(
        "target",
        "a",
        timeout_ns=3 if timeout else 100,
        cancel_on_timeout=propagate,
        on_outcome=lambda r: outcomes.append(r.outcome),
    )
    follower = sim.submit("next", "b")
    if not timeout:
        assert sim.cancel(target, at_ns=3, cancel_backend=propagate)
    sim.kernel.run(until_ns=3)
    assert target.client_end_ns == 3
    assert target.outcome == (Outcome.TIMED_OUT if timeout else Outcome.CANCELLED)
    assert not sim.cancel(target, cancel_backend=True)
    if propagate:
        assert target.state == BackendState.CANCELLED and target.backend_end_ns == 3
    else:
        assert target.state == (
            BackendState.QUEUED if queued else BackendState.EXECUTING
        )
    result = sim.run()
    if propagate:
        assert follower.started_ns == (10 if queued else 3)
        assert target.service_ns == (None if queued else 3)
    else:
        assert follower.started_ns == target.backend_end_ns == (20 if queued else 10)
        assert target.state == BackendState.COMPLETED
    assert outcomes == [target.outcome]
    assert result.measured.backend_cancelled == int(propagate)
    assert result.measured.late_completions == int(timeout and not propagate)
    assert result.measured.service_time.count == result.measured.backend_completed
    pool = result.pools["p"]
    assert pool.releases == pool.acquisitions and pool.active == 0
    assert result.elapsed_ns == follower.client_end_ns


def test_cancel_before_offer_and_stale_handles(network, service):
    sim = network(service())
    old = sim.submit("same", "s", at_ns=10)
    with pytest.raises(ValueError, match="distinct"):
        sim.submit("same", "s")
    assert sim.cancel(old, at_ns=8)
    assert not sim.cancel(old, at_ns=9)
    assert sim.cancel(old, at_ns=2)
    sim.kernel.run(until_ns=3)
    assert old.state == BackendState.CANCELLED and old.submitted_ns is None
    assert old.end_to_end_ns is None
    new = sim.submit("same", "s", timeout_ns=30)
    assert not sim.cancel(old, cancel_backend=True)
    result = sim.run()
    assert new.outcome == Outcome.COMPLETED and result.elapsed_ns == 13
    assert result.unsubmitted == 1 and result.measured.submitted == 1
    assert result.measured.cancelled == 0 and sim.run() is result


def test_no_waiting_slots_and_shared_release_on_deadline(network, service):
    sim = network(service("a", limit=0, pool="p"), service("b", limit=0, pool="p"))
    sim.submit("first", "a", timeout_ns=2, cancel_on_timeout=True)
    rejected = sim.submit("second", "b")
    next_job = sim.submit("next", "b", at_ns=2)
    result = sim.run()
    assert rejected.outcome == Outcome.REJECTED and rejected.end_to_end_ns == 0
    assert next_job.started_ns == 2
    assert result.services["b"].max_queue_depth == 0
    assert result.pools["p"].busy_ns == 12


def test_zero_duration_rounds_and_zero_deadlines(network, service):
    sim = network(service(duration=0))
    first = sim.submit("a", "s", timeout_ns=0)
    waiting = sim.submit("b", "s", timeout_ns=0)
    result = sim.run()
    assert first.outcome == Outcome.COMPLETED and first.service_ns == 0
    assert waiting.outcome == Outcome.TIMED_OUT and waiting.backend_end_ns == 0
    assert result.elapsed_ns == 0 and result.measured.late_completions == 1
    usage = result.services["s"]
    assert usage.releases == usage.acquisitions == 2
    assert usage.utilization is usage.average_queue_depth is None


def test_rate_blocked_head_does_not_reserve_shared_worker(network, service):
    a = service("a", workers=2, pool="p", duration=2, rate_limit_per_s=100_000_000)
    b = service("b", pool="p", duration=3)
    with pytest.raises(ValueError, match="heterogeneous"):
        network(a, b)
    sim = network(a, b, pool_capacities={"p": 1})
    jobs = [sim.submit(str(i), route) for i, route in enumerate(("a", "a", "b", "b"))]
    result = sim.run()
    assert [j.started_ns for j in jobs] == [0, 10, 2, 5]
    assert result.services["a"].queue_ns == 10
    assert result.services["a"].utilization == 4 / 24
    assert result.pools["p"].utilization == 10 / 12


def test_cancel_last_rate_limited_waiter_invalidates_wakeup(network, service):
    sim = network(service(workers=2, rate_limit_per_s=3))
    sim.submit("a", "s")
    sim.submit("b", "s", timeout_ns=15, cancel_on_timeout=True)
    assert sim.run().elapsed_ns == 15


def test_warmup_drain_and_partial_multiworker_occupancy(network, service):
    sim = network(
        service(duration=8, workers=2), window=Window(10, warmup_ns=3, drain_ns=5)
    )
    sim.submit("warm", "s")
    drained = sim.submit("drain", "s", at_ns=4)
    incomplete = sim.submit("censored", "s", at_ns=6)
    with pytest.raises(ValueError, match="admission"):
        sim.submit("closed", "s", at_ns=10)
    result = sim.run()
    usage = result.services["s"]
    assert result.elapsed_ns == 15 and usage.measured_ns == 7
    # Busy on [3,8), [4,10), [8,10). The last offer waits on [6,8).
    assert usage.busy_ns == 13 and usage.utilization == 13 / 14
    assert usage.queue_ns == 2 and usage.average_queue_depth == 2 / 7
    assert drained.client_end_ns == 12 and incomplete.client_end_ns == 15
    assert result.all_requests.submitted == 3 and result.measured.submitted == 2
    assert result.all_requests.completed == 2 and result.measured.completed == 1
    assert result.measured.clients_censored == result.measured.backends_censored == 2
    assert result.measured.incomplete == 1 and result.measured.service_time.count == 1
    assert result.measured.end_to_end.mean_ns == 8


def test_stepping_through_horizon_matches_uninterrupted_run(network, service):
    def simulate(step):
        sim = network(service(), window=Window(5, drain_ns=2))
        sim.submit("a", "s")
        if step:
            assert sim.kernel.step() == StopReason.BATCH_LIMIT
            sim.kernel.step()
        return sim.run()

    expected = simulate(False)
    assert expected.reason == StopReason.HORIZON
    assert simulate(True) == expected


def test_idle_and_empty_measurement_windows(network, service):
    idle = network(service(), window=Window(10, warmup_ns=3, drain_ns=5)).run()
    assert idle.elapsed_ns == 15 and idle.events == 0
    assert idle.services["s"].utilization == idle.services["s"].average_queue_depth == 0
    assert idle.measured.end_to_end.mean_ns is None
    sim = network(service(), window=Window(10, warmup_ns=10))
    sim.submit("warm", "s")
    result = sim.run()
    assert result.services["s"].utilization is None
    assert result.measured.submitted == 0 and result.all_requests.completed == 1


def test_zero_duration_feedback_stops_with_an_outstanding_lease(network, service):
    sim = network(service(duration=0, pool="p"), max_same_time_events=13)

    def repeat(request):
        if request.outcome == Outcome.COMPLETED:
            sim.submit("next", "s", on_outcome=repeat)

    sim.submit("first", "s", on_outcome=repeat)
    result = sim.run()
    assert result.reason == StopReason.SAME_TIME_LIMIT and result.elapsed_ns == 0
    assert result.measured.completed == 6 and result.measured.incomplete == 1
    assert result.pools["p"].releases == result.pools["p"].acquisitions == 7
    assert "SERVICE_COMPLETION" in result.diagnostic


def test_horizon_completion_wins_and_timeout_can_outlive_measurement(network, service):
    sim = network(service(duration=10, workers=2), window=Window(10))
    exact = sim.submit("exact", "s", timeout_ns=10)
    abandoned = sim.submit("abandoned", "s", at_ns=1, timeout_ns=2)
    result = sim.run()
    assert exact.outcome == Outcome.COMPLETED and exact.client_end_ns == 10
    assert (
        abandoned.state == BackendState.INCOMPLETE
        and abandoned.outcome == Outcome.TIMED_OUT
    )
    assert result.measured.clients_censored == result.measured.incomplete == 0
    assert result.measured.backends_censored == result.measured.backend_incomplete == 1
    assert (
        result.measured.late_completions == 0
        and result.measured.end_to_end.total_ns == 12
    )


@pytest.mark.parametrize(
    ("options", "reason", "elapsed"),
    [
        ({"max_time_ns": 4}, StopReason.MAX_TIME, 4),
        ({"max_events": 1}, StopReason.MAX_EVENTS, 0),
        ({"max_same_time_events": 1}, StopReason.SAME_TIME_LIMIT, 0),
        ({}, StopReason.STOPPED, 3),
    ],
)
def test_hard_stops_close_owned_work(network, service, options, reason, elapsed):
    sim = network(service(pool="p"), window=Window(50), **options)
    a = sim.submit("active", "s")
    b = sim.submit("second", "s")
    c = sim.submit("future", "s", at_ns=8)
    if not options:
        sim.kernel.schedule_at(3, EventKind.CLIENT_CANCELLATION, sim.kernel.stop)
    result = sim.run()
    assert result.reason == reason and result.elapsed_ns == elapsed
    assert a.outcome == b.outcome == c.outcome == Outcome.INCOMPLETE
    assert result.measured.incomplete + result.unsubmitted == 3
    assert result.pools["p"].acquisitions == result.pools["p"].releases == 1
    assert result.services["s"].busy_ns == elapsed
    assert sim.kernel.pending == sim.outstanding == 0


def test_client_callback_can_schedule_follow_up_without_releasing_lease(
    network, service
):
    sim = network(service())
    follow_ups = []
    sim.submit(
        "one",
        "s",
        timeout_ns=2,
        on_outcome=lambda r: follow_ups.append(sim.submit("two", "s")),
    )
    result = sim.run()
    assert len(follow_ups) == 1 and follow_ups[0].wait_ns == 8
    assert result.measured.completed == result.measured.late_completions == 1
