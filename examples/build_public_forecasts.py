"""Build the finite public playground from the dashboard's approved projections."""

import json
import shutil
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from zipfile import ZIP_DEFLATED, ZipFile

from agentloadlab import __version__
from agentloadlab.dashboard import (
    DATA,
    GRID,
    Override,
    Scenario,
    catalog,
    context,
    forecast,
    options,
    request_for,
    studies,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "frontend/site/generated"
SERVICES = {
    "invoice-inference": "llm",
    "invoice-erp": "erp",
    "invoice-shared": "api",
    "support-retrieval": "retrieval",
    "support-api": "shared-api",
    "engineering-inference": "inference",
    "engineering-tools": "metadata",
}
WORKERS = (1, 2, 3, 4, 6, 8)


def canonical(data):
    return json.dumps(
        data, separators=(",", ":"), sort_keys=True, allow_nan=False
    ).encode()


def validated(rows):
    rows = [row.copy() for row in rows]
    if tuple(row["n"] for row in rows) != GRID:
        raise ValueError("Missing or misordered operating points")
    for row in rows:
        row.pop("seconds")  # Wall time is outside the scientific result.
        if row["status"] not in {
            "predicted",
            "abstained",
            "guard_termination",
            "unsupported",
        }:
            raise ValueError(row["reasons"])
        if row["status"] != "predicted" and not row["reasons"]:
            raise ValueError("Unavailable point without explanation")
        for key in ("throughput", "mean", "p95"):
            value = row[key]
            if (value is None) == (row["status"] == "predicted") or (
                value is not None and value < 0
            ):
                raise ValueError(f"Invalid {key} at N={row['n']}")
    return rows


def generate(key, service):
    demo = catalog()["demos"][key]
    base = Scenario(topology=key, grid=GRID, method="B3", size=25)
    config, features = context(base)
    request = request_for(base, features, options())
    if (
        features.regime != "gray"
        or features.dataset.origin != "simulated"
        or request.replay_timing != "declared"
        or request.simulation.seed != 9017
    ):
        raise ValueError("Unexpected calibration or replay settings")
    limit = next(d for d in features.declared if d.service == service)
    initial = next(
        s.worker_count for s in config.simulation.services if s.service_id == service
    )
    if initial != limit.workers or initial not in WORKERS:
        raise ValueError("Baseline worker declaration mismatch")
    curves = {}
    baseline = validated(demo["initial"]["baseline"])
    for workers in WORKERS:
        override = Override(target=service, kind="workers", value=workers)
        spec = (
            base
            if workers == initial
            else Scenario(
                topology=key, grid=GRID, method="B3", size=25, overrides=(override,)
            )
        )
        result = forecast(spec)
        if canonical(validated(result["baseline"])) != canonical(baseline):
            raise ValueError(f"Baseline changed for {key}")
        points = validated(result["scenario"])
        if workers == initial and (
            canonical(points) != canonical(baseline)
            or result["features_digest"] != demo["initial"]["features_digest"]
        ):
            raise ValueError("Baseline mismatch")
        curves[workers] = {
            "points": points,
            "digest": result["features_digest"],
            "capacity": result["capacity_context"],
            "settings": result["settings"],
        }
    return {
        "family": demo["family"],
        "label": demo["label"],
        "configuration": demo["configuration"],
        "service": service,
        "initialWorkers": initial,
        "poolCapacity": limit.shared_capacity,
        "curves": curves,
        "request": request.model_dump(mode="json"),
    }


def historical_example():
    """Project only published study descriptions and the independent ERP case."""
    reports = studies()["studies"]
    study = next(s for s in reports if s["id"] == "followup")
    point = next(
        p for p in study["points"] if p["n"] == 24 and p["topology"] == "invoice-erp"
    )
    if len(reports) != 4 or study["verdict"] != "NO-GO":
        raise ValueError("Review changed research evidence")
    return {
        "reports": [
            {k: s[k] for k in ("title", "design", "document")} for s in reports
        ],
        "verdict": study["verdict"],
        "measured": point["measured_p95"],
        "forecasts": {
            m: point["predictions"][f"{m}_gray"]["p95"] for m in ("B3", "B4")
        },
    }


def main():
    start = perf_counter()
    if set(SERVICES) != set(catalog()["demos"]) or GRID != (2, 4, 6, 8, 12, 16, 24, 32):
        raise ValueError("Review changed dashboard grid or catalog")
    demos = {key: generate(key, service) for key, service in SERVICES.items()}
    counts = Counter(
        p["status"]
        for d in demos.values()
        for c in d["curves"].values()
        for p in c["points"]
    )
    data = {
        "version": 1,
        "engine": __version__,
        "research": historical_example(),
        "families": catalog()["families"],
        "demos": demos,
        "grid": GRID,
        "workers": WORKERS,
        "catalogDigest": sha256((DATA / "catalog.json").read_bytes()).hexdigest(),
    }
    assets = OUTPUT / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    for path in [
        ROOT / "LICENSE",
        ROOT / "NOTICE",
        DATA / "THIRD_PARTY_LICENSES.txt",
        ROOT / "docs/videos/AgentLoadLab-demo-captioned.mp4",
        ROOT / "docs/images/dashboard-scenario.png",
    ]:
        shutil.copyfile(path, assets / path.name)
    brand = ROOT / "frontend/site/brand"
    # Keep the original public favicon URL working for cached pages.
    shutil.copyfile(brand / "favicon.svg", assets / "mark.svg")
    public_assets = {
        "scaleahead-ai.svg",
        "favicon.svg",
        "favicon.png",
        "apple-touch-icon.png",
        "social-preview.png",
    }
    kit_assets = public_assets | {
        "README.txt",
        "linkedin-company.png",
        "scaleahead-ai.png",
        "scaleahead-ai-dark.svg",
        "scaleahead-ai-dark.png",
        "scaleahead-ai-white.svg",
        "scaleahead-ai-white.png",
        "brain.svg",
        "brain.png",
        "brain-white.svg",
        "brain-white.png",
    }
    with ZipFile(assets / "scaleahead-ai-brand-kit.zip", "w", ZIP_DEFLATED) as kit:
        for name in sorted(kit_assets):
            kit.write(brand / name, name)
            if name in public_assets:
                shutil.copyfile(brand / name, assets / name)
    payload = canonical(data)
    temporary = OUTPUT / "forecasts.tmp"
    temporary.write_bytes(payload)
    temporary.replace(OUTPUT / "forecasts.json")
    print(
        f"{sum(counts.values())} points {dict(counts)} in {perf_counter() - start:.2f}s; SHA256 {sha256(payload).hexdigest()}"
    )


if __name__ == "__main__":
    main()
