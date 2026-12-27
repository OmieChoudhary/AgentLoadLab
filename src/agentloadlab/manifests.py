"""Atomic local manifest store for macOS and Linux."""

import fcntl
import os
import platform
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, Field, NonNegativeInt, model_validator

from . import __version__
from .config import FoundationError, config_hash
from .schemas import Contract, ExperimentConfig, Id

Status = Literal["created", "running", "completed", "failed", "interrupted"]


class ManifestError(FoundationError):
    """Invalid run lifecycle operation."""


class RunManifest(Contract):
    run_id: UUID
    experiment_id: Id
    configuration_hash: Id
    root_seed: NonNegativeInt
    software_version: str
    git_commit: str | None
    git_dirty: bool | None
    python_version: str
    platform: str
    created_at: AwareDatetime
    started_at: AwareDatetime | None = None
    completed_at: AwareDatetime | None = None
    status: Status = "created"
    artifact_digests: dict[str, str] = Field(default_factory=dict)
    artifact_paths: tuple[str, ...] = ()
    failure_code: Id | None = None

    @model_validator(mode="after")
    def lifecycle(self) -> Self:
        if (self.started_at is None) != (self.status == "created"):
            raise ValueError("inconsistent start timestamp")
        if (self.completed_at is not None) != (
            self.status in {"completed", "failed", "interrupted"}
        ):
            raise ValueError("inconsistent completion timestamp")
        if (self.failure_code is not None) != (self.status == "failed"):
            raise ValueError("failed runs require a failure code")
        if (
            self.started_at
            and self.started_at < self.created_at
            or self.completed_at
            and self.started_at
            and self.completed_at < self.started_at
        ):
            raise ValueError("unordered manifest timestamps")
        return self


def _git(repo: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", *args],
            cwd=repo,
            text=True,
            capture_output=True,
            timeout=5,
            check=False,
        )
        return out.stdout.strip() if out.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def write_record(path: Path, record: Contract) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        with temp.open("wb") as handle:
            handle.write(record.model_dump_json(indent=2).encode())
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def create_run(root: Path, config: ExperimentConfig, repo: Path) -> RunManifest:
    return create_record(root, config_hash(config), config.seed, repo)


def create_record(root: Path, digest: str, seed: int, repo: Path) -> RunManifest:
    status = _git(repo, "status", "--porcelain")
    record = RunManifest(
        run_id=uuid4(),
        experiment_id=digest,
        configuration_hash=digest,
        root_seed=seed,
        software_version=__version__,
        git_commit=_git(repo, "rev-parse", "--verify", "HEAD"),
        git_dirty=None if status is None else bool(status),
        platform=platform.system() + "-" + platform.machine(),
        python_version=platform.python_version(),
        created_at=datetime.now(UTC),
    )
    directory = root / digest / str(record.run_id)
    directory.mkdir(parents=True, exist_ok=False)
    write_record(directory / "manifest.json", record)
    return record


def transition(
    directory: Path,
    status: Status,
    *,
    digests: dict[str, str] | None = None,
    artifacts: tuple[str, ...] = (),
    failure_code: str | None = None,
) -> RunManifest:
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = directory / "manifest.json"
        current = RunManifest.model_validate_json(path.read_bytes())
        if not (
            (current.status == "created" and status == "running")
            or (
                current.status == "running"
                and status in {"failed", "completed", "interrupted"}
            )
        ):
            raise ManifestError(f"invalid transition {current.status} -> {status}")
        data = current.model_dump()
        now = datetime.now(UTC)
        data.update(status=status, failure_code=failure_code, artifact_paths=artifacts)
        if digests is not None:
            data["artifact_digests"] = digests
        data["started_at" if status == "running" else "completed_at"] = now
        result = RunManifest.model_validate(data)
        write_record(path, result)
        return result
