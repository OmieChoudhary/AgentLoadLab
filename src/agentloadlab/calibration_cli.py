"""Trusted offline builder. Only features.json is supplied to an estimator."""

import argparse
import json
from pathlib import Path

from pydantic import TypeAdapter

from .calibration import InsufficientData, measured, sample, simulated
from .evaluation import DeclaredLimit, Features, WhiteModel
from .manifests import write_record
from .splits import PARTITIONS, Group, SplitManifest, partition


def register(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    build = actions.add_parser(
        "build", help="select whole workflows at an explicit observation cutoff"
    )
    build.add_argument(
        "observable", type=Path, help="observations.json or workflows.jsonl"
    )
    build.add_argument(
        "--requests", type=Path, help="companion simulated requests.jsonl"
    )
    build.add_argument(
        "--origin", required=True, choices=("simulated", "measured_local")
    )
    build.add_argument("--size", required=True, type=int, choices=(5, 10, 25))
    build.add_argument(
        "--reference-concurrency",
        type=int,
        help="known population for an exhaustive closed window",
    )
    build.add_argument("--sampling-seed", required=True, type=int)
    for key in ("start", "end", "cutoff"):
        build.add_argument(
            f"--{key}-ns",
            type=int,
            required=True,
            help="absolute timestamp in source clock",
        )
    build.add_argument("--regime", default="black", choices=("black", "gray", "white"))
    build.add_argument(
        "--metadata",
        type=Path,
        help="independently declared limits (gray) or model (white)",
    )
    build.add_argument(
        "--split-manifest", type=Path, help="registered low-load run assignment"
    )
    build.add_argument(
        "--output", type=Path, required=True, help="new dataset directory"
    )
    build.add_argument(
        "--partition",
        choices=PARTITIONS,
        help="intended partition for registered support",
    )
    build.add_argument("--json", action="store_true")
    for action in ("inspect", "validate"):
        p = actions.add_parser(action)
        p.add_argument("features", type=Path, help="features.json")
        p.add_argument("--json", action="store_true")
    split = actions.add_parser(
        "split", help="partition an administrative JSON array of run groups"
    )
    split.add_argument("inventory", type=Path)
    split.add_argument("--seed", type=int, required=True)
    split.add_argument(
        "--output", type=Path, required=True, help="new split manifest file"
    )


def command(args: argparse.Namespace) -> int:
    if args.action == "split":
        groups = TypeAdapter(tuple[Group, ...]).validate_json(
            args.inventory.read_bytes()
        )
        manifest = partition(groups, args.seed)
        with args.output.open("x") as stream:
            stream.write(manifest.model_dump_json(indent=2))
        print(args.output)
        return 0
    if args.action in ("inspect", "validate"):
        features = Features.model_validate_json(args.features.read_bytes())
        data = {
            "status": "valid",
            "regime": features.regime,
            "size": features.dataset.size,
            "origin": features.dataset.origin,
        }
    else:
        if (
            args.regime == "black"
            and args.metadata
            or args.regime == "white"
            and not args.metadata
        ):
            raise ValueError("invalid metadata for selected regime")
        if args.origin == "simulated":
            if not args.requests:
                raise ValueError("simulated workflows require --requests")
            obs = simulated(args.observable, args.requests)
        else:
            if args.requests:
                raise ValueError("--requests is only for simulation")
            obs = measured(args.observable)
        assignment = None
        if bool(args.split_manifest) != bool(args.partition):
            raise ValueError(
                "registered builds require both --split-manifest and --partition"
            )
        if args.split_manifest:
            assignment = SplitManifest.model_validate_json(
                args.split_manifest.read_bytes()
            ).support(obs.run_id, obs.origin, args.partition)
        try:
            dataset, selection = sample(
                obs,
                args.size,
                args.sampling_seed,
                args.start_ns,
                args.end_ns,
                args.cutoff_ns,
            )
        except InsufficientData as exc:
            print(
                json.dumps(
                    {
                        "status": "insufficient_data",
                        "available": exc.available,
                        "requested": args.size,
                    }
                )
                if args.json
                else str(exc)
            )
            return 2
        if args.reference_concurrency is not None:
            if (
                args.reference_concurrency <= 0
                or args.cutoff_ns < args.end_ns
                or sum(
                    args.start_ns <= w.start < args.end_ns for w in obs.cases.values()
                )
                != args.size
                or any(
                    w.end_ns is None
                    or w.end_ns > dataset.measurement_duration_ns
                    or w.outcome == "incomplete"
                    for w in dataset.workflows
                )
            ):
                raise ValueError(
                    "reference concurrency requires positive population and exhaustive, fully observed in-window cases"
                )
            dataset = dataset.model_copy(
                update={"reference_concurrency": float(args.reference_concurrency)}
            )
        declared: tuple[DeclaredLimit, ...] = ()
        model = None
        if args.metadata:
            if args.regime == "gray":
                declared = TypeAdapter(tuple[DeclaredLimit, ...]).validate_json(
                    args.metadata.read_bytes()
                )
            else:
                model = WhiteModel.model_validate_json(args.metadata.read_bytes())
        features = Features(
            regime=args.regime, dataset=dataset, declared=declared, model=model
        )
        dest: Path = args.output
        dest.mkdir(parents=True, exist_ok=False)
        # Publish features last. Interrupted directories have no usable feature file.
        write_record(dest / "selection.json", selection)
        if assignment:
            write_record(dest / "assignment.json", assignment)
        write_record(dest / "features.json", features)
        data = {
            "status": "built",
            "features": str(dest / "features.json"),
            "size": dataset.size,
        }
    print(
        json.dumps(data) if args.json else " ".join(f"{k}={v}" for k, v in data.items())
    )
    return 0
