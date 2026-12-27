"""Synthetic comparisons and a bounded local sanity check. No empirical labels."""

from time import perf_counter

from trace_replay import CRITERIA, MS, development_data

from agentloadlab.estimators import run
from agentloadlab.estimators.replay import estimate as replay
from agentloadlab.estimators.stochastic import Options, estimate
from agentloadlab.evaluation import (
    DeclaredLimit,
    EstimatorInput,
    Features,
    Load,
    NodeEvent,
)
from agentloadlab.schemas import RetryPolicy, TaskSpec, WorkflowSpec


def example(name: str, size=5, population=2) -> EstimatorInput:
    fork = name in ("fork", "pool")
    variable = name == "variable"
    data = development_data(size, parallel=fork, vary=variable)
    nodes = [
        TaskSpec(
            node_id="a",
            kind="tool",
            service="a",
            retry=RetryPolicy(max_retries=1, backoff_ms=3)
            if name == "retry"
            else RetryPolicy(),
        )
    ]
    if name == "sparse":
        nodes.append(
            TaskSpec(
                node_id="extra",
                service="extra",
                depends_on=("a",),
                kind="tool",
                branch_rule="missing_receipt",
            )
        )
        data = data.model_copy(
            update={
                "workflows": tuple(
                    w.model_copy(
                        update={
                            "nodes": (
                                NodeEvent(
                                    node="extra",
                                    kind="branch",
                                    value=False,
                                    time_ns=w.end_ns,
                                ),
                            )
                        }
                    )
                    for w in data.workflows
                )
            }
        )
    declarations = []
    for service, ms in (
        {"a": 10, "b": 20, "join": 5}
        if fork
        else {"a": 10, "extra": 5}
        if name == "sparse"
        else {"a": 10}
    ).items():
        pooled = name == "pool" and service != "join"
        declarations.append(
            DeclaredLimit(
                service=service,
                workers=1,
                holding_time_ns=None if variable else ms * MS,
                intrinsic_samples_ns=tuple(i * MS for i in range(8, 13))
                if variable
                else (),
                shared_pool="bus" if pooled else None,
                shared_capacity=1 if pooled else None,
                failure_probability=0.25 if name == "retry" else 0.0,
                source="operator_declaration",
            )
        )
    graph = (
        WorkflowSpec(
            workflow_id="synthetic", version="1", entry_node="a", nodes=tuple(nodes)
        )
        if name in ("retry", "sparse")
        else None
    )
    features = (
        Features(regime="black", dataset=data)
        if name == "hidden"
        else Features(
            regime="gray",
            dataset=data,
            declared=tuple(declarations),
            declared_workflow=graph,
        )
    )
    return EstimatorInput(
        features=features, target=Load(concurrency=population), criteria=CRITERIA
    )


def compare():
    print(
        "Synthetic N=2. B0 linear, B1 bound and observed mean, B2 independent queues, B3 fixed paths, B4 generated paths."
    )
    print("case method status workflows/s mean_ms p95_ms candidates elapsed_ms")
    for name in ("hidden", "single", "variable", "fork", "pool", "sparse", "retry"):
        inp = example(name)
        for method in ("B0", "B1", "B2", "B3", "B4"):
            start = perf_counter()
            if method == "B4":
                p = estimate(inp, options=Options(duration_ns=200 * MS, seed=41))
            elif method == "B3":
                p = replay(
                    inp,
                    duration_ns=200 * MS,
                    seed=41,
                    timing="observed" if name in ("hidden", "variable") else "declared",
                )
            else:
                p = run(method, inp)
            elapsed = (perf_counter() - start) * 1000
            print(
                name,
                method,
                p.status,
                *(
                    f"{v:.3f}" if v is not None else "-"
                    for v in (p.throughput_per_s, p.mean_ms, p.p95_ms)
                ),
                ",".join(p.candidates) or "-",
                f"{elapsed:.2f}",
            )
            if p.monte_carlo:
                r = p.monte_carlo
                v = r.variation["throughput_per_s"]
                print(
                    "  sources, repetitions, throughput SD and MCSE",
                    r.source_workflows,
                    r.completed,
                    v.sd,
                    v.mcse,
                )


def sanity():
    print(
        "Variable demand, 10 agents, 100 ms. Sources R completed events elapsed_ms X SD MCSE status"
    )
    start = perf_counter()
    for size in (5, 10, 25):
        inp = example("variable", size, 10)
        for count in (1, 5, 20):
            if perf_counter() - start > 25:
                print("Remaining cases skipped at development budget")
                return
            begin = perf_counter()
            p = estimate(
                inp,
                options=Options(
                    seed=41, repetitions=count, duration_ns=100 * MS, drain_ns=200 * MS
                ),
            )
            elapsed = (perf_counter() - begin) * 1000
            r = p.monte_carlo
            v = r.variation["throughput_per_s"]
            print(
                size,
                count,
                r.completed,
                sum(x.events for x in r.repetitions),
                f"{elapsed:.2f}",
                v.mean,
                v.sd,
                v.mcse,
                p.status,
            )


if __name__ == "__main__":
    compare()
    sanity()
