"""Administrative grouped splits over predeclared run inventory, without outcomes."""

from collections.abc import Iterable
from typing import Literal, Self

from pydantic import NonNegativeInt, model_validator

from .evaluation import Origin
from .randomness import random_stream
from .schemas import Contract, Id

type Partition = Literal["calibration", "development", "validation", "heldout"]
PARTITIONS: tuple[Partition, ...] = (
    "calibration",
    "development",
    "validation",
    "heldout",
)


class Group(Contract):
    run: Id
    scenario: Id
    branch_family: Id
    infrastructure: Id
    seed_family: Id
    batch: Id
    origin: Origin
    role: Literal["low_load", "reference", "development"]

    def group_keys(self) -> tuple[tuple[str, str], ...]:
        return tuple(
            (k, getattr(self, k))
            for k in (
                "run",
                "scenario",
                "branch_family",
                "infrastructure",
                "seed_family",
                "batch",
            )
        )


class Assignment(Contract):
    group: Group
    partition: Partition


class SplitManifest(Contract):
    seed: NonNegativeInt
    assignments: tuple[Assignment, ...]

    @model_validator(mode="after")
    def disjoint(self) -> Self:
        seen: dict[tuple[str, str], Partition] = {}
        runs = set()
        roles: dict[tuple[str, str], set[str]] = {}
        for a in self.assignments:
            g = a.group
            if g.run in runs:
                raise ValueError("duplicate source run")
            runs.add(g.run)
            if g.role == "reference" and g.origin != "measured_local":
                raise ValueError("empirical reference must be measured")
            for key in g.group_keys():
                if seen.setdefault(key, a.partition) != a.partition:
                    raise ValueError("prohibited group overlap")
                if key[0] in ("seed_family", "batch"):
                    role_set = roles.setdefault(key, set())
                    role_set.add(g.role)
                    if {"low_load", "reference"} <= role_set:
                        raise ValueError(
                            "reference and support require independent seeds and batches"
                        )
        return self

    def support(self, run: str, origin: Origin, intended: Partition) -> Assignment:
        for a in self.assignments:
            if (
                a.group.run == run
                and a.group.role == "low_load"
                and a.group.origin == origin
                and a.partition == intended
            ):
                return a
        raise ValueError(
            "run is not registered low-load support of this origin and partition"
        )


def partition(groups: Iterable[Group], seed: int) -> SplitManifest:
    ordered = sorted(groups, key=lambda g: g.run)
    roots = list(range(len(ordered)))

    def root(i: int) -> int:
        while i != roots[i]:
            roots[i] = roots[roots[i]]
            i = roots[i]
        return i

    first: dict[tuple[str, str], int] = {}
    for i, g in enumerate(ordered):
        for key in g.group_keys():
            roots[root(i)] = root(first.setdefault(key, i))
    components = sorted({root(i) for i in range(len(ordered))})
    random_stream(seed, "split", "components-v1").shuffle(components)
    allocation = {v: PARTITIONS[i % len(PARTITIONS)] for i, v in enumerate(components)}
    return SplitManifest(
        seed=seed,
        assignments=tuple(
            Assignment(group=g, partition=allocation[root(i)])
            for i, g in enumerate(ordered)
        ),
    )
