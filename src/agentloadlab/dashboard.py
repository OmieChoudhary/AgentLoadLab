"""Loopback-only dashboard adapters over the existing prediction contracts."""

import argparse
import ipaddress
import json
import re
import webbrowser
from collections.abc import Callable
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
from pathlib import Path
from threading import BoundedSemaphore
from typing import Any, Literal, Self

from pydantic import Field, ValidationError, model_validator

from .advisor import Advisor, Calibration, Epoch, Observation, Policy, Settings
from .advisor_cli import Result as AdvisorResult
from .config import config_hash
from .estimators.stochastic import Options
from .evaluation import Criteria, Dataset, Features, Load, Size
from .evidence_report import EvidenceReport, assemble
from .prediction_runs import Entry, Report, Request, compute
from .scenarios import SUPPORTED, UNITS, Factor, Kind, Space, apply, evidence_gaps
from .schemas import Contract, ExperimentConfig, Id, SLODefinition
from .simulation.workflows import WorkflowSimulation
from .simulation.workload import Workload
from .structural import Findings
from .uncertainty import Sensitivity

DATA = Path(__file__).with_name("dashboard_data")
WEB = Path(__file__).with_name("dashboard_web")
BODY_LIMIT = 1_000_000
RESPONSE_LIMIT = 3_000_000
GRID = (2, 4, 6, 8, 12, 16, 24, 32)
NS = 10**9
FIELD_LIMITS: dict[str, tuple[float, float]] = {
    "workers": (1, 64),
    "holding_time_ns": (100_000, NS),
    "shared_capacity": (1, 64),
    "queue_limit": (0, 1024),
    "rate_per_s": (1, 10_000),
    "think_ns": (0, NS),
}


class Override(Contract):
    target: Id
    kind: Kind
    value: int | float

    @model_validator(mode="after")
    def bounds(self) -> Self:
        limits = FIELD_LIMITS.get(self.kind)
        if not limits or not limits[0] <= self.value <= limits[1]:
            raise ValueError("Adjustment exceeds the supported dashboard range.")
        return self


class Scenario(Contract):
    topology: Id
    size: Size = 25
    method: Literal["B0", "B1", "B2", "B3", "B4"] = "B3"
    grid: tuple[int, ...] = Field(min_length=1, max_length=8)
    p95_limit_ms: float | None = Field(default=180, ge=1, le=10_000)
    overrides: tuple[Override, ...] = Field(default=(), max_length=8)

    @model_validator(mode="after")
    def limits(self) -> Self:
        if (
            tuple(sorted(set(self.grid))) != self.grid
            or not 1 <= self.grid[0] <= self.grid[-1] <= 32
        ):
            raise ValueError(
                "Use 1–8 distinct increasing concurrency values between 1 and 32."
            )
        if len({(o.kind, o.target) for o in self.overrides}) != len(self.overrides):
            raise ValueError("Duplicate adjustments.")
        return self


class AdviceInput(Contract):
    scenario: Scenario
    current: int = Field(ge=1, le=32)
    policy: Policy = "C3"
    headroom_ms: float = Field(default=15, ge=0, le=1000)
    max_change: int = Field(default=4, ge=1, le=16)
    prior_windows: int = Field(default=1, ge=1, le=2)
    cooldown_ms: int = Field(default=0, ge=0, le=10_000)
    withhold_tail: bool = False
    fixed_concurrency: int | None = Field(default=None, ge=1, le=32)


class InspectorInput(Contract):
    kind: Literal[
        "features",
        "dataset",
        "prediction",
        "bootstrap",
        "structural",
        "evidence",
        "advisor",
    ]
    artifact: dict[str, Any]


@lru_cache(maxsize=1)
def catalog() -> dict[str, Any]:
    return json.loads((DATA / "catalog.json").read_bytes())  # type: ignore[no-any-return]


def context(spec: Scenario) -> tuple[ExperimentConfig, Features]:
    item = catalog()["demos"].get(spec.topology)
    if item is None or str(spec.size) not in item["datasets"]:
        raise ValueError("Unknown bundled topology or calibration size.")
    return (
        ExperimentConfig.model_validate_json(json.dumps(item["configuration"])),
        Features.model_validate_json(json.dumps(item["datasets"][str(spec.size)])),
    )


def options() -> Options:
    return Options(
        seed=9017,
        repetitions=4,
        duration_ns=NS,
        drain_ns=NS,
        max_events=25_000,
        max_workflows=500,
    )


def criteria(limit: float) -> Criteria:
    return Criteria(
        slo=SLODefinition(
            latency_percentile=0.95,
            latency_limit_ms=limit,
            error_rate_limit=0.01,
            quality_floor=0,
        ),
        timeout_limit=0.01,
        admission_rejection_limit=0.01,
        violation_probability=0.25,
        min_window_ns=500_000_000,
        min_completed=5,
        min_repetitions=1,
        max_backlog_growth_per_s=None,
    )


def features_for(
    spec: Scenario, features: Features, opt: Options
) -> tuple[Features, Options]:
    if not spec.overrides:
        return features, opt
    factors = tuple(
        Factor(
            key=f"a{i}",
            target=o.target,
            kind=o.kind,
            unit=UNITS[o.kind],
            values=(o.value,),
            assumption="User-selected hypothetical dashboard override.",
        )
        for i, o in enumerate(spec.overrides)
    )
    row = {f.key: o.value for f, o in zip(factors, spec.overrides, strict=True)}
    projected, updates = apply(
        features,
        Space(method="explicit", factors=factors, cases=(row,)),
        row,
        spec.method,
    )
    return projected, Options.model_validate({**opt.model_dump(), **updates})


def request_for(spec: Scenario, features: Features, opt: Options) -> Request:
    data = features.dataset
    sim = opt.model_copy(update={"repetitions": 1}) if spec.method == "B3" else opt
    return Request(
        action="sweep",
        methods=(spec.method,),
        targets=tuple(Load(concurrency=n) for n in spec.grid),
        features_digest=config_hash(features),
        origin=data.origin,
        regime=features.regime,
        sources=data.size,
        censored=sum(w.outcome in (None, "incomplete") for w in data.workflows),
        reference_concurrency=data.reference_concurrency,
        window_ns=data.measurement_duration_ns,
        cutoff_ns=data.cutoff_ns,
        declarations=tuple(f"{d.service}/{d.source}" for d in features.declared),
        criteria=criteria(spec.p95_limit_ms) if spec.p95_limit_ms is not None else None,
        simulation=sim if spec.method in ("B3", "B4") else None,
        replay_timing="declared",
        holds=tuple(
            d.service for d in features.declared if d.holding_time_ns is not None
        )
        if spec.method in ("B1", "B2")
        else (),
    )


def point(entry: Entry, req: Request) -> dict[str, Any]:
    p = entry.prediction
    replay, mc = p.replay, p.monte_carlo
    cap = req.simulation.max_workflows if req.simulation else None
    exhausted = cap is not None and (
        (replay is not None and replay.offered >= cap)
        or (mc is not None and any(r.counts["offered"] >= cap for r in mc.repetitions))
    )
    return {
        "n": p.target.concurrency,
        "throughput": None
        if exhausted or entry.throughput_kind == "bound"
        else p.throughput_per_s,
        "bound": p.throughput_per_s if entry.throughput_kind == "bound" else None,
        "mean": None if exhausted else p.mean_ms,
        "p95": None if exhausted else p.p95_ms,
        "status": "guard_termination"
        if exhausted or (entry.guarded and p.status in ("failed", "abstained"))
        else p.status,
        "reasons": (*p.reasons, "offer_budget_exhausted") if exhausted else p.reasons,
        "slo": entry.verdict(req),
        "candidates": p.candidates,
        "assumptions": p.assumptions,
        "limitations": p.validity_limits,
        "pressure": {
            k.removesuffix(".utilization"): v.mean
            for k, v in mc.variation.items()
            if v and k.endswith(".utilization")
        }
        if mc
        else {},
        "seconds": entry.seconds,
    }


def run_curve(
    spec: Scenario, features: Features, opt: Options
) -> tuple[Report, list[dict[str, Any]]]:
    req = request_for(spec, features, opt)
    report = compute(req, features)
    return report, [point(entry, req) for entry in report.entries]


def forecast(spec: Scenario) -> dict[str, Any]:
    _, base = context(spec)
    opt = options()
    modified, mod_options = features_for(spec, base, opt)
    _, baseline = run_curve(spec, base, opt)
    _, scenario = (
        run_curve(spec, modified, mod_options) if spec.overrides else (None, baseline)
    )
    bound_spec = spec.model_copy(update={"method": "B1", "grid": (spec.grid[0],)})
    req = request_for(bound_spec, modified, mod_options)
    bound = compute(req, modified).entries[0].prediction
    return {
        "schema_version": "1.0",
        "evidence": "analytical bound from simulated calibration"
        if spec.method == "B1"
        else "conditional forecast from simulated calibration",
        "scenario_basis": "hypothetical declarations"
        if spec.overrides
        else "bundled declarations",
        "settings": spec.model_dump(mode="json"),
        "features_digest": config_hash(modified),
        "baseline": baseline,
        "scenario": scenario,
        "capacity_context": {
            "candidates": bound.candidates,
            "bound": bound.throughput_per_s,
            "reasons": bound.reasons,
        },
    }


def synthetic_observation(
    cfg: ExperimentConfig, form: AdviceInput, index: int
) -> Observation:
    # Independent nominal simulation. Scenario changes are visible only to the predictor.
    run = WorkflowSimulation(
        cfg.model_copy(update={"seed": cfg.seed + index}),
        Workload(
            concurrency=form.current,
            duration_ns=NS,
            drain_ns=NS,
            max_workflows=500,
            max_events=25_000,
        ),
    ).run()
    counts, latency = run["counts"], run["latency"]
    start = 2 * index * NS
    return Observation(
        cohort=f"dashboard-demo-{index}",
        origin="simulated",
        start_ns=start,
        end_ns=start + NS,
        available_ns=start + 2 * NS,
        concurrency=form.current,
        successful=counts["measurement_successes"],
        completed=sum(
            counts[key] for key in ("successful", "failed", "timed_out", "cancelled")
        ),
        offered=counts["offered"],
        failures=counts["failed"],
        rejections=counts["rejected"],
        attempts=run["attempts"],
        timeouts=counts["attempt_timed_out"],
        workflow_timeouts=counts["timed_out"],
        mean_ms=latency["mean_ns"] / 1e6 if latency["mean_ns"] is not None else None,
        p95_ms=latency["p95_ns"] / 1e6
        if not form.withhold_tail and latency["p95_ns"] is not None
        else None,
        valid=run["termination"] == "horizon"
        and counts["incomplete"] == 0
        and counts["offered"] < 500,
    )


def advise(form: AdviceInput) -> dict[str, Any]:
    spec = form.scenario
    if spec.p95_limit_ms is None:
        raise ValueError("Declare a P95 objective before requesting advice.")
    if form.current not in spec.grid:
        raise ValueError("Current concurrency must be in the scenario grid.")
    cfg, base = context(spec)
    method = "B4" if form.policy == "C4" else "B3"
    modified, opt = features_for(
        spec.model_copy(update={"method": method}), base, options()
    )
    settings = Settings(
        policy=form.policy,
        minimum=1,
        maximum=32,
        grid=spec.grid,
        max_up=form.max_change,
        max_down=form.max_change,
        increase=form.max_change,
        fixed=(form.fixed_concurrency or form.current) if form.policy == "C0" else None,
        freshness_ns=15 * NS,
        cooldown_ns=form.cooldown_ms * 1_000_000,
        reactive_headroom_ms=form.headroom_ms,
        forecast_headroom_ms=form.headroom_ms,
        criteria=criteria(spec.p95_limit_ms),
    )
    calibration = Calibration(
        dataset_id=config_hash(base.dataset),
        available_ns=0,
        features=modified,
        options=opt,
    )
    advisor = Advisor(settings, calibration)
    records = []
    for index in range(form.prior_windows):
        observation = synthetic_observation(cfg, form, index)
        d, timing = advisor.decide(
            Epoch(
                time_ns=observation.available_ns,
                current=form.current,
                observation=observation,
            )
        )
        records.append(
            {
                "observation": observation.model_dump(mode="json"),
                "decision": d.model_dump(mode="json"),
                "timing": timing.model_dump(mode="json"),
            }
        )
    return {
        "evidence": "Simulated nominal runtime observations. Advice only.",
        "records": records,
    }


FORMATS: dict[str, type[Contract]] = {
    "features": Features,
    "dataset": Dataset,
    "prediction": Report,
    "bootstrap": Sensitivity,
    "structural": Findings,
    "evidence": EvidenceReport,
    "advisor": AdvisorResult,
}


def inspect_artifact(form: InspectorInput) -> dict[str, Any]:
    artifact = FORMATS[form.kind].model_validate_json(
        json.dumps(form.artifact, allow_nan=False)
    )
    summary: dict[str, Any] = {
        "schema_version": artifact.schema_version,
        "kind": form.kind,
        "digest": config_hash(artifact),
    }
    dataset = artifact.dataset if isinstance(artifact, Features) else artifact
    if isinstance(dataset, Dataset):
        attempts = [a for w in dataset.workflows for a in w.attempts]
        summary.update(
            origin=dataset.origin,
            regime=artifact.regime
            if isinstance(artifact, Features)
            else "observations only",
            workflow_count=dataset.size,
            distinct_workflows=len({w.workflow for w in dataset.workflows}),
            window_ns=dataset.measurement_duration_ns,
            cutoff_ns=dataset.cutoff_ns,
            attempts=len(attempts),
            timed_attempts=sum(
                a.sent_ns is not None and a.end_ns is not None for a in attempts
            ),
            dependency_edges=sum(len(a.parents) for a in attempts),
            parallel_joins=sum(len(a.parents) > 1 for a in attempts),
            branch_decisions=sum(
                n.kind == "branch" for w in dataset.workflows for n in w.nodes
            ),
            retry_attempts=sum(a.number > 1 for a in attempts),
            censoring=sum(w.outcome in (None, "incomplete") for w in dataset.workflows),
            declarations=[d.model_dump(mode="json") for d in artifact.declared]
            if isinstance(artifact, Features)
            else [],
            missing=evidence_gaps(artifact)
            if isinstance(artifact, Features)
            else ("resource and regime declarations not supplied with the dataset",),
        )
        summary["limitation"] = (
            "Recorded dependency edges describe observable attempts. Unrecorded edges and backend capacity may be unidentified."
        )
    elif isinstance(artifact, Report):
        summary["qualification"] = assemble(artifact).model_dump(mode="json")
    elif isinstance(artifact, EvidenceReport):
        summary["qualification"] = artifact.model_dump(mode="json")
    elif isinstance(artifact, Sensitivity):
        summary["bootstrap"] = {
            "interpretation": artifact.interpretation,
            "requested": artifact.requested,
            "groups": len(artifact.group_sizes),
            "sources": artifact.sources,
            "guards": artifact.guards,
            "abstentions": artifact.abstentions,
            "failures": artifact.failures,
            "metrics": {
                k: {
                    "lower": m.lower,
                    "upper": m.upper,
                    "valid": m.valid,
                    "status": m.status,
                }
                for k, m in artifact.metrics.items()
            },
        }
        summary["validated"] = artifact.model_dump(mode="json")
    elif isinstance(artifact, Findings):
        summary["structural"] = {
            "scenarios": len(artifact.assignments),
            "grid_points": len(artifact.points),
            "crossing": artifact.crossing,
        }
        summary["validated"] = artifact.model_dump(mode="json")
    else:
        summary["validated"] = artifact.model_dump(mode="json")
    return summary


@lru_cache(maxsize=1)
def studies() -> dict[str, Any]:
    return json.loads((DATA / "studies.json").read_bytes())  # type: ignore[no-any-return]


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int]) -> None:
        self.dashboard_host = address[0]
        self._requests = BoundedSemaphore(8)
        self.compute_slot = BoundedSemaphore(1)
        super().__init__(address, Handler)

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self._requests.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._requests.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._requests.release()


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 5

    def local_hosts(self) -> set[str]:
        p = self.server.server_port
        return {f"localhost:{p}", f"{self.server.dashboard_host}:{p}"}

    def send_payload(self, status: int, data: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        )
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def json_response(self, status: int, value: Any) -> None:
        data = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
        if len(data) > RESPONSE_LIMIT:
            status, data = 413, b'{"error":"Response exceeds the dashboard limit."}'
        self.send_payload(status, data, "application/json; charset=utf-8")

    def acceptable(self) -> bool:
        if self.headers.get("Host") not in self.local_hosts():
            self.json_response(403, {"error": "Use the local dashboard address."})
            return False
        origin = self.headers.get("Origin")
        if (origin and origin != f"http://{self.headers['Host']}") or self.headers.get(
            "Sec-Fetch-Site"
        ) == "cross-site":
            self.json_response(403, {"error": "Cross-origin requests are disabled."})
            return False
        return True

    def do_GET(self) -> None:
        if not self.acceptable():
            return
        path = self.path.split("?", 1)[0]
        if path == "/api/bootstrap":
            self.json_response(
                200,
                {k: v for k, v in catalog().items() if k != "demos"}
                | {
                    "demos": {
                        k: {name: v for name, v in item.items() if name != "datasets"}
                        for k, item in catalog()["demos"].items()
                    },
                    "controls": {
                        name: sorted(values & FIELD_LIMITS.keys())
                        for name, values in SUPPORTED.items()
                    },
                    "ranges": FIELD_LIMITS,
                },
            )
            return
        if path == "/api/studies":
            self.json_response(200, studies())
            return
        if path.startswith("/api/examples/"):
            example = path.removeprefix("/api/examples/")
            match = re.fullmatch(r"calibration-([a-z-]+)-(10|25)", example)
            if match:
                demo = catalog()["demos"].get(match[1])
                if demo and match[2] in demo["datasets"]:
                    self.json_response(200, demo["datasets"][match[2]])
                    return
            if example in catalog()["examples"]:
                self.send_payload(
                    200,
                    (DATA / f"example-{example}.json").read_bytes(),
                    "application/json",
                )
                return
        if path.startswith("/api/documents/"):
            name = path.removeprefix("/api/documents/")
            if name in studies()["documents"]:
                self.send_payload(
                    200, (DATA / f"{name}.md").read_bytes(), "text/plain; charset=utf-8"
                )
                return
        if path == "/" or re.fullmatch(r"/assets/[a-zA-Z0-9._-]+|/mark\.svg", path):
            file = WEB / ("index.html" if path == "/" else path.lstrip("/"))
            if file.is_file():
                self.send_payload(
                    200,
                    file.read_bytes(),
                    guess_type(file.name)[0] or "application/octet-stream",
                )
                return
        self.json_response(404, {"error": "Dashboard resource not found."})

    def do_POST(self) -> None:
        if not self.acceptable():
            return
        routes: dict[str, tuple[type[Contract], Callable[[Any], dict[str, Any]]]] = {
            "/api/forecast": (Scenario, forecast),
            "/api/advise": (AdviceInput, advise),
            "/api/inspect": (InspectorInput, inspect_artifact),
        }
        if self.path not in routes:
            self.json_response(404, {"error": "Unknown dashboard operation."})
            return
        if self.headers.get_content_type() != "application/json" or self.headers.get(
            "Transfer-Encoding"
        ):
            self.json_response(415, {"error": "Supply a bounded JSON document."})
            return
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,7}", length) or not 0 < int(length) <= BODY_LIMIT:
            self.json_response(413, {"error": "JSON limit is 1 MB."})
            return
        model, action = routes[self.path]
        try:
            value = model.model_validate_json(self.rfile.read(int(length)))
            if not self.server.compute_slot.acquire(blocking=False):
                self.json_response(
                    429,
                    {
                        "error": "A local forecast is already running. Try again when it finishes."
                    },
                )
                return
            try:
                result = action(value)
            finally:
                self.server.compute_slot.release()
            self.json_response(200, result)
        except ValidationError as exc:
            item = exc.errors(
                include_input=False, include_context=False, include_url=False
            )[0]
            self.json_response(
                422,
                {
                    "error": f"Invalid input at {'.'.join(map(str, item['loc'])) or 'document'}: {item['msg']}"
                },
            )
        except (ValueError, RecursionError) as exc:
            self.json_response(422, {"error": str(exc)[:240]})
        except TimeoutError:
            self.json_response(408, {"error": "Request body timed out."})
        except (OSError, RuntimeError, KeyError, TypeError):
            self.json_response(
                500, {"error": "The local operation could not complete."}
            )


def serve(args: argparse.Namespace) -> int:
    host = "127.0.0.1" if args.host == "localhost" else args.host
    address = ipaddress.ip_address(host)
    if address.version != 4 or not address.is_loopback:
        raise ValueError("Dashboard serving is limited to IPv4 loopback.")
    if not 0 <= args.port <= 65535:
        raise ValueError("Port must be 0–65535.")
    if not (WEB / "index.html").is_file() or not (DATA / "catalog.json").is_file():
        raise ValueError(
            "Dashboard assets are missing. Rebuild using docs/DASHBOARD.md."
        )
    with Server((host, args.port)) as server:
        url = f"http://{host}:{server.server_port}/"
        print(f"AgentLoadLab dashboard at {url}", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever(poll_interval=0.2)
        except KeyboardInterrupt:
            pass
    return 0
