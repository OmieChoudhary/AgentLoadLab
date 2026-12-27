"""Single-threaded virtual clock and cancellable event calendar."""

from __future__ import annotations

from collections.abc import Callable
from enum import IntEnum, StrEnum
from heapq import heapify, heappop, heappush


class EventKind(IntEnum):
    """Priority within one causal round. Lower values run first."""

    SERVICE_COMPLETION = 0
    CLIENT_CANCELLATION = 1
    CLIENT_DEADLINE = 2
    QUEUE_DISPATCH = 3
    RETRY_ELIGIBLE = 4
    REQUEST_ARRIVAL = 5


class StopReason(StrEnum):
    EMPTY = "empty"
    UNTIL = "until"
    BATCH_LIMIT = "batch_limit"
    STOPPED = "stopped"
    MAX_TIME = "max_time"
    MAX_EVENTS = "max_events"
    SAME_TIME_LIMIT = "same_time_limit"
    HORIZON = "horizon"


def check_ticks(value: int, name: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")


class Event:
    """A single-use handle. Cancellation also drops references to the payload."""

    __slots__ = ("_action", "_owner")

    def __init__(self, owner: Kernel, action: Callable[[], None]) -> None:
        self._owner: Kernel | None = owner
        self._action: Callable[[], None] | None = action

    @property
    def pending(self) -> bool:
        return self._owner is not None

    def cancel(self) -> bool:
        owner = self._owner
        if owner is None:
            return False
        self._owner = None
        self._action = None
        owner._invalidate()
        return True


type TraceHook = Callable[[int, int, EventKind, int], None]


class Kernel:
    """Dispatch events in (nanosecond, causal round, phase, insertion) order."""

    def __init__(
        self,
        *,
        max_time_ns: int | None = None,
        max_events: int = 10_000_000,
        max_same_time_events: int = 100_000,
        trace: TraceHook | None = None,
    ) -> None:
        if max_time_ns is not None:
            check_ticks(max_time_ns, "max_time_ns")
        for name, value in (
            ("max_events", max_events),
            ("max_same_time_events", max_same_time_events),
        ):
            check_ticks(value, name)
            if not value:
                raise ValueError(f"{name} must be positive")
        self._max_time = max_time_ns
        self._max_events = max_events
        self._max_same_time = max_same_time_events
        if trace is not None and not callable(trace):
            raise TypeError("trace must be callable")
        self._trace = trace
        self._heap: list[tuple[int, int, EventKind, int, Event]] = []
        self._sequence = self._stale = self._processed = 0
        self._now = self._round = self._at_tick = 0
        self._phase = EventKind.SERVICE_COMPLETION
        self._running = False
        self._termination: StopReason | None = None
        self.diagnostic: str | None = None

    @property
    def now_ns(self) -> int:
        return self._now

    @property
    def processed(self) -> int:
        return self._processed

    @property
    def pending(self) -> int:
        return len(self._heap) - self._stale

    @property
    def termination(self) -> StopReason | None:
        return self._termination

    def schedule_at(
        self, time_ns: int, kind: EventKind, action: Callable[[], None]
    ) -> Event:
        check_ticks(time_ns, "time_ns")
        if time_ns < self._now:
            raise ValueError("cannot schedule in the past")
        if not isinstance(kind, EventKind) or not callable(action):
            raise TypeError("expected an EventKind and a callable")
        if self._termination is not None:
            raise RuntimeError(f"kernel terminated: {self._termination}")
        # A callback cannot re-enter an earlier phase of its own round.
        turn = self._round + (kind < self._phase) if time_ns == self._now else 0
        event = Event(self, action)
        heappush(self._heap, (time_ns, turn, kind, self._sequence, event))
        self._sequence += 1
        return event

    def schedule_after(
        self, delay_ns: int, kind: EventKind, action: Callable[[], None]
    ) -> Event:
        check_ticks(delay_ns, "delay_ns")
        return self.schedule_at(self._now + delay_ns, kind, action)

    def _invalidate(self) -> None:
        self._stale += 1
        # Bound far-future tombstones without linear work per cancellation.
        if self._stale >= 64 and self._stale * 2 >= len(self._heap):
            self._heap = [entry for entry in self._heap if entry[-1].pending]
            heapify(self._heap)
            self._stale = 0

    def _terminate(self, reason: StopReason) -> StopReason:
        self._termination = reason
        for _, _, _, _, event in self._heap:
            event._owner = event._action = None
        self._heap.clear()
        self._stale = 0
        return reason

    def stop(self) -> StopReason:
        """Terminate permanently, even when called within an event."""
        return self._termination or self._terminate(StopReason.STOPPED)

    def _advance(self, time_ns: int) -> None:
        if time_ns > self._now:
            self._now = time_ns
            self._at_tick = self._round = 0
            self._phase = EventKind.SERVICE_COMPLETION

    def step(self) -> StopReason:
        return self.run(max_events=1)

    def run(
        self, *, until_ns: int | None = None, max_events: int | None = None
    ) -> StopReason:
        """Run through an inclusive instant or pause after a batch of live events."""
        if self._running:
            raise RuntimeError("recursive event processing is not allowed")
        if until_ns is not None:
            check_ticks(until_ns, "until_ns")
            if until_ns < self._now:
                raise ValueError("cannot run into the past")
        batch_end = None
        if max_events is not None:
            check_ticks(max_events, "max_events")
            batch_end = self._processed + max_events
        self._running = True
        try:
            return self._run(until_ns, batch_end)
        except BaseException:
            self.stop()
            raise
        finally:
            self._running = False

    def _run(self, until_ns: int | None, batch_end: int | None) -> StopReason:
        while self._termination is None:
            if self._processed == batch_end:
                return StopReason.BATCH_LIMIT
            while self._heap and not self._heap[0][-1].pending:
                heappop(self._heap)
                self._stale -= 1
            next_ns = self._heap[0][0] if self._heap else None
            if until_ns is not None and (next_ns is None or next_ns > until_ns):
                if self._max_time is None or until_ns <= self._max_time:
                    self._advance(until_ns)
                    return StopReason.UNTIL
            elif next_ns is None:
                return StopReason.EMPTY
            if self._max_time is not None and (
                next_ns is None or next_ns > self._max_time
            ):
                self._advance(self._max_time)
                return self._terminate(StopReason.MAX_TIME)
            if self._processed >= self._max_events:
                return self._terminate(StopReason.MAX_EVENTS)
            if next_ns == self._now and self._at_tick >= self._max_same_time:
                self.diagnostic = (
                    f"At {self._now} ns, {self._at_tick} events processed. "
                    f"Next: {self._heap[0][2].name}. Check zero-delay callbacks "
                    "or increase max_same_time_events."
                )
                return self._terminate(StopReason.SAME_TIME_LIMIT)
            time_ns, turn, kind, sequence, event = heappop(self._heap)
            self._advance(time_ns)
            self._round, self._phase = turn, kind
            self._at_tick += 1
            self._processed += 1
            action = event._action
            event._owner = event._action = None
            assert action is not None
            if self._trace is not None:
                self._trace(time_ns, turn, kind, sequence)
            action()
        return self._termination
