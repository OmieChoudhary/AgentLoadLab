"""Exact occupancy integrals and separate client and backend accounts."""

from dataclasses import dataclass, field

from .kernel import StopReason, check_ticks


@dataclass(frozen=True, slots=True)
class Window:
    """Admit on [0, admission_end), measure after warm-up, then drain."""

    admission_end_ns: int
    warmup_ns: int = 0
    drain_ns: int = 0

    def __post_init__(self) -> None:
        check_ticks(self.admission_end_ns, "admission_end_ns")
        check_ticks(self.warmup_ns, "warmup_ns")
        check_ticks(self.drain_ns, "drain_ns")
        if self.warmup_ns > self.admission_end_ns:
            raise ValueError("warm-up extends beyond the admission period")

    @property
    def hard_stop_ns(self) -> int:
        return self.admission_end_ns + self.drain_ns


@dataclass(slots=True)
class Durations:
    count: int = 0
    total_ns: int = 0

    def add(self, duration_ns: int) -> None:
        if duration_ns < 0:
            raise ValueError("negative duration")
        self.count += 1
        self.total_ns += duration_ns

    @property
    def mean_ns(self) -> float | None:
        return self.total_ns / self.count if self.count else None


@dataclass(slots=True)
class Counts:
    """A submission cohort followed through drain or hard termination."""

    submitted: int = 0
    admitted: int = 0
    completed: int = 0
    failed: int = 0
    rejected: int = 0
    timed_out: int = 0
    cancelled: int = 0
    incomplete: int = 0
    started: int = 0
    backend_completed: int = 0
    backend_failed: int = 0
    backend_cancelled: int = 0
    backend_incomplete: int = 0
    late_completions: int = 0
    clients_censored: int = 0
    backends_censored: int = 0
    queue_wait: Durations = field(default_factory=Durations)
    service_time: Durations = field(default_factory=Durations)
    end_to_end: Durations = field(default_factory=Durations)


@dataclass(slots=True)
class Occupancy:
    """Worker and queue areas in worker-ns and request-ns, respectively."""

    capacity: int
    queue_limit: int = 0
    active: int = 0
    queued: int = 0
    acquisitions: int = 0
    releases: int = 0
    peak_active: int = 0
    max_queue_depth: int = 0
    measured_ns: int = 0
    busy_ns: int = 0
    queue_ns: int = 0

    @property
    def utilization(self) -> float | None:
        return (
            self.busy_ns / (self.capacity * self.measured_ns)
            if self.measured_ns
            else None
        )

    @property
    def average_queue_depth(self) -> float | None:
        return self.queue_ns / self.measured_ns if self.measured_ns else None

    def _peak(self) -> None:
        self.peak_active = max(self.peak_active, self.active)
        self.max_queue_depth = max(self.max_queue_depth, self.queued)

    def advance(self, now_ns: int, window: Window | None) -> None:
        elapsed = now_ns
        if window is not None:
            elapsed = max(0, min(now_ns, window.admission_end_ns) - window.warmup_ns)
        delta = elapsed - self.measured_ns
        if delta:
            self.busy_ns += self.active * delta
            self.queue_ns += self.queued * delta
            self.measured_ns = elapsed
            self._peak()

    def change(
        self, now_ns: int, window: Window | None, *, workers: int = 0, waiting: int = 0
    ) -> None:
        self.advance(now_ns, window)
        if not 0 <= self.active + workers <= self.capacity:
            raise RuntimeError("worker accounting invariant violated")
        if not 0 <= self.queued + waiting <= self.queue_limit:
            raise RuntimeError("queue accounting invariant violated")
        self.active += workers
        self.queued += waiting
        self.acquisitions += max(workers, 0)
        self.releases += max(-workers, 0)
        if window is None or window.warmup_ns <= now_ns < window.admission_end_ns:
            self._peak()


@dataclass(frozen=True, slots=True)
class Result:
    reason: StopReason
    elapsed_ns: int
    events: int
    diagnostic: str | None
    all_requests: Counts
    measured: Counts
    measured_by_service: dict[str, Counts]
    services: dict[str, Occupancy]
    pools: dict[str, Occupancy]
    unsubmitted: int
    provenance: str = "simulated"
