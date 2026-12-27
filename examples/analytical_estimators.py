"""Small reproducible analytical comparison, not an empirical evaluation."""

from agentloadlab.estimators import run
from agentloadlab.evaluation import (
    Attempt,
    Case,
    Criteria,
    Dataset,
    EstimatorInput,
    Features,
    Load,
)
from agentloadlab.schemas import SLODefinition

criteria = Criteria(
    slo=SLODefinition(latency_limit_ms=250, error_rate_limit=0.01, quality_floor=0.95),
    violation_probability=0.05,
    timeout_limit=0.01,
    admission_rejection_limit=0.01,
    min_window_ns=1,
    min_completed=1,
    min_repetitions=1,
    max_backlog_growth_per_s=None,
)
cases = tuple(
    Case(
        workflow=i,
        agent=i,
        start_ns=i * 10_000_000,
        end_ns=i * 20_000_000,
        outcome="successful",
        attempts=(
            Attempt(
                operation="lookup",
                number=1,
                service="db",
                parents=(),
                offered_ns=i * 10_000_000,
                sent_ns=i * 10_000_000,
                end_ns=i * 20_000_000,
                outcome="completed",
            ),
        ),
        nodes=(),
    )
    for i in range(5)
)
features = Features(
    regime="black",
    dataset=Dataset(
        origin="measured_local",
        size=5,
        measurement_duration_ns=100_000_000,
        cutoff_ns=100_000_000,
        reference_concurrency=10,
        workflows=cases,
    ),
)
request = EstimatorInput(
    features=features, target=Load(concurrency=20), criteria=criteria
)
for name in ("B0", "B1", "B2"):
    print(run(name, request).model_dump_json())

# Identical black-box input cannot identify workers. Gray-box declarations add
# the missing capacity while preserving the same observations.
from agentloadlab.evaluation import DeclaredLimit

black_b1 = run("B1", request)
gray = request.model_copy(
    update={
        "features": features.model_copy(
            update={
                "regime": "gray",
                "declared": (
                    DeclaredLimit(
                        service="db", workers=2, source="operator_declaration"
                    ),
                ),
            }
        )
    }
)
print("black-box B1", black_b1.status, black_b1.reasons)
print("gray-box B1", run("B1", gray).model_dump_json())
print(
    "B0/B2/B1 on same black input",
    [
        (name, run(name, request).status, run(name, request).throughput_per_s)
        for name in ("B0", "B1", "B2")
    ],
)
