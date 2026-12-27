"""Streaming simulated records and atomic finalization using the run manifest."""

import hashlib
import json
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    NonNegativeFloat,
    NonNegativeInt,
    model_validator,
)

from .config import config_hash
from .manifests import RunManifest, create_run, transition, write_record
from .schemas import Contract, ExperimentConfig
from .simulation.kernel import StopReason
from .simulation.metrics import Counts
from .simulation.workflows import WorkflowSimulation
from .simulation.workload import Workload


class Settings(Contract):
    engine: Literal["workflow-4C.2"] = "workflow-4C.2"
    time_unit: Literal["ns"] = "ns"
    seed_scheme: Literal["agentloadlab.v1"] = "agentloadlab.v1"
    detailed: bool
    workload: Workload
    config: ExperimentConfig


class Record(BaseModel):
    model_config = ConfigDict(
        strict=True, frozen=True, extra="forbid", allow_inf_nan=False
    )


class Latencies(Record):
    count: NonNegativeInt
    mean_ns: NonNegativeFloat | None
    p50_ns: NonNegativeInt | None
    p95_ns: NonNegativeInt | None
    p99_ns: NonNegativeInt | None


class PoolMeasurements(Record):
    capacity: int
    queue_limit: int
    active: int
    queued: int
    acquisitions: int
    releases: int
    peak_active: int
    max_queue_depth: int
    measured_ns: int
    busy_ns: int
    queue_ns: int
    utilization: float | None


class ServiceMeasurements(PoolMeasurements):
    mean_queue_depth: float | None
    counts: Counts
    backend_successes: int
    attempt_latency: Latencies


class Measurements(Record):
    provenance: Literal["simulated"]
    mode: Literal["open", "closed"]
    counts: dict[str, NonNegativeInt]
    attempts: NonNegativeInt
    termination: StopReason
    elapsed_ns: NonNegativeInt
    events: NonNegativeInt
    diagnostic: str | None
    measurement_ns: NonNegativeInt
    drain_ns: NonNegativeInt
    outstanding_at_measurement_end: NonNegativeInt | None
    backend_unsubmitted: NonNegativeInt
    latency: Latencies
    peak_backend_execution: NonNegativeInt
    peak_agents: NonNegativeInt
    mean_agents: NonNegativeFloat | None
    throughput_per_s: NonNegativeFloat | None
    success_rate: NonNegativeFloat | None
    retry_amplification: NonNegativeFloat | None
    attempts_per_workflow: NonNegativeFloat | None
    backend_calls_per_workflow: NonNegativeFloat | None
    attempt_success_rate: NonNegativeFloat | None
    backend: Counts
    services: dict[str, ServiceMeasurements]
    pools: dict[str, PoolMeasurements]

    @model_validator(mode="after")
    def balances(self) -> "Measurements":
        c = self.counts
        try:
            if (
                c["offered"] != c["admitted"] + c["rejected"]
                or c["admitted"]
                != sum(
                    c[k]
                    for k in (
                        "successful",
                        "failed",
                        "timed_out",
                        "cancelled",
                        "incomplete",
                    )
                )
                or self.attempts != c["initial_attempts"] + c["retry_attempts"]
                or self.attempts
                != sum(v for k, v in c.items() if k.startswith("attempt_"))
            ):
                raise ValueError("inconsistent workflow or attempt totals")
        except KeyError as exc:
            raise ValueError(f"missing count {exc}") from exc
        return self


class Summary(Contract):
    run_id: str
    computation_s: NonNegativeFloat
    measurements: Measurements
    trace_sha256: dict[str, str]


STREAMS = {
    "requests": "observable/requests.jsonl",
    "workflows": "observable/workflows.jsonl",
    "backend": "diagnostics/backend.jsonl",
}


def execute(cfg: ExperimentConfig, work: Workload, root: Path, detailed: bool) -> Path:
    settings = Settings(config=cfg, workload=work, detailed=detailed)
    manifest = create_run(root, cfg, Path.cwd())
    directory = root / manifest.configuration_hash / str(manifest.run_id)
    transition(directory, "running")
    try:
        write_record(directory / "settings.json", settings)
        paths = ["settings.json", "summary.json"]
        with ExitStack() as stack:
            files = {}
            digests = {key: hashlib.sha256() for key in STREAMS} if detailed else {}
            if detailed:
                for key, name in STREAMS.items():
                    path = directory / name
                    path.parent.mkdir(exist_ok=True)
                    files[key] = stack.enter_context(path.open("xb"))
                    paths.append(name)

            def emit(key: str, row: dict[str, Any]) -> None:
                line = (
                    json.dumps(
                        dict(run_id=str(manifest.run_id), **row), allow_nan=False
                    )
                    + "\n"
                ).encode()
                files[key].write(line)
                digests[key].update(line)

            start = perf_counter()
            measurements = WorkflowSimulation(
                cfg, work, emit if detailed else None
            ).run()
            summary = Summary(
                run_id=str(manifest.run_id),
                computation_s=perf_counter() - start,
                measurements=Measurements.model_validate_json(json.dumps(measurements)),
                trace_sha256={
                    STREAMS[key]: h.hexdigest() for key, h in digests.items()
                },
            )
        write_record(directory / "summary.json", summary)
        if summary.measurements.termination == StopReason.HORIZON:
            transition(directory, "completed", artifacts=tuple(paths))
        else:
            transition(
                directory,
                "failed",
                artifacts=tuple(paths),
                failure_code="execution_guard",
            )
    except KeyboardInterrupt:
        transition(directory, "interrupted")
        raise
    except Exception:
        transition(directory, "failed", failure_code="simulation_error")
        raise
    return directory


def inspect(directory: Path) -> tuple[Settings, Summary]:
    manifest = RunManifest.model_validate_json(
        (directory / "manifest.json").read_bytes()
    )
    if manifest.status != "completed" and manifest.failure_code != "execution_guard":
        raise ValueError(f"run {manifest.run_id} is {manifest.status}")
    settings = Settings.model_validate_json((directory / "settings.json").read_bytes())
    summary = Summary.model_validate_json((directory / "summary.json").read_bytes())
    paths = {"settings.json", "summary.json"}
    if settings.detailed:
        paths.update(STREAMS.values())
    if (
        config_hash(settings.config) != manifest.configuration_hash
        or settings.config.seed != manifest.root_seed
        or summary.run_id != str(manifest.run_id)
        or set(manifest.artifact_paths) != paths
        or not all((directory / name).is_file() for name in paths)
    ):
        raise ValueError("manifest and simulation artifacts disagree")
    if (summary.measurements.termination == StopReason.HORIZON) != (
        manifest.status == "completed"
    ):
        raise ValueError("termination reason conflicts with manifest")
    expected = set(STREAMS.values()) if settings.detailed else set()
    if summary.trace_sha256.keys() != expected:
        raise ValueError("invalid trace index")
    for name in sorted(expected):
        with (directory / name).open("rb") as stream:
            if (
                hashlib.file_digest(stream, "sha256").hexdigest()
                != summary.trace_sha256[name]
            ):
                raise ValueError(f"damaged trace: {name}")
    return settings, summary
