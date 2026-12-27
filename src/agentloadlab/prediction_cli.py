"""Local predictions over approved projections. No reference or artifact lookup."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from textwrap import fill
from typing import Any

from pydantic import TypeAdapter

from .config import config_hash
from .estimators import METHODS, SIM
from .estimators.stochastic import Options
from .evaluation import Criteria, DeclaredLimit, Features, Load, WhiteModel
from .evidence_report import display as display_evidence
from .evidence_report import read as read_evidence
from .prediction_runs import Entry, Report, Request, alternatives, execute, inspect
from .scenarios import Design, Evidence, Space, evidence_gaps
from .simulation_cli import seconds
from .uncertainty import Bootstrap, GroupMap


def register(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    for action, description in (
        ("list", "show estimator capabilities"),
        ("inspect", "verify a saved prediction"),
        ("report", "qualify saved prediction evidence offline"),
        ("uncertainty", "refit on paired workflow or grouped bootstrap draws"),
        ("sensitivity", "compare finite hypothetical scenarios on a target or grid"),
        ("run", "query one estimator"),
        ("compare", "compare estimators at one point"),
        ("sweep", "evaluate an increasing load grid"),
    ):
        p = actions.add_parser(action, help=description)
        p.add_argument("--json", action="store_true")
        if action == "list":
            continue
        p.add_argument(
            "--detailed", action="store_true", help="show full typed diagnostics"
        )
        if action in ("inspect", "report"):
            p.add_argument("directory", type=Path)
            if action == "report":
                p.add_argument(
                    "--with-bootstrap", type=Path, action="append", default=[]
                )
            continue
        p.add_argument(
            "dataset", type=Path, help="approved features.json or its directory"
        )
        if action == "uncertainty":
            p.add_argument("--bootstrap-replicates", type=int, default=20)
            p.add_argument("--level", type=float, default=0.90)
            p.add_argument(
                "--method",
                choices=("workflow", "cluster", "hierarchical"),
                default="workflow",
                help="workflow assumes exchangeability",
            )
            p.add_argument("--groups", type=Path, help="calibration-only GroupMap JSON")
            p.add_argument("--retain-replicates", action="store_true")
            p.add_argument("--dry-run", action="store_true")
        if action == "sensitivity":
            p.add_argument(
                "--scenarios",
                type=Path,
                required=True,
                help="explicit, ofat or factorial Space JSON",
            )
            p.add_argument("--max-scenarios", type=int, default=64)
            p.add_argument("--event-budget", type=int, default=20000000)
            p.add_argument(
                "--bootstrap-run",
                type=Path,
                help="verified matching single-target uncertainty directory",
            )
            p.add_argument("--dry-run", action="store_true")
            axis_help = "supports comma-separated increasing points"
            p.add_argument("--concurrency-grid", dest="closed_grid", help=axis_help)
            p.add_argument("--arrival-rate-grid", dest="open_grid", help=axis_help)
        if action in ("run", "uncertainty", "sensitivity"):
            p.add_argument("--estimator", required=True, choices=METHODS)
        else:
            p.add_argument(
                "--estimators", default=",".join(METHODS), help="comma-separated IDs"
            )
        axis = p.add_mutually_exclusive_group(required=action != "sensitivity")
        suffix = "-grid" if action == "sweep" else ""
        axis.add_argument(
            "--concurrency" + suffix,
            dest="population",
            help="closed agents, comma-separated for sweeps",
        )
        axis.add_argument(
            "--arrival-rate" + suffix,
            dest="rate",
            help="open workflows/s, comma-separated for sweeps",
        )
        p.add_argument("--regime", choices=("black", "gray", "white"))
        p.add_argument(
            "--metadata", type=Path, help="explicit gray limits array or white model"
        )
        p.add_argument("--slo", type=Path, help="complete Criteria JSON")
        p.add_argument("--output", type=Path, default=Path("runs/prediction"))
        p.add_argument(
            "--model-timing", choices=("auto", "delay", "resource"), help="B4 only"
        )
        p.add_argument(
            "--replay-timing", choices=("observed", "declared"), help="B3 only"
        )
        p.add_argument("--arrival-mode", choices=("fixed", "poisson"))
        for key in ("duration", "warm-up", "drain", "think-time", "deadline"):
            p.add_argument("--" + key, type=float, help="virtual seconds for B3/B4")
        for key in (
            "seed",
            "repetitions",
            "max-workflows",
            "max-events",
            "admission-limit",
        ):
            p.add_argument(
                "--inner-repetitions"
                if action == "uncertainty" and key == "repetitions"
                else "--" + key,
                dest=key.replace("-", "_"),
                type=int,
                help="B4 only"
                if key == "repetitions"
                else "bootstrap root"
                if key == "seed" and action == "uncertainty"
                else "B3/B4",
            )


def _load(a: argparse.Namespace) -> Features:
    path: Path = a.dataset
    f = Features.model_validate_json(
        (path / "features.json" if path.is_dir() else path).read_bytes()
    )
    if a.metadata:
        if f.regime != "black" or a.regime not in ("gray", "white"):
            raise ValueError(
                "metadata requires black source features and explicit --regime gray or white"
            )
        raw = a.metadata.read_bytes()
        if a.regime == "gray":
            limits = TypeAdapter(tuple[DeclaredLimit, ...]).validate_json(raw)
            if not limits:
                raise ValueError("empty gray metadata")
            return Features(regime="gray", dataset=f.dataset, declared=limits)
        return Features(
            regime="white", dataset=f.dataset, model=WhiteModel.model_validate_json(raw)
        )
    if a.regime and a.regime != f.regime or f.regime == "white" and not a.regime:
        raise ValueError(
            "regime must match features, select white explicitly or supply --metadata"
        )
    return f


def _request(a: argparse.Namespace, f: Features) -> Request:
    methods = (
        (a.estimator,)
        if a.action in ("run", "uncertainty")
        else tuple(m.strip() for m in a.estimators.split(","))
    )
    if set(methods) - METHODS.keys():
        raise ValueError("unknown estimator, see predict list")
    supported = {k for m in methods for k in METHODS[m].options}
    for key in (*SIM, "model-timing", "replay-timing", "repetitions"):
        if key == "seed" and a.action == "uncertainty":
            continue
        if getattr(a, key.replace("-", "_")) is not None and key not in supported:
            raise ValueError(f"--{key} unsupported by selected methods")
    closed = a.population is not None
    if closed and a.arrival_mode or not closed and a.think_time is not None:
        raise ValueError(
            "arrival mode requires open load and think time requires closed load"
        )
    fields = (a.population if closed else a.rate).split(",")
    if len(fields) > 20:
        raise ValueError("maximum 20 operating points")
    targets = tuple(
        Load(concurrency=int(v)) if closed else Load(arrival_rate_per_s=float(v))
        for v in fields
    )
    opts: dict[str, Any] = {}
    for name, field in (
        ("duration", "duration_ns"),
        ("warm_up", "warmup_ns"),
        ("drain", "drain_ns"),
        ("think_time", "think_ns"),
        ("deadline", "deadline_ns"),
    ):
        v = getattr(a, name)
        if v is not None:
            opts[field] = seconds(v)
    for name in (
        "seed",
        "repetitions",
        "max_workflows",
        "max_events",
        "admission_limit",
    ):
        if getattr(a, name) is not None:
            opts[name] = getattr(a, name)
    if "B4" not in methods:
        opts.update(repetitions=1)
        opts.setdefault("duration_ns", f.dataset.measurement_duration_ns)
    sim = (
        Options(
            **opts, arrivals=a.arrival_mode or "fixed", timing=a.model_timing or "auto"
        )
        if supported
        else None
    )
    ds = f.dataset
    cfg = None
    if a.action == "uncertainty":
        groups = (
            GroupMap.model_validate_json(a.groups.read_bytes()).encode(config_hash(ds))
            if a.groups
            else ()
        )
        cfg = Bootstrap(
            method=a.method,
            groups=groups,
            replicates=a.bootstrap_replicates,
            level=a.level,
            seed=a.seed or 0,
            retain=a.retain_replicates,
        )
    if "B2" in methods:
        workers = sum(d.workers or 0 for d in f.declared)
        if f.model:
            workers += sum(service.worker_count for service in f.model.services)
        if workers * len(targets) * (cfg.replicates + 1 if cfg else 1) > 100_000:
            raise ValueError("B2 worker-grid computation limit exceeded")
    return Request(
        action=a.action,
        uncertainty=cfg,
        methods=methods,
        targets=targets,
        features_digest=config_hash(f),
        regime=f.regime,
        source_regime="black" if a.metadata else None,
        sources=ds.size,
        origin=ds.origin,
        censored=sum(w.outcome in (None, "incomplete") for w in ds.workflows),
        reference_concurrency=ds.reference_concurrency,
        window_ns=ds.measurement_duration_ns,
        cutoff_ns=ds.cutoff_ns,
        declarations=tuple(f"{d.service}/{d.source}" for d in f.declared)
        + ((f.model.source,) if f.model else ()),
        criteria=Criteria.model_validate_json(a.slo.read_bytes()) if a.slo else None,
        simulation=sim,
        replay_timing=a.replay_timing or "observed",
    )


def _hint(e: Entry) -> str:
    reasons = ", ".join(e.prediction.reasons)
    if e.error:
        return e.error
    if not reasons:
        return ""
    if "reference" in reasons:
        hint = "Supply an exhaustive reference window and known logical population."
    elif "shared" in reasons:
        hint = "Declare matching pool IDs and a shared permit count."
    elif "retry" in reasons or "branch" in reasons:
        hint = (
            "Supply a declared graph and policy or collect more decision opportunities."
        )
    elif "capacity" in reasons or "queue_parameters" in reasons or "worker" in reasons:
        hint = "Supply worker counts and intrinsic demand. Client latency can include waiting."
    elif "censor" in reasons:
        hint = "Collect complete follow-up without dropping unresolved cases."
    elif "guard" in reasons or "max_" in reasons:
        hint = "Reduce workload or revise the explicit event budget."
    else:
        hint = "Check declared inputs and model support."
    return reasons.replace("_", " ") + ". " + hint


def _summary(e: Entry, req: Request) -> dict[str, Any]:
    p = e.prediction
    bound = e.throughput_kind == "bound"
    s = req.simulation
    mode = METHODS[p.estimator].assumptions
    if p.estimator == "B3":
        mode += " / " + req.replay_timing
    if p.estimator == "B4" and s:
        mode += " / " + (p.assumptions[-1] if p.assumptions else s.timing)
    return {
        "estimator": p.estimator,
        "target": p.target.model_dump(),
        "status": p.status,
        "forecast_per_s": None if bound else p.throughput_per_s,
        "bound_per_s": p.throughput_per_s if bound else None,
        "mean_ms": p.mean_ms,
        "mean_kind": "observed"
        if bound
        else "modeled"
        if p.mean_ms is not None
        else None,
        "p50_ms": p.p50_ms,
        "p95_ms": p.p95_ms,
        "failure_rate": p.failure_rate,
        "timeout_rate": p.timeout_rate,
        "retry_amplification": p.retry_amplification,
        "candidates": p.candidates,
        "slo": e.verdict(req),
        "basis": mode,
        "hint": _hint(e),
        "limitations": p.validity_limits,
        "pressure": {
            k: v.mean if v else None
            for k, v in p.monte_carlo.variation.items()
            if k.endswith((".queue", ".utilization"))
        }
        if p.monte_carlo
        else None,
        "seconds": e.seconds,
    }


def _crossings(rows: list[dict[str, Any]], method: str) -> dict[str, Any]:
    points = [
        (r["target"]["concurrency"] or r["target"]["arrival_rate_per_s"], r["slo"])
        for r in rows
        if r["estimator"] == method
    ]
    passed = [x for x, v in points if v == "predicted_pass"]
    failed = [x for x, v in points if v == "predicted_failure"]
    state = "no_crossing"
    if passed and failed and max(passed) > min(failed):
        state = "non_monotone"
    elif len(passed) + len(failed) < len(points):
        state = "indeterminate"
    elif not failed:
        state = "right_censored"
    elif not passed:
        state = "left_censored"
    else:
        state = "bracketed"
    return {
        "state": state,
        "highest_passing": max(passed, default=None),
        "first_failure": min(failed, default=None),
    }


def _num(v: float | None, percent: bool = False) -> str:
    if v is None:
        return "-"
    return f"{v:.2%}" if percent else f"{v:.4g}"


def _design(a: argparse.Namespace, f: Features, req: Request) -> Request:
    space = Space.model_validate_json(a.scenarios.read_bytes())
    evidence = None
    if a.bootstrap_run:
        prior = inspect(a.bootstrap_run)
        old = prior.request
        u = prior.entries[0].sensitivity
        if (
            not u
            or old.features_digest != req.features_digest
            or old.methods != req.methods
            or old.targets != req.targets
            or old.criteria != req.criteria
            or old.simulation != req.simulation
            or old.replay_timing != req.replay_timing
        ):
            raise ValueError(
                "bootstrap evidence must match original features, target, estimator and execution settings"
            )
        metric = u.metrics["bound_per_s" if a.estimator == "B1" else "throughput_per_s"]
        evidence = Evidence(
            digest=config_hash(prior),
            groups=len(u.group_sizes) or None,
            requested=u.requested,
            valid_fraction=metric.valid / u.requested,
            abstention_fraction=u.abstention_rate,
            lower=metric.lower,
            upper=metric.upper,
            degenerate=metric.status == "degenerate",
            warnings=u.warnings,
        )
    design = Design(
        space=space,
        digest=config_hash(space),
        max_scenarios=a.max_scenarios,
        event_budget=a.event_budget,
        evidence=evidence,
        unknown=evidence_gaps(f),
        original_regime="black" if a.metadata else f.regime,
        fixed=tuple(
            f"{d.service}.{key}"
            for d in f.declared
            for key, v in d.model_dump().items()
            if key not in ("source", "service", "schema_version")
            and v is not None
            and v != ()
            and not any(
                k.target == (d.shared_pool if key == "shared_capacity" else d.service)
                and k.kind == key
                for k in space.factors
            )
        )
        + (("white model except explicit alternatives",) if f.model else ()),
        estimated={
            "B1": ("observed visits and response proxies unless demand specified",),
            "B2": ("observed visits and response proxies unless demand specified",),
            "B3": ("empirical workflow template mix",),
            "B4": ("eligible undeclared route frequencies and delay-only timings",),
        }.get(a.estimator, ()),
    )
    return Request.model_validate({**req.model_dump(), "design": design})


def _structural(report: Report) -> None:
    req = report.request
    d = req.design
    analysis = report.structural
    if not d or not analysis:
        return
    print(
        f"Hypothetical {d.space.method} | {req.methods[0]} | {d.space.count} scenarios | original {d.original_regime} | conditional {report.scenarios[0].request.regime}"
    )
    print("Fit", ", ".join(d.estimated))
    if d.fixed:
        print(fill("Fixed inputs " + ", ".join(d.fixed), 78))
    for f in d.space.factors:
        levels = ", ".join(map(str, f.levels[:6])) + (
            " ..." if len(f.levels) > 6 else ""
        )
        print(
            fill(
                f"  {f.key} {f.target}.{f.kind} [{levels}] {f.unit} | {f.assumption}",
                78,
            )
        )
    key = "bound_per_s" if req.methods[0] == "B1" else "throughput_per_s"
    print(f"Conditional {key} range in workflows/s | supported cases only")
    for i, (t, p) in enumerate(zip(req.targets, analysis.points, strict=True)):
        y = p.responses[key]
        z = y.scenarios
        label = f"N={t.concurrency}" if t.concurrency else f"{t.arrival_rate_per_s}/s"
        print(
            f"{label} [{_num(z.low)}, {_num(z.high)}] {z.valid}/{z.requested} | abstain {p.abstentions} errors {p.failures} guards {p.guards}"
        )
        print(
            f"  SLO {p.slo.state} | pass {p.slo.passes} fail {p.slo.failures} unknown {p.slo.unknown}"
        )
        print(
            "  Candidates",
            p.migration,
            " ".join(
                k + "=" + ("+".join(v) or "?")
                for k, v in list(p.candidates.items())[:6]
            ),
        )
        errors = [
            v.mcse
            for r in report.scenarios
            if (mc := r.entries[i].prediction.monte_carlo)
            and (v := mc.variation.get("throughput_per_s"))
            and v.mcse is not None
        ]
        if errors:
            print(
                f"  Throughput MCSE across {len(errors)} scenarios [{_num(min(errors))}, {_num(max(errors))}] workflows/s"
            )
        for e in y.ranked:
            print("  Peak change", e.factor, _num(e.peak_deviation), e.direction)
        if y.interaction is not None:
            print("  Interaction", _num(y.interaction))
        for name, fixed in y.fixing.items():
            print("  Worst remaining width", name, _num(fixed.worst))
    print(
        "Grid",
        analysis.crossing,
        "highest all-pass point",
        analysis.highest_all_pass or "-",
    )
    if d.unknown:
        print(fill("Original gaps | " + ", ".join(d.unknown), 78))
    reasons = sorted(
        {
            r
            for run in report.scenarios
            for entry in run.entries
            for r in entry.prediction.reasons
        }
    )
    if reasons:
        print(fill("Conditional limitations | " + ", ".join(reasons), 78))
    evi = d.evidence
    if evi:
        print(
            f"Conditional bootstrap [{_num(evi.lower)}, {_num(evi.upper)}] | {evi.valid_fraction:.0%} valid | {evi.abstention_fraction:.0%} abstained | groups {evi.groups or '-'}"
        )
        if evi.degenerate:
            print("Degenerate among valid estimates.")
        if evi.valid_fraction < 1:
            print("Insufficient support in some resamples.")
    print(
        "Finite alternatives only. Monte Carlo error is separate. No calibrated coverage."
    )


def _show(report: Report, folder: Path, a: argparse.Namespace) -> int:
    req = report.request
    rows = [_summary(e, req) for e in report.entries]
    crossings = (
        {m: _crossings(rows, m) for m in req.methods}
        if req.action == "sweep" and not req.design
        else {}
    )
    warnings = []
    if len(req.methods) > 1:
        warnings.append(
            "Different assumptions apply. Only B3/B4 use simulation controls."
        )
    if "B1" in req.methods:
        warnings.append("B1 reports a theoretical bound and observed mean latency.")
    if "B3" in req.methods and "B4" in req.methods and req.simulation:
        warnings.append(
            f"B3 timing {req.replay_timing}. B4 timing {req.simulation.timing}. Historical and generated retries can differ."
        )
    if req.design:
        warnings.append(
            "Baseline shown separately. Alternatives are hypothetical and unweighted. Ranges condition on supported scenarios and have no calibrated coverage."
        )
    if not req.criteria:
        warnings.append("No SLO criteria supplied. No pass or capacity inferred.")
    if a.json:
        print(
            json.dumps(
                {
                    **report.model_dump(mode="json"),
                    "directory": str(folder),
                    "outcome": report.outcome,
                    "summary": rows,
                    "crossings": crossings,
                    "warnings": warnings,
                },
                allow_nan=False,
            )
        )
    else:
        print(
            f"AgentLoadLab | {req.regime} | {req.sources} {req.origin} workflows | reference N {_num(req.reference_concurrency)} | censored {req.censored}"
        )
        print(fill("Declarations " + (", ".join(req.declarations) or "-"), 78))
        if req.simulation:
            s = req.simulation
            print(
                f"Seed {s.seed} | {s.duration_ns / 1e9:g} s measurement | {s.drain_ns / 1e9:g} s drain | {s.repetitions} repetitions"
            )
        for warning in warnings:
            print(warning)
        print("Target      ID   workflows/s          mean ms   P95 ms   status")
        notes = set()
        for row, e in zip(rows, report.entries, strict=True):
            p = e.prediction
            target = (
                f"N={p.target.concurrency}"
                if p.target.concurrency
                else f"{p.target.arrival_rate_per_s:g}/s"
            )
            kind = e.throughput_kind
            print(
                f"{target:<11} {p.estimator}   {_num(p.throughput_per_s):>8} {kind:<9} {_num(p.mean_ms):>8} {_num(p.p95_ms):>8}   {p.status}"
            )
            if req.design:
                if e.error or p.reasons:
                    print(fill(_hint(e), 78))
                continue
            print(
                f"  P50 {_num(p.p50_ms)} ms | fail {_num(p.failure_rate, True)} | timeout {_num(p.timeout_rate, True)} | amplification {_num(p.retry_amplification)}"
            )
            print(f"  {e.seconds * 1000:.2f} ms elapsed")
            if p.candidates or req.criteria:
                print(
                    "  Conditional SLO",
                    row["slo"],
                    "| candidates",
                    ", ".join(p.candidates) or "-",
                )
            if p.monte_carlo:
                mc = p.monte_carlo
                variation = mc.variation.get("throughput_per_s")
                print(
                    f"  Completed {mc.completed}/{mc.requested} | throughput MCSE {_num(variation.mcse if variation else None)} workflows/s"
                )
                for k, v in p.monte_carlo.variation.items():
                    if v and k.endswith((".utilization", ".queue")):
                        print(" ", k, _num(v.mean, k.endswith(".utilization")))
            if e.sensitivity and req.uncertainty:
                u = e.sensitivity
                cfg = req.uncertainty
                print(
                    f"Conditional bootstrap sensitivity range | {cfg.level:.1%} nominal | valid draws only"
                )
                print(
                    f"{cfg.method} | groups {len(u.group_sizes) or '-'} | B={u.requested} | inner R={req.simulation.repetitions if req.simulation else '-'} | seed {cfg.seed}"
                )
                print(
                    f"Abstentions {u.abstentions} | failures {u.failures} | guard stops {u.guards}"
                )
                for key, x in u.metrics.items():
                    if x.valid or x.point is not None:
                        print(
                            f"{key} {_num(x.point)} [{_num(x.lower)}, {_num(x.upper)}] {x.valid}/{u.requested} valid ({x.status})"
                        )
                if u.mean_inner_mcse is not None:
                    print(
                        "Mean inner throughput MCSE",
                        _num(u.mean_inner_mcse),
                        "workflows/s",
                    )
                for message in (*u.reasons, *u.warnings):
                    print(fill(message, 78))
            for note in [row["basis"], row["hint"], *p.validity_limits]:
                if note and note not in notes:
                    print(fill(note, 78, initial_indent="  ", subsequent_indent="  "))
                    notes.add(note)
        _structural(report)
        for m, c in crossings.items():
            print(
                m,
                c["state"],
                "highest pass",
                c["highest_passing"],
                "first failure",
                c["first_failure"],
            )
        if a.detailed:
            print(report.model_dump_json(indent=2))
        print("Artifacts", folder)
    return {"execution_error": 3, "guard_stop": 4}.get(report.outcome, 0)


def command(a: argparse.Namespace) -> int:
    try:
        if a.action == "list":
            registry = {
                k: {
                    field: value
                    for field, value in asdict(m).items()
                    if field != "predict"
                }
                for k, m in METHODS.items()
            }
            if a.json:
                print(json.dumps({"schema_version": "1.0", "estimators": registry}))
            else:
                for k, m in METHODS.items():
                    print(
                        f"{k} {m.name} v{m.version} | {', '.join(m.regimes)} | {', '.join(m.modes)}"
                    )
                    print(
                        f"  {m.inputs} → {m.outputs}\n  {m.assumptions}\n  Controls {', '.join(m.options) or '-'}"
                    )
            return 0
        if a.action == "inspect":
            return _show(inspect(a.directory), a.directory, a)
        if a.action == "report":
            evidence = read_evidence(a.directory, a.with_bootstrap)
            print(evidence.model_dump_json() if a.json else display_evidence(evidence))
            if a.detailed and not a.json:
                print(evidence.model_dump_json(indent=2))
            return evidence.exit_code
        f = _load(a)
        if a.action == "sensitivity":
            if (
                sum(
                    v is not None
                    for v in (a.population, a.rate, a.closed_grid, a.open_grid)
                )
                != 1
            ):
                raise ValueError("select one target or grid")
            a.population = a.population if a.population is not None else a.closed_grid
            a.rate = a.rate if a.rate is not None else a.open_grid
            a.estimators = a.estimator
            a.action = "sweep"
            req = _design(a, f, _request(a, f))
            alternatives(req, f)
            if a.dry_run:
                budget = req.scenario_plan()
                print(
                    json.dumps(budget)
                    if a.json
                    else "Upper budget | "
                    + " | ".join(f"{k} {v}" for k, v in budget.items())
                )
                return 0
        else:
            req = _request(a, f)
        if req.uncertainty and a.dry_run:
            plan = req.plan()
            print(
                plan.model_dump_json()
                if a.json
                else f"At most {plan.executions} executions, {plan.events} events, {plan.workflows} workflows"
            )
            return 0
    except (ValueError, OSError, OverflowError) as exc:
        print(exc, file=sys.stderr)
        return 2
    try:
        report, folder = execute(req, f, a.output)
        return _show(report, folder, a)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 3
