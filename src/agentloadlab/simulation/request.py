"""A caller-retainable record for one logical request attempt."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from .kernel import Event
from .metrics import Counts


class BackendState(StrEnum):
    CREATED = "created"
    SUBMITTED = "submitted"
    QUEUED = "queued"
    EXECUTING = "executing"
    COMPLETED = "completed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    INCOMPLETE = "incomplete"


class Outcome(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"
    INCOMPLETE = "incomplete"


@dataclass(slots=True, eq=False)
class Request:
    """Read-only to consumers. The simulation drops its reference at retirement."""

    request_id: str
    service_id: str
    offered_ns: int
    _demand_ns: int = field(repr=False)
    _notify: Callable[[Request], None] | None = field(repr=False)
    state: BackendState = BackendState.CREATED
    outcome: Outcome | None = None
    submitted_ns: int | None = None
    started_ns: int | None = None
    client_end_ns: int | None = None
    backend_end_ns: int | None = None
    backend_failed: bool | None = None
    _sequence: int = field(default=0, repr=False)
    _accounts: tuple[Counts, ...] = field(default=(), repr=False)
    _work: Event | None = field(default=None, repr=False)
    _deadline: Event | None = field(default=None, repr=False)
    _cancel: tuple[int, Event] | None = field(default=None, repr=False)

    @property
    def wait_ns(self) -> int | None:
        if self.started_ns is None or self.submitted_ns is None:
            return None
        return self.started_ns - self.submitted_ns

    @property
    def service_ns(self) -> int | None:
        if self.started_ns is None or self.backend_end_ns is None:
            return None
        return self.backend_end_ns - self.started_ns

    @property
    def end_to_end_ns(self) -> int | None:
        if self.client_end_ns is None or self.submitted_ns is None:
            return None
        return self.client_end_ns - self.submitted_ns

    def _resolve(self, outcome: Outcome, now_ns: int, censored: bool) -> None:
        if self.outcome is not None:
            raise RuntimeError("duplicate client outcome")
        self.outcome = outcome
        self.client_end_ns = now_ns
        if self._deadline is not None:
            self._deadline.cancel()
            self._deadline = None
        if self._cancel is not None:
            self._cancel[1].cancel()
            self._cancel = None
        for counts in self._accounts:
            if outcome is Outcome.COMPLETED:
                counts.completed += 1
            elif outcome is Outcome.FAILED:
                counts.failed += 1
            elif outcome is Outcome.REJECTED:
                counts.rejected += 1
            elif outcome is Outcome.TIMED_OUT:
                counts.timed_out += 1
            elif outcome is Outcome.CANCELLED:
                counts.cancelled += 1
            else:
                counts.incomplete += 1
            if censored:
                counts.clients_censored += 1
            if outcome is not Outcome.INCOMPLETE:
                counts.end_to_end.add(now_ns - self.offered_ns)
        notify, self._notify = self._notify, None
        if notify is not None:
            notify(self)
