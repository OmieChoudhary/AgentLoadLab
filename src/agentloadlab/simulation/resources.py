"""Independent FIFO routes with atomic local and optional shared acquisition."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from ..schemas import SimulationConfig
from .demand import start_spacing_ns
from .kernel import Event, EventKind, Kernel, check_ticks
from .metrics import Occupancy, Window
from .request import BackendState, Request


@dataclass(slots=True)
class _Group:
    pool: Occupancy | None = None
    routes: list[_Route] = field(default_factory=list)
    wake: tuple[int, Event] | None = None

    @property
    def available(self) -> bool:
        return self.pool is None or self.pool.active < self.pool.capacity


@dataclass(slots=True)
class _Route:
    group: _Group
    usage: Occupancy
    spacing_ns: int
    ready_ns: int = 0
    waiting: OrderedDict[str, Request] = field(default_factory=OrderedDict)

    @property
    def available(self) -> bool:
        return self.usage.active < self.usage.capacity


class Resources:
    """One FIFO per route and at most one dispatch event per contention group."""

    def __init__(
        self,
        config: SimulationConfig,
        kernel: Kernel,
        window: Window | None,
        start: Callable[[Request], None],
        pool_capacities: Mapping[str, int],
    ) -> None:
        self._kernel = kernel
        self._window = window
        self._start = start
        self._routes: dict[str, _Route] = {}
        self.services: dict[str, Occupancy] = {}
        self.pools: dict[str, Occupancy] = {}
        groups: dict[str, _Group] = {}
        for spec in config.services:
            group = _Group()
            name = spec.shared_pool
            if name is not None:
                capacity = pool_capacities.get(name, spec.worker_count)
                check_ticks(capacity, "pool capacity")
                if capacity == 0:
                    raise ValueError("pool capacity must be positive")
                if name not in groups:
                    self.pools[name] = Occupancy(capacity)
                    groups[name] = _Group(self.pools[name])
                elif self.pools[name].capacity != capacity:
                    raise ValueError(
                        f"specify capacity for heterogeneous pool {name!r}"
                    )
                group = groups[name]
            limit = spec.queue_limit
            if limit is None:
                limit = config.limits.max_requests
            usage = Occupancy(spec.worker_count, limit)
            route = _Route(group, usage, start_spacing_ns(spec.rate_limit_per_s))
            group.routes.append(route)
            self._routes[spec.service_id] = route
            self.services[spec.service_id] = usage
        if pool_capacities.keys() - groups.keys():
            raise ValueError("capacity specified for an unknown pool")

    def admit(self, request: Request) -> bool:
        route = self._routes[request.service_id]
        now = self._kernel.now_ns
        if (
            not route.waiting
            and route.available
            and route.group.available
            and now >= route.ready_ns
        ):
            self._acquire(route, request)
        elif len(route.waiting) < route.usage.queue_limit:
            route.waiting[request.request_id] = request
            route.usage.change(now, self._window, waiting=1)
            request.state = BackendState.QUEUED
            if len(route.waiting) == 1:
                self._plan(route.group)
        else:
            return False
        return True

    def _acquire(self, route: _Route, request: Request) -> None:
        now = self._kernel.now_ns
        from_queue = request.state is BackendState.QUEUED
        route.usage.change(now, self._window, workers=1, waiting=-int(from_queue))
        if route.group.pool is not None:
            route.group.pool.change(now, self._window, workers=1)
        route.ready_ns = now + route.spacing_ns
        self._start(request)

    def release(self, request: Request) -> None:
        """Remove a waiter or return both leases together, never just one."""
        route = self._routes[request.service_id]
        now = self._kernel.now_ns
        if request.state is BackendState.QUEUED:
            del route.waiting[request.request_id]
            route.usage.change(now, self._window, waiting=-1)
        elif request.state is BackendState.EXECUTING:
            route.usage.change(now, self._window, workers=-1)
            if route.group.pool is not None:
                route.group.pool.change(now, self._window, workers=-1)
        else:
            raise RuntimeError("request holds no resource")
        if self._kernel.termination is None:
            self._plan(route.group)

    def _plan(self, group: _Group) -> None:
        """Wake only when some local head can start, including rate-limited work."""
        when = None
        if group.available:
            when = min(
                (
                    max(self._kernel.now_ns, r.ready_ns)
                    for r in group.routes
                    if r.waiting and r.available
                ),
                default=None,
            )
        if group.wake is not None:
            if group.wake[0] == when:
                return
            group.wake[1].cancel()
            group.wake = None
        if when is not None:
            event = self._kernel.schedule_at(
                when, EventKind.QUEUE_DISPATCH, lambda: self._dispatch(group)
            )
            group.wake = (when, event)

    def _dispatch(self, group: _Group) -> None:
        group.wake = None
        now = self._kernel.now_ns
        while group.available:
            # Only inspect one head per eligible route. A rate-blocked route
            # cannot hold a shared permit or stall unrelated services.
            route = min(
                (
                    r
                    for r in group.routes
                    if r.waiting and r.available and r.ready_ns <= now
                ),
                key=lambda r: next(iter(r.waiting.values()))._sequence,
                default=None,
            )
            if route is None:
                break
            _, request = route.waiting.popitem(last=False)
            self._acquire(route, request)
        self._plan(group)
