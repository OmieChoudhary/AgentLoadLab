"""Strict JSON input and canonical SHA-256 experiment identity."""

import hashlib
import json
from pathlib import Path

from pydantic import ValidationError

from .schemas import Contract, ExperimentConfig


class FoundationError(Exception):
    """Base for operational foundation errors."""


class ConfigurationError(FoundationError):
    """Unreadable or invalid experiment configuration."""


def load_config(path: Path) -> ExperimentConfig:
    try:
        return ExperimentConfig.model_validate_json(path.read_bytes())
    except (OSError, ValidationError) as exc:
        raise ConfigurationError(f"{path}: {exc}") from exc


def config_hash(config: Contract) -> str:
    data = json.dumps(
        config.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(data.encode()).hexdigest()
