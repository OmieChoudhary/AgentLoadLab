"""One virtual service network, independent of any workload graph."""

from collections.abc import Callable, Mapping
from dataclasses import replace

from ..schemas import SimulationConfig
from .demand import Demand, demand_model, failed
from .kernel import EventKind, Kernel, StopReason, TraceHook, check_ticks
from .metrics import Counts, Occupancy, Result, Window
from .request import BackendState, Outcome, Request
from .resources import Resources


class Simulation:
    """Schedule submissions, inspect live work, then close with run()."""

    def __init__(
        self,
        config: SimulationConfig,
        *,
        seed: int,
        window: Window | None = None,
        pool_capacities: Mapping[str, int] | None = None,
        demands: Mapping[str, Demand] | None = None,
        max_time_ns: int | None = None,
        max_events: int = 10_000_000,
        max_same_time_events: int = 100_000,
        trace: TraceHook | None = None,
        on_retire: Callable[[Request], None] | None = None,
    ) -> None:
        check_ticks(seed, "seed")
        if on_retire is not None and not callable(on_retire):
            raise TypeError("on_retire must be callable")
        self._on_retire = on_retire
        self._seed = seed
        self._window = window
        if max_time_ns is not None:
            check_ticks(max_time_ns, "max_time_ns")
        if window is not None and (
            max_time_ns is None or window.hard_stop_ns < max_time_ns
        ):
            max_time_ns = window.hard_stop_ns
        self.kernel = Kernel(
            max_time_ns=max_time_ns,
            max_events=max_events,
            max_same_time_events=max_same_time_events,
            trace=trace,
        )
        self._specs = {s.service_id: s for s in config.services}
        self._demands = {s.service_id: demand_model(s, seed) for s in config.services}
        if demands is not None:
            if demands.keys() - self._specs.keys():
                raise ValueError("demand specified for an unknown service")
            if not all(callable(model) for model in demands.values()):
                raise TypeError("demand models must be callable")
            self._demands.update(demands)
        self._resources = Resources(
            config, self.kernel, window, self._start, pool_capacities or {}
        )
        self.execution = Occupancy(sum(s.worker_count for s in config.services) or 1)
        self._live: dict[str, Request] = {}
        self._unsubmitted = 0
        self._all = Counts()
        self._measured = self._all
        cohort: tuple[Counts, ...] = (self._all,)
        if window and window.warmup_ns:
            self._measured = Counts()
            cohort = (self._all, self._measured)
        self._by_service = {name: Counts() for name in self._specs}
        self._cohorts = {
            name: (*cohort, counts) for name, counts in self._by_service.items()
        }
        self._result: Result | None = None

    @property
    def outstanding(self) -> int:
        """Pending offers plus all accepted work still owned by the backend."""
        return len(self._live)

    def service_stats(self, service_id: str) -> Occupancy:
        stats = replace(self._resources.services[service_id])
        stats.advance(self.kernel.now_ns, self._window)
        return stats

    def pool_stats(self, pool_id: str) -> Occupancy:
        stats = replace(self._resources.pools[pool_id])
        stats.advance(self.kernel.now_ns, self._window)
        return stats

    def submit(
        self,
        request_id: str,
        service_id: str,
        *,
        at_ns: int | None = None,
        timeout_ns: int | None = None,
        cancel_on_timeout: bool = False,
        continuation: bool = False,
        on_outcome: Callable[[Request], None] | None = None,
    ) -> Request:
        """Offer an attempt at an absolute time with an optional relative deadline."""
        when = self.kernel.now_ns if at_ns is None else at_ns
        check_ticks(when, "at_ns")
        if when < self.kernel.now_ns:
            raise ValueError("cannot submit in the past")
        if type(continuation) is not bool:
            raise TypeError("continuation must be boolean")
        if self._window is not None and (
            when > self._window.hard_stop_ns
            if continuation
            else when >= self._window.admission_end_ns
        ):
            raise ValueError("offer outside the admission period")
        if timeout_ns is not None:
            check_ticks(timeout_ns, "timeout_ns")
        if type(cancel_on_timeout) is not bool:
            raise TypeError("cancel_on_timeout must be boolean")
        if on_outcome is not None and not callable(on_outcome):
            raise TypeError("on_outcome must be callable")
        if (
            not isinstance(request_id, str)
            or not request_id
            or request_id in self._live
        ):
            raise ValueError("expected a nonempty, distinct live request identifier")
        if service_id not in self._specs:
            raise ValueError(f"unknown service {service_id!r}")
        duration = self._demands[service_id](request_id)
        check_ticks(duration, "sampled service duration")
        request = Request(request_id, service_id, when, duration, on_outcome)
        request._work = self.kernel.schedule_at(
            when,
            EventKind.REQUEST_ARRIVAL,
            lambda: self._arrive(request, timeout_ns, cancel_on_timeout),
        )
        self._live[request_id] = request
        return request

    def cancel(
        self,
        request: Request,
        *,
        at_ns: int | None = None,
        cancel_backend: bool = False,
    ) -> bool:
        """Schedule the earliest client withdrawal, optionally aborting backend work."""
        when = self.kernel.now_ns if at_ns is None else at_ns
        check_ticks(when, "at_ns")
        if when < self.kernel.now_ns:
            raise ValueError("cannot cancel in the past")
        if type(cancel_backend) is not bool:
            raise TypeError("cancel_backend must be boolean")
        if (
            self._live.get(request.request_id) is not request
            or request.outcome is not None
        ):
            return False
        if request._cancel is not None:
            if request._cancel[0] <= when:
                return False
            request._cancel[1].cancel()
        event = self.kernel.schedule_at(
            when,
            EventKind.CLIENT_CANCELLATION,
            lambda: self._abandon(request, Outcome.CANCELLED, cancel_backend),
        )
        request._cancel = (when, event)
        return True

    def _arrive(
        self, request: Request, timeout_ns: int | None, cancel_on_timeout: bool
    ) -> None:
        request._work = None
        request.state = BackendState.SUBMITTED
        request.submitted_ns = self.kernel.now_ns
        request._sequence = self.kernel.processed
        if self._window and self.kernel.now_ns < self._window.warmup_ns:
            request._accounts = (self._all,)
        else:
            request._accounts = self._cohorts[request.service_id]
        for counts in request._accounts:
            counts.submitted += 1
        if not self._resources.admit(request):
            self._retire(request, BackendState.REJECTED)
            request._resolve(Outcome.REJECTED, self.kernel.now_ns, False)
            return
        for counts in request._accounts:
            counts.admitted += 1
        if timeout_ns is not None:
            request._deadline = self.kernel.schedule_after(
                timeout_ns,
                EventKind.CLIENT_DEADLINE,
                lambda: self._abandon(request, Outcome.TIMED_OUT, cancel_on_timeout),
            )

    def _start(self, request: Request) -> None:
        self.execution.change(self.kernel.now_ns, self._window, workers=1)
        request.state = BackendState.EXECUTING
        request.started_ns = self.kernel.now_ns
        for counts in request._accounts:
            counts.started += 1
            counts.queue_wait.add(request.started_ns - request.offered_ns)
        request._work = self.kernel.schedule_after(
            request._demand_ns,
            EventKind.SERVICE_COMPLETION,
            lambda: self._complete(request),
        )

    def _after_measurement(self) -> bool:
        return (
            self._window is not None
            and self.kernel.now_ns > self._window.admission_end_ns
        )

    def _complete(self, request: Request) -> None:
        request.backend_failed = failed(
            self._specs[request.service_id], self._seed, request.request_id
        )
        self._retire(request, BackendState.COMPLETED)
        if request.outcome is None:
            outcome = Outcome.FAILED if request.backend_failed else Outcome.COMPLETED
            request._resolve(outcome, self.kernel.now_ns, self._after_measurement())

    def _abandon(self, request: Request, outcome: Outcome, propagate: bool) -> None:
        if propagate or request.state is BackendState.CREATED:
            self._retire(request, BackendState.CANCELLED)
        request._resolve(outcome, self.kernel.now_ns, self._after_measurement())

    def _retire(self, request: Request, state: BackendState) -> None:
        """One exit for queued, running and never-admitted attempts."""
        if request._work is not None:
            request._work.cancel()
            request._work = None
        if request.state is BackendState.CREATED:
            self._unsubmitted += 1
        elif request.state in (BackendState.QUEUED, BackendState.EXECUTING):
            if request.state is BackendState.EXECUTING:
                self.execution.change(self.kernel.now_ns, self._window, workers=-1)
            self._resources.release(request)
            request.backend_end_ns = self.kernel.now_ns
            for counts in request._accounts:
                if self._after_measurement() or state is BackendState.INCOMPLETE:
                    counts.backends_censored += 1
                if state is BackendState.COMPLETED:
                    assert request.started_ns is not None
                    counts.backend_completed += 1
                    counts.backend_failed += int(bool(request.backend_failed))
                    counts.late_completions += int(request.outcome is Outcome.TIMED_OUT)
                    counts.service_time.add(self.kernel.now_ns - request.started_ns)
                elif state is BackendState.CANCELLED:
                    counts.backend_cancelled += 1
                else:
                    counts.backend_incomplete += 1
        request.state = state
        del self._live[request.request_id]
        if self._on_retire is not None:
            self._on_retire(request)

    def run(self) -> Result:
        """Finalize once, including idle time, censoring and outstanding leases."""
        if self._result is not None:
            return self._result
        end = self._window.hard_stop_ns if self._window else None
        reason = self.kernel.run(until_ns=end)
        # A caller stepping the raw clock can reach the window's hard ceiling
        # before run(). A stricter user-supplied time guard remains MAX_TIME.
        if reason is StopReason.UNTIL or (
            reason is StopReason.MAX_TIME and self.kernel.now_ns == end
        ):
            reason = StopReason.HORIZON
        if reason is StopReason.EMPTY and self._live:
            raise RuntimeError("empty calendar with stranded requests")
        self.kernel._terminate(reason)
        for request in tuple(self._live.values()):
            self._retire(request, BackendState.INCOMPLETE)
            if request.outcome is None:
                request._resolve(Outcome.INCOMPLETE, self.kernel.now_ns, True)
        self.execution.advance(self.kernel.now_ns, self._window)
        for usage in self._resources.services.values():
            usage.advance(self.kernel.now_ns, self._window)
        for usage in self._resources.pools.values():
            usage.advance(self.kernel.now_ns, self._window)
        self._result = Result(
            reason=reason,
            elapsed_ns=self.kernel.now_ns,
            events=self.kernel.processed,
            diagnostic=self.kernel.diagnostic,
            all_requests=self._all,
            measured=self._measured,
            measured_by_service=self._by_service,
            services=self._resources.services,
            pools=self._resources.pools,
            unsubmitted=self._unsubmitted,
        )
        return self._result
