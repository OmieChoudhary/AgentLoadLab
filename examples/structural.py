"""Run the invoice pipeline and inspect finite alternatives with no external services."""

import json
import subprocess
from pathlib import Path
from time import perf_counter


def predict(*args):
    return json.loads(
        subprocess.check_output(["agentloadlab", "predict", *map(str, args), "--json"])
    )


def main():
    start = perf_counter()
    log = subprocess.check_output(
        ["bash", "examples/prediction_quickstart.sh"], text=True
    )
    root = Path(log.splitlines()[-1].removeprefix("Verified ")).parent
    data = root / "calibration"
    source = (data / "features.json").read_bytes()
    output = ["--output", root / "structural"]
    space = ["--scenarios", "examples/scenarios.json"]
    # Hypothetical fixed inference permits and worker alternatives for the database.
    migration = root / "migration.json"
    migration.write_text(
        json.dumps(
            {
                "method": "ofat",
                "factors": [
                    {
                        "key": "database",
                        "target": "db",
                        "kind": "workers",
                        "unit": "workers",
                        "values": [1, 2, 4],
                        "reference": 2,
                        "assumption": "Unknown database permits",
                    },
                    {
                        "key": "inference",
                        "target": "llm",
                        "kind": "workers",
                        "unit": "workers",
                        "values": [2],
                        "reference": 2,
                        "assumption": "Fixed inference permits",
                    },
                ],
            }
        )
    )
    result = predict(
        "sensitivity",
        data,
        "--estimator",
        "B1",
        "--scenarios",
        migration,
        "--concurrency",
        2,
        *output,
    )
    print("Original black B1", result["entries"][0]["prediction"]["status"])
    for k, r in zip(
        result["structural"]["assignments"].values(), result["scenarios"], strict=True
    ):
        p = r["entries"][0]["prediction"]
        print("Hypothetical", k, "bound", p["throughput_per_s"], p["candidates"])
    base = [
        "--estimator",
        "B4",
        "--regime",
        "gray",
        "--metadata",
        "examples/prediction_limits.json",
        "--seed",
        42,
        *output,
    ]
    settings = ["--duration", 0.1, "--concurrency", 2]
    boot = predict("uncertainty", data, *base, *settings, "--inner-repetitions", 3)
    linked = predict(
        "sensitivity",
        data,
        *base,
        *settings,
        *space,
        "--repetitions",
        3,
        "--bootstrap-run",
        boot["directory"],
    )
    e = linked["request"]["design"]["evidence"]
    print(
        "Bootstrap among valid fits",
        e["lower"],
        e["upper"],
        "valid",
        e["valid_fraction"],
        "abstained",
        e["abstention_fraction"],
    )
    study = predict(
        "sensitivity",
        data,
        *base,
        *space,
        "--duration",
        0.2,
        "--concurrency-grid",
        "2,8,12",
        "--repetitions",
        3,
        "--slo",
        "examples/prediction_criteria.json",
    )
    assert predict("inspect", study["directory"]) == study
    assert source == (data / "features.json").read_bytes()
    print(
        "N   B4 workflows/s (db,erp = 11 14 41 44) | interaction | worst residual widths | SLO"
    )
    for i, pt in enumerate(study["structural"]["points"]):
        y = pt["responses"]["throughput_per_s"]
        print(
            study["request"]["targets"][i]["concurrency"],
            [
                round(s["entries"][i]["prediction"]["throughput_per_s"], 2)
                for s in study["scenarios"]
            ],
            round(y["interaction"], 2),
            [round(v["worst"], 2) for v in y["fixing"].values()],
            pt["slo"]["state"],
        )
    print("Verified", study["directory"])
    print("Elapsed seconds including quick start", round(perf_counter() - start, 2))


if __name__ == "__main__":
    main()
