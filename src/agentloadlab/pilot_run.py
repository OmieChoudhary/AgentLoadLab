"""Serial, resumable experiment orchestration with a pre-reference seal."""

import argparse
import fcntl
import gzip
import json
import platform
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from time import perf_counter, perf_counter_ns, time_ns
from typing import Literal

from pydantic import Field

from .calibration import Selection
from .config import ConfigurationError, config_hash, load_config
from .estimators import METHODS
from .evaluation import Features
from .fixture_observations import PublicTrace
from .manifests import RunManifest, write_record
from .pilot import (
    Freeze,
    Phase,
    Protocol,
    RunSlot,
    pilot_seed,
    require_frozen,
    schedule,
    topology_config,
    verify_topologies,
)
from .pilot_adapters import (
    Declarations,
    MeasurementResult,
    ObservationWindow,
    Query,
    calibration,
    controlled,
    decision,
    forecast,
    gray_features,
    normalize,
    queries,
)
from .pilot_scoring import Joint
from .prediction_runs import Entry
from .schemas import Contract

type Mode = Literal["development", "formal"]
ARTIFACT_NAMES = (
    "manifest.json",
    "summary.json",
    "observations.json",
    "diagnostics.json",
)
FIXTURE_OUTPUTS = ("observations.json", "diagnostics.json", "summary.json")
REGISTERED_DOCS = (
    "research/PILOT_PREREGISTRATION.md",
    "research/PILOT_ACCEPTANCE_CRITERIA.md",
    "research/PILOT_EXECUTION.md",
    "src/agentloadlab/pilot_adapters.py",
    "src/agentloadlab/pilot_scoring.py",
    "src/agentloadlab/pilot_run.py",
    "src/agentloadlab/pilot_findings.py",
)


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def git(*arguments: str) -> str:
    return subprocess.check_output(["git", *arguments], text=True).strip()


class Benchmark(Contract):
    protocol: str
    analysis_revision: str
    mode: Mode
    slots: tuple[RunSlot, ...]
    queries: tuple[Query, ...]
    topology_digests: dict[str, str]
    declarations: dict[str, Declarations]
    estimators: dict[str, str]
    evidence_digests: dict[str, str]


def build(protocol: Protocol, configs: Path, mode: Mode) -> Benchmark:
    verify_topologies(protocol, configs)
    extended = protocol.design.fixture_cap == 32
    broader = bool(protocol.workflow_families)
    if (
        protocol.design.calibration_batches != 3
        or protocol.design.reference_repetitions != 3
        or protocol.design.operating_points
        != (
            (2, 4, 8, 16, 24, 32)
            if broader
            else (2, 4, 8, 12, 16, 20, 24, 32)
            if extended
            else (2, 4, 6, 8, 10)
        )
        or protocol.measurement.duration_s != 5
        or protocol.monte_carlo_repetitions != 10
    ):
        raise ValueError("the runner requires Design A or the bounded operational grid")
    formal = schedule(protocol)
    points: tuple[int, ...] = protocol.design.operating_points
    sizes = protocol.design.calibration_sizes
    if mode == "development":
        # One N=1 and one N=8 slot per topology, in a disjoint seed domain.
        points = (32,) if extended else (8,)
        topologies = protocol.topologies
        phases: tuple[tuple[Phase, int], ...] = (
            ("calibration", 1),
            ("reference", points[0]),
        )
        slots = tuple(
            RunSlot(
                phase=phase,
                topology=t.identity,
                concurrency=n,
                block=1,
                seed=pilot_seed(
                    protocol, "development", "rehearsal-v1", phase, t.identity, str(n)
                ),
            )
            for phase, n in phases
            for t in topologies
        )
        if {r.seed for r in slots} & {r.seed for r in formal}:
            raise ValueError("development and formal seeds overlap")
    else:
        slots = formal
    return Benchmark(
        protocol=config_hash(protocol),
        analysis_revision=git("rev-parse", "HEAD"),
        mode=mode,
        slots=slots,
        queries=tuple(
            q
            for s in slots
            if s.phase == "calibration"
            for q in queries(
                s, points, sizes, operational_only=extended, broader=broader
            )
        ),
        topology_digests={t.identity: t.digest for t in protocol.topologies},
        declarations={
            t.identity: controlled(
                load_config(topology_config(protocol, configs, t.identity))
            )
            for t in protocol.topologies
        },
        estimators={k: v.version for k, v in METHODS.items()},
        evidence_digests={
            name: digest(Path(name))
            for name in (
                *(
                    ("research/GENERALIZATION_PROTOCOL.md",)
                    if broader
                    else REGISTERED_DOCS
                ),
                "uv.lock",
                *(
                    (
                        "research/OPERATIONAL_FOLLOWUP.md",
                        "src/agentloadlab/fixture.py",
                        "src/agentloadlab/local_backend.py",
                        "src/agentloadlab/pilot.py",
                    )
                    if extended
                    else ()
                ),
            )
        },
    )


class SlotTiming(Contract):
    utc_start_ns: int
    utc_end_ns: int
    monotonic_start_ns: int
    monotonic_end_ns: int

    def valid(self, limit_s: int) -> bool:
        utc = self.utc_end_ns - self.utc_start_ns
        mono = self.monotonic_end_ns - self.monotonic_start_ns
        return (
            0 < max(utc, mono) <= limit_s * 10**9
            and min(utc, mono) > 0
            and abs(utc - mono) <= 100_000_000
        )


class SlotResult(Contract):
    benchmark: str
    slot: RunSlot
    status: Literal["complete", "failed", "interrupted", "invalid"]
    elapsed_s: float
    artifacts: dict[str, str]
    directory: str | None = None
    measurement: MeasurementResult | None = None
    reason: str | None = None
    timing: SlotTiming | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class PredictionRecord(Contract):
    benchmark: str
    query: Query
    source_run: str | None
    source_digest: str | None
    feature_digest: str | None
    seed: int
    result: Entry
    slo: Joint


class Seal(Contract):
    benchmark: str
    data: dict[str, str]


def read_slot(
    root: Path, bench: Benchmark, slot: RunSlot, protocol: Protocol | None = None
) -> SlotResult:
    folder = root / slot.phase / slot.identity
    row = SlotResult.model_validate_json((folder / "result.json").read_bytes())
    if (
        row.benchmark != config_hash(bench)
        or row.slot != slot
        or (row.status == "complete") != (row.measurement is not None)
    ):
        raise ValueError("incompatible fixture slot record")
    if row.directory is not None:
        path = folder / row.directory
        if path.resolve().parent.parent.parent != folder.resolve() or not path.is_dir():
            raise ValueError("fixture directory outside registered slot")
        if row.artifacts != {name: digest(path / name) for name in ARTIFACT_NAMES}:
            raise ValueError("fixture artifacts changed")
        if row.measurement is not None and protocol is not None:
            if protocol.design.fixture_cap == 32 and (
                row.timing is None
                or not row.timing.valid(protocol.measurement.hard_wall_s)
            ):
                raise ValueError(
                    "complete extended slot requires a valid dual-clock span"
                )
            manifest = RunManifest.model_validate_json(
                (path / "manifest.json").read_bytes()
            )
            trace = PublicTrace.model_validate_json(
                (path / "observations.json").read_bytes()
            )
            if (
                manifest.status != "completed"
                or manifest.root_seed != slot.seed
                or manifest.artifact_paths != FIXTURE_OUTPUTS
                or str(manifest.run_id) != trace.run_id
                or path.name != trace.run_id
                or normalize(trace, window(path), slot, protocol) != row.measurement
            ):
                raise ValueError(
                    "normalized fixture evidence conflicts with registered observations"
                )
    elif row.measurement is not None:
        raise ValueError("measurement has no source artifacts")
    return row


def path_to_trace(root: Path, row: SlotResult) -> Path:
    if row.status != "complete" or row.directory is None:
        raise ValueError("complete public trace required")
    return (
        root / row.slot.phase / row.slot.identity / row.directory / "observations.json"
    )


def window(folder: Path) -> ObservationWindow:
    fields = ObservationWindow.model_fields
    data = json.loads((folder / "summary.json").read_bytes())
    return ObservationWindow.model_validate(
        {k: data[k] for k in fields if k != "schema_version"}
    )


def file_sizes(root: Path) -> tuple[int, int]:
    raw = compressed = 0
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink():
            data = path.read_bytes()
            raw += len(data)
            compressed += len(gzip.compress(data, compresslevel=1, mtime=0))
    return raw, compressed


def bytes_used(root: Path) -> int:
    return sum(path.stat().st_size for path in root.rglob("*") if path.is_file())


def collect(
    root: Path, bench: Benchmark, protocol: Protocol, slot: RunSlot, configs: Path
) -> SlotResult:
    folder = root / slot.phase / slot.identity
    result = folder / "result.json"
    identity = config_hash(bench)
    if result.exists():
        return read_slot(root, bench, slot, protocol)
    if folder.exists():
        # Keep interrupted attempts and never collect this slot again.
        row = SlotResult(
            benchmark=identity,
            slot=slot,
            status="interrupted",
            elapsed_s=protocol.measurement.hard_wall_s,
            artifacts={},
            reason="An earlier invocation left this slot without a terminal record",
        )
        write_record(result, row)
        return row
    limit = (
        protocol.budget.max_compressed_bytes if bench.mode == "formal" else 150_000_000
    )
    if (
        bytes_used(root) + protocol.budget.fixture_bytes_per_run > limit
        or shutil.disk_usage(root).free < protocol.budget.fixture_bytes_per_run
    ):
        raise ValueError("insufficient storage reserve for the next fixture slot")
    cfg_path = topology_config(protocol, configs, slot.topology)
    cfg = load_config(cfg_path)
    if config_hash(cfg) != bench.topology_digests[slot.topology]:
        raise ValueError("topology changed during collection")
    expected = config_hash(cfg.model_copy(update={"seed": slot.seed}))
    folder.mkdir(parents=True)
    started = perf_counter()
    terminal: Literal["complete", "failed", "interrupted", "invalid"] = "failed"
    artifacts: dict[str, str] = {}
    relative = None
    normalized = None
    reason = None
    timing = None
    try:
        command = [
            sys.executable,
            "-c",
            "from agentloadlab.cli import main; raise SystemExit(main())",
            "fixture",
            "run",
            str(cfg_path),
            "--concurrency",
            str(slot.concurrency),
            "--duration",
            str(protocol.measurement.duration_s),
            "--seed",
            str(slot.seed),
            "--output",
            str(folder / "fixture"),
        ]
        extended = protocol.design.fixture_cap == 32
        if extended:
            command.append("--extended-closed-loop")
        utc_start, monotonic_start = time_ns(), perf_counter_ns()
        try:
            proc = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=protocol.measurement.hard_wall_s,
                check=False,
            )
        finally:
            if extended:
                monotonic_end, utc_end = perf_counter_ns(), time_ns()
                timing = SlotTiming(
                    utc_start_ns=utc_start,
                    utc_end_ns=utc_end,
                    monotonic_start_ns=monotonic_start,
                    monotonic_end_ns=monotonic_end,
                )
        (folder / "fixture.log").write_text(proc.stdout + proc.stderr)
        if proc.returncode:
            raise RuntimeError(f"fixture exited {proc.returncode}")
        terminal = "invalid"
        completed = Path(proc.stdout.strip()).resolve()
        if completed.parent.parent != (folder / "fixture").resolve():
            raise ValueError("fixture returned an unexpected path")
        manifest = RunManifest.model_validate_json(
            (completed / "manifest.json").read_bytes()
        )
        if (
            manifest.status != "completed"
            or manifest.configuration_hash != expected
            or manifest.root_seed != slot.seed
            or str(manifest.run_id) != completed.name
            or manifest.artifact_paths != FIXTURE_OUTPUTS
        ):
            raise ValueError("fixture manifest conflicts with registered slot")
        relative = str(completed.relative_to(folder.resolve()))
        artifacts = {name: digest(completed / name) for name in ARTIFACT_NAMES}
        trace = PublicTrace.model_validate_json(
            (completed / "observations.json").read_bytes()
        )
        if trace.run_id != str(manifest.run_id):
            raise ValueError("fixture trace identity mismatch")
        if timing is not None and not timing.valid(protocol.measurement.hard_wall_s):
            raise ValueError("fixture clock disagreement or wall guard")
        normalized = normalize(trace, window(completed), slot, protocol)
        terminal = "complete"
    except subprocess.TimeoutExpired:
        terminal = "interrupted"
        reason = "fixture wall guard"
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        reason = f"{type(exc).__name__}: {exc}"
        if len(artifacts) != len(ARTIFACT_NAMES):
            relative = None
            artifacts = {}
    row = SlotResult(
        benchmark=identity,
        slot=slot,
        status=terminal,
        elapsed_s=perf_counter() - started,
        directory=relative,
        artifacts=artifacts,
        measurement=normalized,
        reason=reason,
        timing=timing,
    )
    write_record(result, row)
    return row


def validate_predictions(
    root: Path, bench: Benchmark, protocol: Protocol
) -> tuple[PredictionRecord, ...]:
    folder = root / "predictions"
    expected = {q.key for q in bench.queries}
    if {f.stem for f in folder.glob("*.json")} != expected:
        raise ValueError("prediction query inventory incomplete or unexpected")
    records = []
    slots = {(s.topology, s.block): s for s in bench.slots if s.phase == "calibration"}
    sources = {
        key: read_slot(root, bench, slot, protocol) for key, slot in slots.items()
    }
    identity = config_hash(bench)
    features: dict[Path, str] = {}
    for query in bench.queries:
        record = PredictionRecord.model_validate_json(
            (folder / f"{query.key}.json").read_bytes()
        )
        p = record.result.prediction
        source = (
            root
            / "calibration"
            / slots[query.topology, query.batch].identity
            / "result.json"
        )
        row = sources[query.topology, query.batch]
        projection = source.parent / f"{query.projection}.json"
        if projection.exists() and projection not in features:
            feature = Features.model_validate_json(projection.read_bytes())
            if feature.regime != query.regime or feature.dataset.size != query.size:
                raise ValueError("unexpected calibration projection")
            features[projection] = config_hash(feature)
        if (
            record.benchmark != identity
            or record.query != query
            or p.estimator != query.method
            or p.version != bench.estimators[query.method]
            or p.target.concurrency != query.concurrency
            or p.regime != query.regime
            or record.source_digest != digest(source)
            or record.source_run
            != (
                Path(row.directory).name
                if row.status == "complete" and row.directory
                else None
            )
            or record.feature_digest != features.get(projection)
            or record.seed != query_seed(protocol, bench, query)
            or record.slo != decision(record.result, protocol)
            or (record.result.throughput_kind == "bound") != (query.method == "B1")
        ):
            raise ValueError("prediction artifact identity or decision mismatch")
        records.append(record)
    return tuple(records)


def query_seed(protocol: Protocol, bench: Benchmark, query: Query) -> int:
    return pilot_seed(
        protocol,
        "development" if bench.mode == "development" else "simulation",
        "paired",
        query.topology,
        str(query.batch),
        str(query.concurrency),
    )


def predict_batch(
    root: Path, bench: Benchmark, protocol: Protocol, slot: RunSlot, row: SlotResult
) -> None:
    source = None
    projections: dict[str, Features] = {}
    if row.measurement is not None:
        directory = root / "calibration" / slot.identity
        path = path_to_trace(root, row)
        observed = window(path.parent)
        source = observed.run_id
        for size, (dataset, selection) in calibration(
            path, observed, protocol, slot
        ).items():
            write_record(directory / f"selection-{size}.json", selection)
            for features in (
                Features(regime="black", dataset=dataset),
                gray_features(dataset, bench.declarations[slot.topology]),
            ):
                name = f"features-{size}-{features.regime}"
                projections[name] = features
                write_record(directory / f"{name}.json", features)
        if protocol.workflow_families:
            for size, (dataset, selection) in calibration(
                path, observed, protocol, slot, sparse=True
            ).items():
                if selection != Selection.model_validate_json(
                    (directory / f"selection-{size}.json").read_bytes()
                ):
                    raise ValueError("trace comparison selected different workflows")
                name = f"features-{size}-black-sparse"
                features = Features(regime="black", dataset=dataset)
                projections[name] = features
                write_record(directory / f"{name}.json", features)
    for query in bench.queries:
        if (query.topology, query.batch) != (slot.topology, slot.block):
            continue
        dest = root / "predictions" / f"{query.key}.json"
        if dest.exists():
            continue
        projection = projections.get(query.projection)
        seed = query_seed(protocol, bench, query)
        entry = forecast(
            protocol,
            query,
            row.measurement.exposure if row.measurement else None,
            projection,
            seed,
        )
        write_record(
            dest,
            PredictionRecord(
                benchmark=config_hash(bench),
                query=query,
                source_run=source,
                source_digest=digest(
                    root / "calibration" / slot.identity / "result.json"
                ),
                feature_digest=config_hash(projection) if projection else None,
                seed=seed,
                result=entry,
                slo=decision(entry, protocol),
            ),
        )


def prediction_seal(root: Path, bench: Benchmark) -> Seal:
    return Seal(
        benchmark=config_hash(bench),
        data={
            str(f.relative_to(root)): digest(f)
            for directory in ("calibration", "predictions")
            for f in sorted((root / directory).rglob("*.json"))
            if "fixture" not in f.relative_to(root).parts
        },
    )


def assert_sealed(root: Path, bench: Benchmark) -> None:
    path = root / "prediction-seal.json"
    if not path.is_file() or Seal.model_validate_json(
        path.read_bytes()
    ) != prediction_seal(root, bench):
        raise ValueError("reference access requires a verified prediction seal")


def verify_receipt(
    protocol: Protocol, bench: Benchmark, receipt: Freeze | None, configs: Path
) -> None:
    require_frozen(protocol, receipt, configs)
    if (
        receipt is None
        or bench.mode != "formal"
        or bench.protocol != config_hash(protocol)
        or receipt.analysis_revision != bench.analysis_revision
        or receipt.benchmark_manifest_digest != config_hash(bench)
    ):
        raise ValueError("freeze receipt conflicts with the formal benchmark identity")


class Environment(Contract):
    os: str
    architecture: str
    processor: str
    python: str
    processor_detail: str | None


def environment() -> Environment:
    detail = None
    if sys.platform == "darwin":
        result = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True,
            text=True,
            check=False,
        )
        detail = result.stdout.strip() or None
    return Environment(
        os=platform.platform(),
        architecture=platform.machine(),
        processor=platform.processor(),
        python=sys.version,
        processor_detail=detail,
    )


def execute(
    root: Path,
    bench: Benchmark,
    protocol: Protocol,
    configs: Path,
    receipt: Freeze | None,
) -> None:
    if bench.mode == "formal":
        verify_receipt(protocol, bench, receipt, configs)
        if git("rev-parse", "HEAD") != bench.analysis_revision or git(
            "status", "--porcelain"
        ):
            raise ValueError(
                "formal run requires the frozen clean source and benchmark manifest"
            )
    elif receipt is not None:
        raise ValueError("freeze receipts do not authorize development artifacts")
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = root / "benchmark.json"
        if manifest.exists():
            if Benchmark.model_validate_json(manifest.read_bytes()) != bench:
                raise ValueError("run root belongs to an incompatible experiment")
            if (
                Environment.model_validate_json(
                    (root / "environment.json").read_bytes()
                )
                != environment()
            ):
                raise ValueError(
                    "run host or runtime differs from original environment"
                )
        else:
            if {p.name for p in root.iterdir()} != {".lock"}:
                raise ValueError("new experiment requires an empty run root")
            write_record(root / "environment.json", environment())
            if receipt:
                write_record(root / "freeze.json", receipt)
            write_record(manifest, bench)
        if (
            receipt
            and Freeze.model_validate_json((root / "freeze.json").read_bytes())
            != receipt
        ):
            raise ValueError("freeze receipt differs from the recorded approval")
        _execute(root, bench, protocol, configs)


def _execute(root: Path, bench: Benchmark, protocol: Protocol, configs: Path) -> None:
    seal = root / "prediction-seal.json"
    if seal.exists():
        assert_sealed(root, bench)
    elif any((root / phase).exists() for phase in ("reference", "audit")):
        raise ValueError("reference phase already exists without a prediction seal")
    for phase in ("calibration", "predictions"):
        (root / phase).mkdir(exist_ok=True)
    fixture_elapsed = 0.0
    fixture_guard = protocol.budget.max_collection_s if bench.mode == "formal" else 90
    for slot in bench.slots:
        if slot.phase != "calibration" and not seal.exists():
            validate_predictions(root, bench, protocol)
            write_record(seal, prediction_seal(root, bench))
            assert_sealed(root, bench)
        (root / slot.phase).mkdir(exist_ok=True)
        slot_dir = root / slot.phase / slot.identity
        if (
            not slot_dir.exists()
            and fixture_elapsed + protocol.measurement.hard_wall_s > fixture_guard
        ):
            raise ValueError("insufficient remaining fixture time for next slot")
        row = (
            read_slot(root, bench, slot, protocol)
            if seal.exists() and slot.phase == "calibration"
            else collect(root, bench, protocol, slot, configs)
        )
        fixture_elapsed += max(
            row.elapsed_s,
            (row.timing.utc_end_ns - row.timing.utc_start_ns) / 1e9
            if row.timing
            else 0,
        )
        if slot.phase == "calibration" and not seal.exists():
            predict_batch(root, bench, protocol, slot, row)
    assert_sealed(root, bench)
    records = validate_predictions(root, bench, protocol)
    from .pilot_findings import write_findings

    write_findings(root, bench, protocol, records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("manifest", "rehearse", "formal", "inspect"))
    parser.add_argument("--root", type=Path)
    parser.add_argument(
        "--protocol", type=Path, default=Path("research/pilot_protocol.json")
    )
    parser.add_argument("--configs", type=Path, default=Path("configs"))
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    try:
        protocol = Protocol.model_validate_json(args.protocol.read_bytes())
        if args.action == "manifest":
            benchmark = build(protocol, args.configs, "formal")
            print(
                json.dumps(
                    {
                        "digest": config_hash(benchmark),
                        "benchmark": benchmark.model_dump(mode="json"),
                    },
                    indent=2,
                )
            )
            return
        if args.root is None:
            raise ValueError("--root is required")
        if args.action == "inspect":
            bench = Benchmark.model_validate_json(
                (args.root / "benchmark.json").read_bytes()
            )
            if bench.protocol != config_hash(protocol):
                raise ValueError("incompatible protocol for inspection")
            if bench.mode == "formal":
                saved = Freeze.model_validate_json(
                    (args.root / "freeze.json").read_bytes()
                )
                verify_receipt(protocol, bench, saved, args.configs)
            assert_sealed(args.root, bench)
            records = validate_predictions(args.root, bench, protocol)
            from .pilot_findings import findings

            print(
                json.dumps(
                    findings(args.root, bench, protocol, records),
                    indent=2,
                    allow_nan=False,
                )
            )
            return
        mode: Mode = "development" if args.action == "rehearse" else "formal"
        receipt = (
            Freeze.model_validate_json(args.receipt.read_bytes())
            if args.receipt
            else None
        )
        if mode == "formal":
            require_frozen(protocol, receipt, args.configs)
        execute(
            args.root,
            build(protocol, args.configs, mode),
            protocol,
            args.configs,
            receipt,
        )
        print(args.root / "REPORT.md")
    except (
        ValueError,
        OSError,
        ConfigurationError,
        subprocess.CalledProcessError,
    ) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
