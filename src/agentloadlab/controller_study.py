"""Bounded synthetic localhost policy evaluation with a separate approval gate."""

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from statistics import fmean
from time import monotonic_ns, perf_counter_ns, time_ns
from typing import Literal

from pydantic import NonNegativeFloat

from .advisor import Advisor, Calibration, Epoch, Observation, Policy, Settings
from .advisor_evaluation import Metrics, Step, evaluate
from .calibration import fixture_cases, sample
from .config import config_hash, load_config
from .estimators.stochastic import Options
from .evaluation import Criteria
from .fixture import Summary, quantiles
from .fixture_observations import PublicTrace
from .manifests import RunManifest, write_record
from .pilot import GATES, Freeze
from .pilot_adapters import controlled, gray_features
from .pilot_run import SlotTiming, bytes_used, digest, file_sizes, git
from .randomness import derive_seed, random_stream
from .schemas import Contract, ExperimentConfig, SLODefinition

NS = 10**9
WALL_SECONDS: Literal[7] = 7
MAX_BYTES: Literal[1_000_000_000] = 1_000_000_000
type Mode = Literal["development", "formal"]
type Condition = Literal["nominal", "reduced", "restored"]

GRID = (2, 4, 6, 8, 12, 16)
POLICIES: tuple[Policy, ...] = ("C0", "C1", "C3", "C4", "C5")
TOPOLOGIES = ("support-api", "engineering-inference")
STUDY: Literal["controller-local-regime-shift-v1"] = "controller-local-regime-shift-v1"


def settings(policy: Policy, duration_s: float) -> Settings:
    return Settings(
        policy=policy,
        minimum=2,
        maximum=16,
        grid=GRID,
        max_up=4,
        max_down=4,
        fixed=8 if policy == "C0" else None,
        increase=4,
        cooldown_ns=3 * NS,
        freshness_ns=12 * NS,
        reactive_headroom_ms=25,
        forecast_headroom_ms=15,
        criteria=Criteria(
            slo=SLODefinition(
                latency_percentile=0.95,
                latency_limit_ms=180,
                error_rate_limit=0,
                quality_floor=0,
            ),
            timeout_limit=0,
            admission_rejection_limit=0,
            violation_probability=0.25,
            min_window_ns=int(duration_s * NS),
            min_completed=5,
            min_repetitions=1,
            max_backlog_growth_per_s=None,
        ),
    )


class Study(Contract):
    identity: Literal["controller-local-regime-shift-v1"] = STUDY
    mode: Mode
    topologies: dict[str, str]
    blocks: tuple[int, ...]
    conditions: tuple[Condition, ...]
    policy_settings: tuple[Settings, ...]
    root_seed: int
    calibration_s: float
    epoch_s: float
    fixture_cap_s: Literal[900] = 900
    storage_cap_bytes: Literal[1_000_000_000] = MAX_BYTES
    slot_wall_s: Literal[7] = WALL_SECONDS
    prediction_options: Options

    @property
    def slot_count(self) -> int:
        return (
            len(self.topologies)
            * len(self.blocks)
            * (1 + len(self.conditions) * len(self.policy_settings))
        )


class Manifest(Contract):
    study: Study
    implementation_revision: str
    protocol_document_sha256: str


class Slot(Contract):
    status: Literal["complete", "invalid"]
    configuration_digest: str
    timing: SlotTiming
    directory: str | None = None
    public_digest: str | None = None
    summary_digest: str | None = None
    observation: Observation | None = None
    reason: str | None = None


class Episode(Contract):
    topology: str
    block: int
    policy: Policy
    rows: tuple[Step, ...]
    metrics: Metrics


class Report(Contract):
    qualification: Literal["experimental_local_policy_evaluation"] = (
        "experimental_local_policy_evaluation"
    )
    manifest_digest: str
    mode: Mode
    slots: dict[str, str]
    episodes: tuple[Episode, ...]
    fixture_seconds: NonNegativeFloat
    raw_bytes: int
    compressed_bytes: int


def build(mode: Mode, configs: Path) -> Manifest:
    development = mode == "development"
    paths = TOPOLOGIES[:1] if development else TOPOLOGIES
    duration = 0.65 if development else 2.0
    study = Study(
        mode=mode,
        topologies={t: config_hash(load_config(configs / f"{t}.json")) for t in paths},
        blocks=(1,) if development else (1, 2),
        conditions=("nominal", "reduced", "restored")
        if development
        else (
            "nominal",
            "nominal",
            "reduced",
            "reduced",
            "restored",
            "restored",
        ),
        policy_settings=tuple(settings(p, duration) for p in POLICIES),
        root_seed=803414,
        calibration_s=4.0,
        epoch_s=duration,
        prediction_options=Options(
            duration_ns=max(NS, int(duration * NS)),
            drain_ns=NS,
            repetitions=4,
            max_events=20_000,
            max_workflows=500,
        ),
    )
    if study.slot_count * study.slot_wall_s > study.fixture_cap_s:
        raise ValueError("hard slot budget exceeds formal fixture budget")
    return Manifest(
        study=study,
        implementation_revision=git("rev-parse", "HEAD"),
        protocol_document_sha256=digest(Path("research/CONTROLLER_EVALUATION.md")),
    )


def verify_freeze(manifest: Manifest, receipt: Freeze | None) -> None:
    if (
        not receipt
        or receipt.approved != GATES
        or receipt.protocol_digest != config_hash(manifest.study)
        or receipt.benchmark_manifest_digest != config_hash(manifest)
        or receipt.implementation_revision != manifest.implementation_revision
        or receipt.analysis_revision != manifest.implementation_revision
    ):
        raise ValueError(
            "formal controller study requires separate matching scientific approval"
        )


def seed(study: Study, *coordinates: str) -> int:
    return derive_seed(study.root_seed, "workload", STUDY, study.mode, *coordinates)


def configured(
    base: ExperimentConfig, condition: Condition, root_seed: int
) -> ExperimentConfig:
    services = tuple(
        service.model_copy(update={"worker_count": 1})
        if condition == "reduced"
        and (
            base.simulation.backend_id == "support-api"
            and service.shared_pool is not None
            or base.simulation.backend_id == "engineering-inference"
            and service.service_id == "inference"
        )
        else service
        for service in base.simulation.services
    )
    return base.model_copy(
        update={
            "seed": root_seed,
            "simulation": base.simulation.model_copy(update={"services": services}),
        }
    )


def public_observation(
    folder: Path, population: int, duration: float, *, available_ns: int | None = None
) -> Observation:
    public = PublicTrace.model_validate_json(
        (folder / "observations.json").read_bytes()
    )
    window = Summary.model_validate_json((folder / "summary.json").read_bytes())
    fixture_cases(public)
    if (
        public.run_id != window.run_id
        or len({r.request_id for r in public.requests}) != len(public.requests)
        or window.stop_ns - window.start_ns != int(duration * NS)
        or window.offered != len(public.workflows) + window.dropped
        or Counter(r.outcome for r in public.requests) != window.request_counts
        or Counter(w.outcome for w in public.workflows) != window.workflow_counts
    ):
        raise ValueError("inconsistent public fixture accounting")
    previous: dict[int, int] = {}
    for w in sorted(public.workflows, key=lambda row: row.start_ns):
        if not (
            0 <= w.agent_id < population
            and window.start_ns <= w.start_ns < window.stop_ns
            and previous.get(w.agent_id, 0)
            <= w.start_ns
            <= w.end_ns
            <= window.drain_end_ns
        ):
            raise ValueError("invalid closed loop workflow chronology")
        previous[w.agent_id] = w.end_ns
    cutoff = window.stop_ns + NS
    terminal = [
        w for w in public.workflows if w.outcome != "incomplete" and w.end_ns <= cutoff
    ]
    latency = [(w.end_ns - w.start_ns) / 1e6 for w in terminal]
    failures = sum(w.outcome == "failed" for w in terminal)
    timeouts = sum(r.outcome == "timeout" for r in public.requests)
    return Observation(
        cohort=window.run_id,
        origin="measured_local",
        start_ns=window.start_ns,
        end_ns=window.stop_ns,
        available_ns=available_ns if available_ns is not None else monotonic_ns(),
        concurrency=population,
        successful=sum(
            w.outcome == "ok" and w.end_ns <= window.stop_ns for w in terminal
        ),
        completed=len(terminal),
        failures=failures,
        offered=window.offered,
        rejections=window.dropped,
        attempts=len(public.requests),
        timeouts=timeouts,
        workflow_timeouts=None if failures and timeouts else 0,
        mean_ms=fmean(latency) if latency else None,
        p95_ms=quantiles(latency)[1],
        valid=len(terminal) == len(public.workflows)
        and all(r.terminal_ns <= cutoff for r in public.requests),
    )


def collect(
    root: Path, cfg: ExperimentConfig, population: int, duration: float
) -> Slot:
    root.mkdir(parents=True)
    config_path = root / "config.json"
    write_record(config_path, cfg)
    command = [
        sys.executable,
        "-c",
        "from agentloadlab.cli import main; raise SystemExit(main())",
        "fixture",
        "run",
        str(config_path),
        "--concurrency",
        str(population),
        "--duration",
        str(duration),
        "--extended-closed-loop",
        "--output",
        str(root / "fixture"),
    ]
    started, utc = perf_counter_ns(), time_ns()
    directory = public_digest = summary_digest = error = None
    observation = None
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, check=True, timeout=WALL_SECONDS
        )
        (root / "fixture.log").write_text(result.stdout + result.stderr)
        path = Path(result.stdout.strip()).resolve()
        if path.parent.parent != (root / "fixture").resolve():
            raise ValueError("fixture artifact outside its registered slot")
        directory = str(path.relative_to(root.resolve()))
        run = RunManifest.model_validate_json((path / "manifest.json").read_bytes())
        if (
            run.status != "completed"
            or run.configuration_hash != config_hash(cfg)
            or str(run.run_id) != path.name
        ):
            raise ValueError("fixture configuration or run identity mismatch")
        public_digest = digest(path / "observations.json")
        summary_digest = digest(path / "summary.json")
        observation = public_observation(path, population, duration)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        error = f"{type(exc).__name__}: {exc}"
        if isinstance(exc, subprocess.CalledProcessError):
            (root / "fixture.log").write_text(exc.stderr or "")
    timing = SlotTiming(
        utc_start_ns=utc,
        utc_end_ns=time_ns(),
        monotonic_start_ns=started,
        monotonic_end_ns=perf_counter_ns(),
    )
    if not timing.valid(WALL_SECONDS):
        error = "fixture clock inconsistency or wall guard"
    slot = Slot(
        status="complete" if error is None else "invalid",
        configuration_digest=config_hash(cfg),
        directory=directory,
        public_digest=public_digest,
        summary_digest=summary_digest,
        observation=observation if error is None else None,
        timing=timing,
        reason=error,
    )
    write_record(root / "slot.json", slot)
    return slot


def calibrate(
    study: Study, directory: Path, slot: Slot, cfg: ExperimentConfig, batch_seed: int
) -> Calibration | None:
    obs = slot.observation
    if (
        not obs
        or not obs.valid
        or not slot.directory
        or obs.completed is None
        or obs.completed < 25
    ):
        return None
    trace = PublicTrace.model_validate_json(
        (directory / slot.directory / "observations.json").read_bytes()
    )
    dataset, selection = sample(
        fixture_cases(trace),
        25,
        batch_seed,
        obs.start_ns,
        obs.end_ns,
        obs.end_ns + NS,
    )
    result = Calibration(
        dataset_id=config_hash(dataset),
        available_ns=obs.available_ns,
        features=gray_features(dataset, controlled(cfg)),
        options=study.prediction_options,
        max_queries=6,
        max_decision_events=500_000,
    )
    write_record(directory / "selection.json", selection)
    write_record(directory / "calibration.json", result)
    return result


def execute(
    root: Path, manifest: Manifest, configs: Path, receipt: Freeze | None
) -> Report:
    study = manifest.study
    if study.mode == "formal":
        verify_freeze(manifest, receipt)
        if git("rev-parse", "HEAD") != manifest.implementation_revision or git(
            "status", "--porcelain"
        ):
            raise ValueError("formal run requires exact clean frozen source")
    elif receipt:
        raise ValueError("formal approval does not authorize development artifacts")
    root.mkdir(parents=True, exist_ok=False)
    write_record(root / "manifest.json", manifest)
    if receipt:
        write_record(root / "freeze.json", receipt)
    elapsed = 0.0
    inventory = {}

    def visit(address: str, cfg: ExperimentConfig, n: int, seconds: float) -> Slot:
        nonlocal elapsed
        if (
            elapsed + WALL_SECONDS > study.fixture_cap_s
            or bytes_used(root) + 8_000_000 > study.storage_cap_bytes
        ):
            raise ValueError("study resource guard prevents another slot")
        row = collect(root / address, cfg, n, seconds)
        elapsed += (
            max(
                row.timing.monotonic_end_ns - row.timing.monotonic_start_ns,
                row.timing.utc_end_ns - row.timing.utc_start_ns,
            )
            / NS
        )
        inventory[address] = digest(root / address / "slot.json")
        return row

    episodes = []
    blocks = [(top, b) for top in study.topologies for b in study.blocks]
    random_stream(seed(study, "block-order"), "workload", "controller").shuffle(blocks)
    for topology, block in blocks:
        base = load_config(configs / f"{topology}.json")
        if config_hash(base) != study.topologies[topology]:
            raise ValueError("registered configuration changed")
        key = f"{topology}.{block}"
        calibration_address = f"{key}/calibration"
        cfg = configured(base, "nominal", seed(study, key, "calibration"))
        slot = visit(calibration_address, cfg, 1, study.calibration_s)
        cal = calibrate(
            study, root / calibration_address, slot, cfg, seed(study, key, "sample")
        )
        policies = list(study.policy_settings)
        random_stream(
            seed(study, key, "policy-order"), "workload", "controller"
        ).shuffle(policies)
        for policy in policies:
            advisor, population = Advisor(policy, cal), 8
            rows = []
            for index, condition in enumerate(study.conditions):
                address = f"{key}/{policy.policy}/{index}"
                cfg = configured(base, condition, seed(study, key, "epoch", str(index)))
                slot = visit(address, cfg, population, study.epoch_s)
                decision, timing = advisor.decide(
                    Epoch(
                        time_ns=monotonic_ns(),
                        current=population,
                        observation=slot.observation,
                    )
                )
                row = Step(
                    condition=condition,
                    observation=slot.observation,
                    decision=decision,
                    timing=timing,
                )
                write_record(root / address / "decision.json", row)
                rows.append(row)
                if decision.proposed is not None:
                    population = decision.proposed
            episode = Episode(
                topology=topology,
                block=block,
                policy=policy.policy,
                rows=tuple(rows),
                metrics=evaluate(tuple(rows), policy),
            )
            write_record(root / key / policy.policy / "episode.json", episode)
            episodes.append(episode)
    raw, compressed = file_sizes(root)
    if len(inventory) != study.slot_count or compressed > study.storage_cap_bytes:
        raise ValueError("study slots or storage outside registered bounds")
    report = Report(
        manifest_digest=config_hash(manifest),
        mode=study.mode,
        episodes=tuple(episodes),
        slots=inventory,
        fixture_seconds=elapsed,
        raw_bytes=raw,
        compressed_bytes=compressed,
    )
    write_record(root / "report.json", report)
    return report


def inspect(root: Path) -> Report:
    manifest = Manifest.model_validate_json((root / "manifest.json").read_bytes())
    report = Report.model_validate_json((root / "report.json").read_bytes())
    if manifest.study.mode == "formal":
        verify_freeze(
            manifest, Freeze.model_validate_json((root / "freeze.json").read_bytes())
        )
    if (
        report.manifest_digest != config_hash(manifest)
        or len(report.slots) != manifest.study.slot_count
    ):
        raise ValueError("study identity or number of slots changed")
    for slot_address, expected_digest in report.slots.items():
        directory = root / slot_address
        if digest(directory / "slot.json") != expected_digest:
            raise ValueError("fixture slot record changed")
        slot = Slot.model_validate_json((directory / "slot.json").read_bytes())
        if slot.directory:
            path = directory / slot.directory
            if (
                digest(path / "observations.json") != slot.public_digest
                or digest(path / "summary.json") != slot.summary_digest
                or path.resolve().parent.parent != (directory / "fixture").resolve()
            ):
                raise ValueError("public observation artifacts changed")
            observation = slot.observation
            duration = (
                manifest.study.calibration_s
                if directory.name == "calibration"
                else manifest.study.epoch_s
            )
            if (
                observation
                and public_observation(
                    path,
                    observation.concurrency,
                    duration,
                    available_ns=observation.available_ns,
                )
                != observation
            ):
                raise ValueError("public observation disagrees with the saved cohort")
    expected_episodes = {
        (t, b, s.policy)
        for t in manifest.study.topologies
        for b in manifest.study.blocks
        for s in manifest.study.policy_settings
    }
    if (
        len(report.episodes) != len(expected_episodes)
        or {(ep.topology, ep.block, ep.policy) for ep in report.episodes}
        != expected_episodes
    ):
        raise ValueError("policy trajectory inventory disagrees")
    settings_by_policy = {s.policy: s for s in manifest.study.policy_settings}
    for ep in report.episodes:
        folder = root / f"{ep.topology}.{ep.block}"
        if (
            Episode.model_validate_json(
                (folder / ep.policy / "episode.json").read_bytes()
            )
            != ep
        ):
            raise ValueError("episode record changed")
        cal_path = folder / "calibration" / "calibration.json"
        cal = (
            Calibration.model_validate_json(cal_path.read_bytes())
            if cal_path.exists()
            else None
        )
        advisor = Advisor(settings_by_policy[ep.policy], cal)
        population = 8
        if len(ep.rows) != len(manifest.study.conditions):
            raise ValueError("policy trajectory is incomplete")
        for index, row in enumerate(ep.rows):
            address = folder / ep.policy / str(index)
            if (
                Step.model_validate_json((address / "decision.json").read_bytes())
                != row
            ):
                raise ValueError("decision record changed")
            slot = Slot.model_validate_json((address / "slot.json").read_bytes())
            if (
                row.condition != manifest.study.conditions[index]
                or row.decision.current != population
            ):
                raise ValueError("condition or applied fixture population disagrees")
            if row.observation != slot.observation or (
                row.observation and row.observation.concurrency != population
            ):
                raise ValueError("decision used different observation")
            expected, _ = advisor.decide(
                Epoch(
                    time_ns=row.decision.time_ns,
                    current=row.decision.current,
                    observation=row.observation,
                )
            )
            if expected != row.decision:
                raise ValueError("deterministic advisory replay disagrees")
            if row.decision.proposed is not None:
                population = row.decision.proposed
        if evaluate(ep.rows, settings_by_policy[ep.policy]) != ep.metrics:
            raise ValueError("assessment scores disagree")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("manifest", "rehearse", "formal", "inspect"))
    parser.add_argument("--root", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--configs", type=Path, default=Path("configs"))
    args = parser.parse_args()
    try:
        if args.action == "manifest":
            manifest = build("formal", args.configs)
            print(
                json.dumps(
                    {
                        "study_digest": config_hash(manifest.study),
                        "manifest_digest": config_hash(manifest),
                        "manifest": manifest.model_dump(mode="json"),
                        "slots": manifest.study.slot_count,
                    },
                    indent=2,
                )
            )
        elif args.root is None:
            raise ValueError("--root required")
        elif args.action == "inspect":
            print(inspect(args.root).model_dump_json(indent=2))
        else:
            mode: Mode = "formal" if args.action == "formal" else "development"
            receipt = (
                Freeze.model_validate_json(args.receipt.read_bytes())
                if args.receipt
                else None
            )
            execute(args.root, build(mode, args.configs), args.configs, receipt)
            print(args.root / "report.json")
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
