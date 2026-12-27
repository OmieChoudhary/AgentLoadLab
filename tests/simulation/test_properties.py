"""Bounded generated scenarios checked against request histories and FIFO arithmetic."""

from collections import Counter

from hypothesis import example, given, settings
from hypothesis import strategies as st

from agentloadlab.simulation import BackendState, Outcome, StopReason, Window


@settings(max_examples=100, derandomize=True, deadline=None)
@given(
    workers=st.integers(1, 5),
    jobs=st.lists(
        st.tuples(st.integers(0, 30), st.integers(1, 12)), min_size=1, max_size=30
    ),
)
def test_fifo_against_worker_availability_recurrence(network, service, workers, jobs):
    sim = network(
        service(workers=workers, limit=len(jobs)),
        demands={"s": lambda name: jobs[int(name)][1]},
    )
    requests = [sim.submit(str(i), "s", at_ns=t) for i, (t, _) in enumerate(jobs)]
    result = sim.run()
    free = [0] * workers
    for i in sorted(range(len(jobs)), key=lambda j: jobs[j][0]):
        arrival, duration = jobs[i]
        server = free.index(min(free))
        start = max(arrival, free[server])
        free[server] = start + duration
        assert (requests[i].started_ns, requests[i].backend_end_ns) == (
            start,
            free[server],
        )
    assert result.elapsed_ns == max(free)
    assert result.services["s"].busy_ns == sum(d for _, d in jobs)
    # Empty at both ends, with every offer admitted and completed.
    usage = result.services["s"]
    assert result.measured.admitted == result.measured.completed == len(jobs)
    assert usage.busy_ns == sum(r.service_ns for r in requests)
    assert usage.queue_ns == sum(r.wait_ns for r in requests)
    assert usage.busy_ns + usage.queue_ns == sum(
        r.backend_end_ns - r.submitted_ns for r in requests
    )


def check_active(sim, requests):
    active = Counter(
        r.service_id for r in requests if r.state == BackendState.EXECUTING
    )
    queued = Counter(r.service_id for r in requests if r.state == BackendState.QUEUED)
    for route in ("a", "b", "c"):
        stats = sim.service_stats(route)
        assert 0 <= stats.active == active[route] <= stats.capacity
        assert 0 <= stats.queued == queued[route] <= stats.queue_limit
        assert stats.acquisitions - stats.releases == stats.active
    shared = sim.pool_stats("p")
    assert 0 <= shared.active == active["a"] + active["b"] <= shared.capacity
    assert shared.acquisitions - shared.releases == shared.active

    # Inspect the live ledger only in tests. Future offers and pre-offer
    # withdrawals have no submitted client or backend visit yet.
    counts = sim._all
    submitted = [r for r in requests if r.submitted_ns is not None]
    clients = Counter(r.outcome for r in submitted)
    for outcome in Outcome:
        assert getattr(counts, outcome.value) == clients[outcome]
    assert (
        counts.submitted
        == len(submitted)
        == (
            counts.completed
            + counts.failed
            + counts.rejected
            + counts.timed_out
            + counts.cancelled
            + counts.incomplete
            + clients[None]
        )
    )
    # A timed-out client may still own a queued or executing backend visit.
    outstanding = active.total() + queued.total()
    successes = sum(r.backend_failed is False for r in submitted)
    assert counts.backend_failed == sum(r.backend_failed is True for r in submitted)
    assert counts.backend_completed == successes + counts.backend_failed
    assert counts.backend_cancelled == sum(
        r.state == BackendState.CANCELLED for r in submitted
    )
    assert (
        counts.admitted
        == counts.submitted - counts.rejected
        == (successes + counts.backend_failed + counts.backend_cancelled + outstanding)
    )
    assert sim.outstanding == outstanding + sum(
        r.state == BackendState.CREATED for r in requests
    )


def check_accounts(counts, cohort, cutoff):
    assert counts.submitted == len(cohort) == counts.admitted + counts.rejected
    assert counts.submitted == (
        counts.completed
        + counts.failed
        + counts.rejected
        + counts.timed_out
        + counts.cancelled
        + counts.incomplete
    )
    assert counts.admitted == (
        counts.backend_completed + counts.backend_cancelled + counts.backend_incomplete
    )
    assert counts.backend_completed == sum(
        r.state == BackendState.COMPLETED for r in cohort
    )
    assert counts.backend_failed == sum(r.backend_failed is True for r in cohort)
    assert counts.late_completions == sum(
        r.state == BackendState.COMPLETED and r.outcome == Outcome.TIMED_OUT
        for r in cohort
    )
    assert counts.late_completions <= counts.timed_out
    assert (
        counts.started
        == counts.queue_wait.count
        == sum(r.started_ns is not None for r in cohort)
    )
    assert counts.service_time.count == counts.backend_completed
    assert counts.end_to_end.count == counts.submitted - counts.incomplete
    assert counts.clients_censored == sum(
        r.outcome == Outcome.INCOMPLETE or r.client_end_ns > cutoff for r in cohort
    )
    assert counts.backends_censored == sum(
        r.state == BackendState.INCOMPLETE
        or (r.backend_end_ns is not None and r.backend_end_ns > cutoff)
        for r in cohort
    )


def check_integrals(result, cohort, window):
    # Reconstruct areas from individual occupied intervals independently of the meters.
    end = min(window.admission_end_ns, result.elapsed_ns)

    def overlap(left, right):
        return max(0, min(end, right) - max(window.warmup_ns, left))

    for name, stats in result.services.items():
        jobs = [
            r
            for r in cohort
            if r.service_id == name and r.state != BackendState.REJECTED
        ]
        assert stats.busy_ns == sum(
            overlap(r.started_ns, r.backend_end_ns)
            for r in jobs
            if r.started_ns is not None
        )
        assert stats.queue_ns == sum(
            overlap(
                r.submitted_ns,
                r.started_ns if r.started_ns is not None else r.backend_end_ns,
            )
            for r in jobs
        )
        assert stats.busy_ns + stats.queue_ns == sum(
            overlap(r.submitted_ns, r.backend_end_ns) for r in jobs
        )
        assert stats.measured_ns == max(0, end - window.warmup_ns)
        assert (
            stats.average_queue_depth is None
            or 0 <= stats.average_queue_depth <= stats.queue_limit
        )
    assert (
        result.pools["p"].busy_ns
        == result.services["a"].busy_ns + result.services["b"].busy_ns
    )
    for usage in (*result.services.values(), *result.pools.values()):
        assert usage.utilization is None or 0 <= usage.utilization <= 1
        assert (
            usage.peak_active <= usage.capacity
            and usage.max_queue_depth <= usage.queue_limit
        )
        assert usage.acquisitions == usage.releases
        assert usage.queued == usage.active == 0


@settings(max_examples=120, derandomize=True, deadline=None)
@example(
    shape=[(1, 1)] * 3,
    pool=1,
    warmup=0,
    drain=0,
    budget=200,
    same_time=100,
    jobs=[
        ("a", 0, 10, 2, None, False),  # Timed out at 2, still holding the pool.
        ("b", 1, 5, None, 4, True),  # Withdraw from the queue at 5.
        ("b", 2, 2, None, None, False),  # Rejected while the queue is full.
        ("c", 1, 3, None, None, False),
    ],
)
@given(
    shape=st.lists(
        st.tuples(st.integers(1, 3), st.integers(0, 5)), min_size=3, max_size=3
    ),
    pool=st.integers(1, 3),
    warmup=st.integers(0, 15),
    drain=st.integers(0, 10),
    budget=st.sampled_from([3, 15, 200]),
    same_time=st.sampled_from([4, 100]),
    jobs=st.lists(
        st.tuples(
            st.sampled_from(("a", "b", "c")),
            st.integers(0, 15),
            st.integers(0, 10),
            st.one_of(st.none(), st.integers(0, 10)),
            st.one_of(st.none(), st.integers(0, 12)),
            st.booleans(),
        ),
        min_size=1,
        max_size=20,
    ),
)
def test_conservation_during_contention_and_replay(
    network, service, shape, pool, warmup, drain, budget, same_time, jobs
):
    window = Window(16, warmup, drain)
    specs = [
        service(
            name,
            workers=workers,
            limit=limit,
            pool=None if name == "c" else "p",
            rate_limit_per_s=250_000_000 if name == "a" else None,
            failure_probability=0.3,
        )
        for name, (workers, limit) in zip(("a", "b", "c"), shape, strict=True)
    ]

    def setup():
        sim = network(
            *specs,
            window=window,
            pool_capacities={"p": pool},
            max_events=budget,
            max_same_time_events=same_time,
            demands={s.service_id: lambda name: jobs[int(name)][2] for s in specs},
        )
        outcomes = {}
        requests = []

        def record(r):
            assert r.request_id not in outcomes
            outcomes[r.request_id] = (r.outcome, r.client_end_ns)

        for i, (route, at, _, timeout, cancel, abort) in enumerate(jobs):
            req = sim.submit(
                str(i),
                route,
                at_ns=at,
                timeout_ns=timeout,
                cancel_on_timeout=abort,
                on_outcome=record,
            )
            if cancel is not None:
                sim.cancel(req, at_ns=at + cancel, cancel_backend=abort)
            requests.append(req)
        return sim, requests, outcomes

    sim, requests, observed = setup()
    for _ in range(budget + 1):
        before = sim.kernel.now_ns
        reason = sim.kernel.run(until_ns=window.hard_stop_ns, max_events=1)
        assert before <= sim.kernel.now_ns <= window.hard_stop_ns
        check_active(sim, requests)
        if reason != StopReason.BATCH_LIMIT:
            break
    else:
        raise AssertionError("event budget failed to bound processing")
    result = sim.run()
    assert result.events <= budget and sim.kernel.pending == sim.outstanding == 0
    assert len(observed) == len(requests)
    for r in requests:
        assert r.outcome is not None and observed[r.request_id] == (
            r.outcome,
            r.client_end_ns,
        )
        assert r.wait_ns is None or r.wait_ns >= 0
        assert r.service_ns is None or r.service_ns >= 0
        assert r.end_to_end_ns is None or r.end_to_end_ns >= 0
    cohort = [r for r in requests if r.submitted_ns is not None]
    assert result.unsubmitted + len(cohort) == len(requests)
    check_accounts(result.all_requests, cohort, 16)
    measured = [r for r in cohort if r.submitted_ns >= warmup]
    check_accounts(result.measured, measured, 16)
    for name, counts in result.measured_by_service.items():
        check_accounts(counts, [r for r in measured if r.service_id == name], 16)
    check_integrals(result, cohort, window)
    replay, _, repeated = setup()
    assert replay.run() == result and repeated == observed
