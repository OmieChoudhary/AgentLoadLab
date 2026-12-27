"""Addressable random streams for paired experiments."""

import hashlib
import json
from random import Random
from typing import Literal

Stream = Literal[
    "workload",
    "workflow",
    "service",
    "latency",
    "retry",
    "failure",
    "background",
    "agent",
    "calibration",
    "split",
    "bootstrap_group",
    "bootstrap_workflow",
    "replay",
    "monte_carlo",
]


def derive_seed(root: int, stream: Stream, *identity: str) -> int:
    payload = json.dumps(
        ["agentloadlab.v1", root, stream, *identity], separators=(",", ":")
    )
    return int.from_bytes(hashlib.sha256(payload.encode()).digest(), "big")


def random_stream(root: int, stream: Stream, *identity: str) -> Random:
    return Random(derive_seed(root, stream, *identity))
