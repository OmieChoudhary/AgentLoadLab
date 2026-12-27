"""Private loopback HTTP fixture with finite, independently owned service pools."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from secrets import token_hex
from time import monotonic_ns

from .randomness import random_stream
from .schemas import ServiceSpec


@dataclass
class Visit:
    request_id: str
    service: str
    arrival_ns: int = field(default_factory=monotonic_ns)
    admitted_ns: int | None = None
    queued_ns: int | None = None
    start_ns: int | None = None
    end_ns: int | None = None
    active_at_start: int = 0
    queued_at_entry: int = 0
    outcome: str = "incomplete"


class Pool:
    def __init__(self, spec: ServiceSpec, seed: int, default_queue: int):
        self.spec = spec
        self.seed = seed
        self.slots = asyncio.Semaphore(spec.worker_count)
        self.limit = default_queue if spec.queue_limit is None else spec.queue_limit
        self.visits: list[Visit] = []
        self.pending = 0
        self.active = 0
        self.next_ns = 0

    async def serve(self, request_id: str) -> int:
        v = Visit(request_id, self.spec.service_id)
        self.visits.append(v)
        if (
            self.slots.locked() and self.pending - self.active >= self.limit
        ) or v.arrival_ns < self.next_ns:
            v.outcome = "rejected"
            v.end_ns = monotonic_ns()
            return 429
        if self.spec.rate_limit_per_s:
            self.next_ns = v.arrival_ns + int(1e9 / self.spec.rate_limit_per_s)
        self.pending += 1
        v.admitted_ns = monotonic_ns()
        if self.slots.locked():
            v.queued_ns = v.admitted_ns
            v.queued_at_entry = self.pending - self.active
        try:
            async with self.slots:
                self.active += 1
                try:
                    v.start_ns = monotonic_ns()
                    v.active_at_start = self.active
                    delay = self.spec.service_time_ms / 1000
                    if self.spec.latency_distribution == "exponential":
                        delay *= random_stream(
                            self.seed, "latency", self.spec.service_id, request_id
                        ).expovariate(1)
                    await asyncio.sleep(delay)
                    failed = (
                        random_stream(
                            self.seed, "failure", self.spec.service_id, request_id
                        ).random()
                        < self.spec.failure_probability
                    )
                    v.outcome = "failure" if failed else "completed"
                    return 503 if failed else 200
                finally:
                    self.active -= 1
        except asyncio.CancelledError:
            v.outcome = "cancelled"
            raise
        finally:
            v.end_ns = monotonic_ns()
            self.pending -= 1


class LocalBackend:
    def __init__(
        self,
        services: tuple[ServiceSpec, ...],
        seed: int,
        default_queue: int,
        *,
        invoice: bool = True,
    ):
        self.invoice = invoice
        self.pools = {s.service_id: Pool(s, seed, default_queue) for s in services}
        shared: dict[str, tuple[int, asyncio.Semaphore]] = {}
        for spec in services:
            if spec.shared_pool:
                capacity, slots = shared.setdefault(
                    spec.shared_pool,
                    (spec.worker_count, self.pools[spec.service_id].slots),
                )
                if capacity != spec.worker_count:
                    raise ValueError("routes sharing a pool must agree on worker_count")
                self.pools[spec.service_id].slots = slots
        self.handlers: set[asyncio.Task[None]] = set()
        self.port = 0
        self.token = token_hex(16)

    def accept(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        task = asyncio.create_task(self.handle(r, w))
        self.handlers.add(task)
        task.add_done_callback(self.handlers.discard)

    async def handle(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        try:
            async with asyncio.timeout(1):
                headers = await r.readuntil(b"\r\n\r\n")
            method, path, version = headers.split(b"\r\n", 1)[0].decode("ascii").split()
            _, token, service, rid = path.split("/")
            if (
                method != "GET"
                or version != "HTTP/1.0"
                or token != self.token
                or service not in self.pools
                or not rid.isalnum()
            ):
                return
            status = await self.pools[service].serve(rid)
            source = rid.split("n", 1)[0].removeprefix("w")
            value = service
            if self.invoice:
                missing = (
                    random_stream(
                        self.pools[service].seed, "workflow", f"invoice{source}"
                    ).random()
                    < 0.5
                )
                value = {
                    "docs": "absent" if missing else "present",
                    "erp": "110",
                    "db": "100",
                    "llm": "missing_receipt" if missing else "price_mismatch",
                }.get(service, service)
            body = f"{source}:{value}".encode()
            w.write(
                f"HTTP/1.0 {status} Result\r\nContent-Length: {len(body)}\r\n\r\n".encode()
                + body
            )
            await w.drain()
        except (
            ValueError,
            ConnectionError,
            TimeoutError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
        ):
            pass
        finally:
            w.close()

    async def call(self, service: str, rid: str) -> tuple[int, str]:
        r, w = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            w.write(f"GET /{self.token}/{service}/{rid} HTTP/1.0\r\n\r\n".encode())
            await w.drain()
            line = await r.readline()
            if not line:
                raise ConnectionError("fixture connection closed")
            await r.readuntil(b"\r\n\r\n")
            return int(line.split()[1]), (await r.read()).decode()
        finally:
            w.close()
            await w.wait_closed()

    @asynccontextmanager
    async def listen(self) -> AsyncIterator[None]:
        server = await asyncio.start_server(self.accept, "127.0.0.1", 0, limit=2048)
        self.port = server.sockets[0].getsockname()[1]
        try:
            yield
        finally:
            server.close()
            for task in tuple(self.handlers):
                task.cancel()
            await asyncio.gather(*self.handlers, return_exceptions=True)
            await server.wait_closed()
