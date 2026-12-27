"""Public measured-local wire schemas shared with offline readers."""

from typing import Literal, Self

from pydantic import Field, NonNegativeInt, model_validator

from .schemas import Contract, Id


class Observation(Contract):
    request_id: Id
    parent_request_id: Id | None
    operation: Id | None = Field(default=None, exclude_if=lambda v: v is None)
    predecessors: tuple[Id, ...] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    workflow_id: Id
    agent_id: int
    service_id: Id
    attempt: int
    offered_ns: NonNegativeInt
    sent_ns: NonNegativeInt | None
    terminal_ns: NonNegativeInt
    outcome: Literal[
        "ok", "failure", "timeout", "rejected", "cancelled", "connection_error"
    ]


class Workflow(Contract):
    workflow_id: Id
    agent_id: int
    start_ns: int
    end_ns: int
    outcome: Literal["ok", "failed", "incomplete"]


class NodeObservation(Contract):
    workflow_id: Id
    node: Id
    timestamp_ns: NonNegativeInt
    predecessors: tuple[Id, ...]
    # Null means this ready node is unconditional.
    selected: bool | None = None


class PublicTrace(Contract):
    instrumentation: Literal["client_dag_v1"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    run_id: Id
    provenance: Literal["measured_local"] = "measured_local"
    requests: tuple[Observation, ...]
    workflows: tuple[Workflow, ...]
    workflow_family: Id | None = Field(default=None, exclude_if=lambda v: v is None)
    nodes: tuple[NodeObservation, ...] = Field(default=(), exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def validate_instrumentation(self) -> Self:
        rich = self.instrumentation is not None
        if rich != (self.workflow_family is not None) or (not rich and self.nodes):
            raise ValueError("trace instrumentation version mismatch")
        for r in self.requests:
            if rich != (r.operation is not None) or rich != (
                r.predecessors is not None
            ):
                raise ValueError("attempt instrumentation version mismatch")
            if r.predecessors is not None and (
                len(set(r.predecessors)) != len(r.predecessors)
                or r.parent_request_id != next(iter(r.predecessors), None)
            ):
                raise ValueError("inconsistent attempt predecessors")
        return self
