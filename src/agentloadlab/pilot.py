"""Versioned pilot design and offline accounting. The module has no runner."""

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, PositiveInt, model_validator

from .config import config_hash, load_config
from .randomness import derive_seed, random_stream
from .schemas import Contract, Id, Probability

type Phase = Literal["calibration", "reference", "audit"]
type TopologyID = Id
type Gate = Literal[
    "design", "measurement", "information", "slo", "acceptance", "operations"
]
GATES: tuple[Gate, ...] = (
    "design",
    "measurement",
    "information",
    "slo",
    "acceptance",
    "operations",
)
TOPOLOGIES: tuple[TopologyID, ...] = ("erp", "inference", "shared")
SEED_ROLES = (
    "calibration_collection",
    "calibration_group",
    "calibration_sample",
    "development",
    "simulation",
    "monte_carlo",
    "bootstrap",
    "reference",
    "scenario",
    "order",
    "negative_control",
    "audit",
)
SHA = r"^[a-f0-9]{64}$"
REVISION = r"^[a-f0-9]{40}$"


class Topology(Contract):
    identity: TopologyID
    digest: str = Field(pattern=SHA)


class Design(Contract):
    calibration_batches: int = Field(ge=3, le=5)
    reference_repetitions: int = Field(ge=3, le=5)
    operating_points: tuple[PositiveInt, ...] = Field(min_length=5, max_length=9)
    calibration_concurrency: Literal[1] = 1
    calibration_sizes: tuple[Literal[5, 10, 25], ...] = (5, 10, 25)
    fixture_cap: Literal[10, 32] = Field(
        default=10, exclude_if=lambda value: value == 10
    )

    @model_validator(mode="after")
    def supported_grid(self) -> Self:
        if list(self.operating_points) != sorted(set(self.operating_points)):
            raise ValueError("operating points must be increasing and unique")
        if (
            self.calibration_concurrency in self.operating_points
            or self.operating_points[-1] > self.fixture_cap
            or self.fixture_cap == 32
            and len(self.operating_points) > 8
        ):
            raise ValueError(
                f"reference grid must be disjoint from calibration and within fixture cap {self.fixture_cap} and grid length limit"
            )
        return self


class Measurement(Contract):
    duration_s: float = Field(ge=0.05, le=10)
    warmup_s: Literal[0] = 0
    drain_s: Literal[1] = 1
    attempt_deadline_ms: Literal[1000] = 1000
    setup_allowance_s: float = Field(gt=0, le=10)
    hard_wall_s: PositiveInt
    lag_review_ms: float = Field(gt=0, le=1000)

    @model_validator(mode="after")
    def wall_limit(self) -> Self:
        if self.hard_wall_s <= self.duration_s + self.drain_s + self.setup_allowance_s:
            raise ValueError("hard wall must exceed planned collection and overhead")
        return self


class PointSLO(Contract):
    percentile: Literal[95] = 95
    latency_ms: float = Field(gt=0)
    workflow_failure: Probability
    attempt_timeout: Probability
    admission_rejection: Probability
    min_terminals: int = Field(ge=20, le=10000)
    required_reference_repetitions: int = Field(ge=3, le=5)
    max_simulated_violation_fraction: Probability
    min_b4_repetitions: int = Field(ge=1, le=100)


class Acceptance(Contract):
    min_matched_fraction: float = Field(gt=0, le=1)
    min_relative_mae_reduction: float = Field(gt=0, le=1)
    min_reference_points_per_topology: PositiveInt
    min_topologies_with_gain: int = Field(ge=1, le=3)
    min_resolved_passes: PositiveInt
    min_resolved_failures: PositiveInt
    min_evaluable_predicted_passes: PositiveInt
    max_false_safe: Literal[0] = 0
    min_decision_coverage: float = Field(gt=0, le=1)


class Budget(Contract):
    max_reference_runs: int = Field(ge=45, le=90)
    max_predictions: int = Field(ge=1, le=3000)
    max_collection_s: int = Field(ge=1, le=900)
    max_compressed_bytes: int = Field(ge=1, le=1_000_000_000)
    fixture_bytes_per_run: PositiveInt
    prediction_bytes_per_query: PositiveInt
    report_bytes: PositiveInt
    max_events_per_realization: int = Field(ge=1, le=100_000)
    max_offers_per_realization: int = Field(ge=1, le=10_000)
    max_total_events: int = Field(ge=1, le=100_000_000)
    max_total_offers: int = Field(ge=1, le=5_000_000)


class Protocol(Contract):
    version: Id
    status: Literal["draft"]
    implementation_revision: str = Field(pattern=REVISION)
    topologies: tuple[Topology, ...]
    workflow_families: dict[Id, Id] = Field(
        default_factory=dict, exclude_if=lambda v: not v
    )
    workflow: Literal["invoice", "multiple"] = "invoice"
    workload_mode: Literal["closed_loop"] = "closed_loop"
    design: Design
    measurement: Measurement
    slo: PointSLO | None
    acceptance: Acceptance | None
    budget: Budget
    seed_root: int = Field(ge=0, lt=2**64)
    estimators: tuple[Literal["B0", "B1", "B2", "B3", "B4"], ...] = (
        "B0",
        "B1",
        "B2",
        "B3",
        "B4",
    )
    reference: Literal["B6"] = "B6"
    regimes: tuple[Literal["black"], Literal["gray"]] = ("black", "gray")
    gray_policy: Literal["controlled_declared_resources"] = (
        "controlled_declared_resources"
    )
    exclusion_rules: tuple[
        Literal["identity_mismatch"],
        Literal["unverifiable_trace"],
        Literal["broken_accounting"],
        Literal["clock_inconsistency"],
        Literal["external_interruption"],
    ] = (
        "identity_mismatch",
        "unverifiable_trace",
        "broken_accounting",
        "clock_inconsistency",
        "external_interruption",
    )
    controls: tuple[
        Literal["analytical_and_dag"],
        Literal["capacity_and_interaction"],
        Literal["hidden_capacity"],
        Literal["unsupported_inputs"],
        Literal["hypothetical_provenance"],
        Literal["censoring_and_shift"],
    ] = (
        "analytical_and_dag",
        "capacity_and_interaction",
        "hidden_capacity",
        "unsupported_inputs",
        "hypothetical_provenance",
        "censoring_and_shift",
    )
    primary_metric: Literal["successful_throughput_mae"] = "successful_throughput_mae"
    secondary_metrics: tuple[
        Literal["mean_latency_ae", "p95_latency_ae", "slo_decision"], ...
    ] = ("mean_latency_ae", "p95_latency_ae", "slo_decision")
    monte_carlo_repetitions: int = Field(ge=1, le=20)
    bootstrap_draws: Literal[0] = 0
    structural_scenarios: Literal[0] = 0
    outstanding_approvals: tuple[Gate, ...]

    @model_validator(mode="after")
    def coherent(self) -> Self:
        identities = tuple(t.identity for t in self.topologies)
        if self.outstanding_approvals != GATES:
            raise ValueError("draft must list the six approval gates")
        d = self.design
        if self.workflow_families:
            families = tuple(self.workflow_families.values())
            if (
                self.workflow != "multiple"
                or len(identities) != 4
                or set(identities) != self.workflow_families.keys()
                or sorted(families.count(f) for f in set(families)) != [2, 2]
                or self.slo is not None
                or self.acceptance is not None
                or d.fixture_cap != 32
                or d.calibration_sizes != (25,)
                or d.operating_points != (2, 4, 8, 16, 24, 32)
                or self.estimators != ("B0", "B3", "B4")
                or self.secondary_metrics != ("mean_latency_ae", "p95_latency_ae")
            ):
                raise ValueError("invalid broader-workflow numerical design")
        else:
            a, s = self.acceptance, self.slo
            points = len(d.operating_points)
            cells = 3 * points
            if (
                self.workflow != "invoice"
                or identities != TOPOLOGIES
                or a is None
                or s is None
                or self.estimators != ("B0", "B1", "B2", "B3", "B4")
                or d.calibration_sizes != (5, 10, 25)
            ):
                raise ValueError(
                    "expected registered invoice topologies and operational criteria"
                )
            if (
                a.min_reference_points_per_topology > points
                or a.min_resolved_passes + a.min_resolved_failures > cells
                or a.min_evaluable_predicted_passes > cells - a.min_resolved_failures
                or s.required_reference_repetitions != d.reference_repetitions
                or s.min_b4_repetitions > self.monte_carlo_repetitions
            ):
                raise ValueError(
                    "acceptance or SLO requirements conflict with selected design"
                )
        if len({t.digest for t in self.topologies}) != len(identities):
            raise ValueError("expected distinct configuration digests")
        c = plan(self)
        b = self.budget
        if (
            c.reference_runs > b.max_reference_runs
            or c.predictions > b.max_predictions
            or c.estimated_collection_s > b.max_collection_s
            or c.estimated_compressed_bytes > b.max_compressed_bytes
            or c.maximum_events > b.max_total_events
            or c.maximum_offers > b.max_total_offers
        ):
            raise ValueError("selected design exceeds pilot budget")
        return self


class Plan(Contract):
    calibration_groups: int
    reference_runs: int
    reference_blocks: int
    audit_runs: int
    total_fixture_runs: int
    predictions: int
    predictions_by_estimator: dict[str, int]
    stochastic_realizations: int
    replay_realizations: int
    bootstrap_executions: Literal[0] = 0
    structural_scenarios: Literal[0] = 0
    measurement_s: float
    maximum_drain_s: int
    estimated_collection_s: float
    estimated_compressed_bytes: int
    maximum_events: int
    maximum_offers: int


def plan(protocol: Protocol, design: Design | None = None) -> Plan:
    """Count requested work, including cases that may later abstain."""
    d = design or protocol.design
    b, m = protocol.budget, protocol.measurement
    groups = len(protocol.topologies) * d.calibration_batches
    points = len(d.operating_points)
    reference = len(protocol.topologies) * points * d.reference_repetitions
    audit = (reference + 9) // 10
    runs = groups + reference + audit
    sampled = groups * points * len(d.calibration_sizes) * len(protocol.regimes)
    by_method: dict[str, int] = {
        key: groups * points if key == "B0" else sampled for key in protocol.estimators
    }
    predictions = sum(by_method.values())
    if d.fixture_cap == 32:
        controlled = groups * points
        by_method = dict.fromkeys(("B0", "B3", "B4"), controlled)
        predictions = sum(by_method.values())
    if protocol.workflow_families:
        by_method["B4"] += groups * 2
        predictions += groups * 2
    replay = by_method["B3"]
    stochastic = by_method["B4"] * protocol.monte_carlo_repetitions
    virtual = stochastic + replay
    return Plan(
        calibration_groups=groups,
        reference_runs=reference,
        reference_blocks=d.reference_repetitions,
        audit_runs=audit,
        total_fixture_runs=runs,
        predictions=predictions,
        predictions_by_estimator=by_method,
        stochastic_realizations=stochastic,
        replay_realizations=replay,
        measurement_s=runs * m.duration_s,
        maximum_drain_s=runs * m.drain_s,
        estimated_collection_s=runs * (m.duration_s + m.drain_s + m.setup_allowance_s),
        estimated_compressed_bytes=runs * b.fixture_bytes_per_run
        + predictions * b.prediction_bytes_per_query
        + b.report_bytes,
        maximum_events=virtual * b.max_events_per_realization,
        maximum_offers=virtual * b.max_offers_per_realization,
    )


class RunSlot(Contract):
    phase: Phase
    topology: TopologyID
    concurrency: PositiveInt
    block: PositiveInt
    seed: int
    audit_of: Id | None = None

    @property
    def identity(self) -> str:
        return f"{self.phase}.{self.topology}.{self.concurrency}.{self.block}"


def pilot_seed(protocol: Protocol, role: str, *address: str) -> int:
    if role not in SEED_ROLES:
        raise ValueError("unknown pilot seed namespace")
    return derive_seed(
        protocol.seed_root,
        "workload",
        "generalization" if protocol.workflow_families else "pilot6d",
        protocol.version,
        role,
        *address,
    )


def schedule(protocol: Protocol) -> tuple[RunSlot, ...]:
    """Randomize the homogeneous blocks. Audits have fresh seeds."""
    d = protocol.design
    collections = []
    partitions: tuple[tuple[Phase, int, tuple[int, ...], str], ...] = (
        (
            "calibration",
            d.calibration_batches,
            (d.calibration_concurrency,),
            "calibration_collection",
        ),
        ("reference", d.reference_repetitions, d.operating_points, "reference"),
    )
    for phase, blocks, grid, role in partitions:
        for block in range(1, blocks + 1):
            block_rows = [
                RunSlot(
                    phase=phase,
                    topology=t.identity,
                    concurrency=n,
                    block=block,
                    seed=pilot_seed(protocol, role, t.identity, str(n), str(block)),
                )
                for t in protocol.topologies
                for n in grid
            ]
            order_seed = pilot_seed(protocol, "order", phase, str(block))
            random_stream(order_seed, "workload", "block").shuffle(block_rows)
            collections.extend(block_rows)
    references = [r for r in collections if r.phase == "reference"]
    audit_seed = pilot_seed(protocol, "order", "audit")
    audits = random_stream(audit_seed, "workload", "audit_sample").sample(
        references, plan(protocol).audit_runs
    )
    collections.extend(
        RunSlot(
            phase="audit",
            topology=r.topology,
            concurrency=r.concurrency,
            block=r.block,
            seed=pilot_seed(protocol, "audit", r.identity),
            audit_of=r.identity,
        )
        for r in audits
    )
    if len({r.identity for r in collections}) != len(collections) or len(
        {r.seed for r in collections}
    ) != len(collections):
        raise ValueError("overlapping pilot identities or seeds")
    return tuple(collections)


def topology_config(protocol: Protocol, directory: Path, topology: TopologyID) -> Path:
    return directory / (
        f"{topology}.json" if protocol.workflow_families else f"invoice-{topology}.json"
    )


def min_terminals(protocol: Protocol) -> int:
    return protocol.slo.min_terminals if protocol.slo else 20


def verify_topologies(protocol: Protocol, directory: Path) -> None:
    for topology in protocol.topologies:
        cfg = load_config(topology_config(protocol, directory, topology.identity))
        if (
            cfg.simulation.backend_id != topology.identity
            or config_hash(cfg) != topology.digest
        ):
            raise ValueError(f"configuration identity changed for {topology.identity}")
        if cfg.workflow.workflow_id != protocol.workflow_families.get(
            topology.identity, "invoice"
        ) or not (
            cfg.simulation.limits.min_agents <= protocol.design.calibration_concurrency
            and protocol.design.operating_points[-1]
            <= min(protocol.design.fixture_cap, cfg.simulation.limits.max_agents)
        ):
            raise ValueError("registered workflow or population conflicts with fixture")


class Freeze(Contract):
    """Administrative receipt for a future, explicitly approved execution."""

    protocol_digest: str = Field(pattern=SHA)
    implementation_revision: str = Field(pattern=REVISION)
    approval_record: Id
    benchmark_manifest_digest: str = Field(pattern=SHA)
    analysis_revision: str = Field(pattern=REVISION)
    approved: tuple[Gate, ...]


def require_frozen(protocol: Protocol, receipt: Freeze | None, configs: Path) -> None:
    if receipt is None or receipt.approved != protocol.outstanding_approvals:
        raise ValueError(
            "draft protocol requires an explicit freeze receipt and all approvals"
        )
    if (
        receipt.protocol_digest != config_hash(protocol)
        or receipt.implementation_revision != protocol.implementation_revision
    ):
        raise ValueError(
            "freeze receipt does not match protocol content or implementation"
        )
    verify_topologies(protocol, configs)
