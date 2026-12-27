"""B1: bottleneck-law bounds from demands and explicitly declared capacities."""

from dataclasses import dataclass

from ..evaluation import DeclaredLimit, EstimatorInput, Prediction
from .common import predicted, unavailable
from .observations import extract


@dataclass(frozen=True, slots=True)
class Bound:
    kind: str
    identity: str
    workflows_per_s: float
    demand_s_per_workflow: float


def bounds(inp: EstimatorInput, *, holds: tuple[str, ...] = ()) -> tuple[Bound, ...]:
    obs = extract(inp)
    declarations = {d.service: d for d in inp.features.declared}
    model = inp.features.model
    specs = {s.service_id: s for s in model.services} if model else {}
    limits = {}
    demands = {}
    for item in obs.services:
        spec = specs.get(item.service)
        declared = declarations.get(item.service)
        visits = item.visits_per_workflow
        if spec and model and any(n.branch_rule for n in model.workflow.nodes):
            continue
        if visits is None or visits <= 0:
            continue
        service = spec.service_time_ms / 1000 if spec else item.response_mean_s
        if declared and declared.holding_time_ns and item.service in holds:
            service = declared.holding_time_ns / 1e9
        # Client response is a queue-inclusive proxy, never intrinsic demand.
        if service is None:
            continue
        demands[item.service] = visits * service
        workers = spec.worker_count if spec else declared.workers if declared else None
        if workers:
            limits[item.service] = Bound(
                "service", item.service, workers / (visits * service), visits * service
            )
        rate = (
            spec.rate_limit_per_s if spec else declared.rate_per_s if declared else None
        )
        if rate:
            limits[f"rate:{item.service}"] = Bound(
                "rate_limit", item.service, rate / visits, visits / rate
            )
    # Shared pool capacities can only be explicitly declared in gray-box fields.
    pools: dict[str, list[tuple[str, DeclaredLimit]]] = {}
    for member_service, d in declarations.items():
        if d.shared_pool:
            pools.setdefault(d.shared_pool, []).append((member_service, d))
    for pool, members in pools.items():
        capacities = {
            d.shared_capacity for _, d in members if d.shared_capacity is not None
        }
        if len(capacities) == 1 and all(s in demands for s, _ in members):
            capacity = next(iter(capacities))
            total = sum(demands[s] for s, _ in members)
            if capacity and total:
                limits[f"pool:{pool}"] = Bound(
                    "shared_pool", pool, capacity / total, total
                )
    return tuple(limits[k] for k in sorted(limits))


def estimate(inp: EstimatorInput, *, holds: tuple[str, ...] = ()) -> Prediction:
    obs = extract(inp)
    if (
        len(obs.services) == 0
        or obs.completed + obs.failed + obs.timed_out + obs.incomplete
        < inp.criteria.min_completed
    ):
        return unavailable(inp, "B1", "insufficient_workflow_observations")
    bs = bounds(inp, holds=holds)
    if not bs:
        return unavailable(
            inp,
            "B1",
            "capacity_not_identified",
            "non_identifiable",
            limits=tuple(obs.missing)
            + (
                "supply worker counts and intrinsic demand or explicitly accept response-time proxy",
            ),
        )
    best = min(b.workflows_per_s for b in bs)
    candidates = tuple(
        f"{b.kind}.{b.identity}"
        for b in bs
        if abs(b.workflows_per_s - best) <= max(1e-12, best * 1e-9)
    )
    return predicted(
        inp,
        "B1",
        assumptions=(
            "steady flow; declared workers are homogeneous parallel permits",
            "client response means proxy intrinsic demand where intrinsic service duration is unavailable",
        ),
        limits=("theoretical upper bound, not an SLO-safe rate",),
        throughput_per_s=best,
        candidates=candidates,
        mean_ms=obs.response_mean_s * 1000 if obs.response_mean_s is not None else None,
    )
