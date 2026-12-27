"""Request-addressed service inputs. No scheduler or global RNG state."""

from collections.abc import Callable
from decimal import Decimal
from math import isfinite

from ..randomness import random_stream
from ..schemas import ServiceSpec

type Demand = Callable[[str], int]


def milliseconds_to_ns(value: float) -> int:
    """Round a nonnegative decimal millisecond value to nearest ns, ties up."""
    if type(value) is int and value >= 0:
        return value * 1_000_000
    if type(value) is not float or not isfinite(value) or value < 0:
        raise ValueError("milliseconds must be finite and nonnegative")
    numerator, denominator = Decimal(str(value)).as_integer_ratio()
    return (2_000_000 * numerator + denominator) // (2 * denominator)


def start_spacing_ns(rate_per_s: float | None) -> int:
    """Round a minimum inter-start interval up to the next whole tick."""
    if rate_per_s is None:
        return 0
    if not isfinite(rate_per_s) or rate_per_s <= 0:
        raise ValueError("rate must be finite and positive")
    n, d = Decimal(str(rate_per_s)).as_integer_ratio()
    return (1_000_000_000 * d + n - 1) // n


def demand_model(spec: ServiceSpec, seed: int) -> Demand:
    mean = spec.service_time_ms
    if spec.latency_distribution == "constant":
        ticks = milliseconds_to_ns(mean)
        return lambda request_id: ticks
    if spec.latency_distribution != "exponential" or not isfinite(mean) or mean <= 0:
        raise ValueError("exponential demand requires a finite positive mean")

    def sample(request_id: str) -> int:
        rng = random_stream(seed, "latency", spec.service_id, request_id)
        return milliseconds_to_ns(mean * rng.expovariate(1.0))

    return sample


def failed(spec: ServiceSpec, seed: int, request_id: str) -> bool:
    p = spec.failure_probability
    if p == 0 or p == 1:
        return p == 1
    return random_stream(seed, "failure", spec.service_id, request_id).random() < p
