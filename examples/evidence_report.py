"""Offline invoice demonstration using simulated observations and declared alternatives."""

import json
import subprocess
from pathlib import Path
from time import perf_counter

from structural import predict


def main():
    start = perf_counter()
    log = subprocess.check_output(
        ["bash", "examples/prediction_quickstart.sh"], text=True
    )
    root = Path(log.splitlines()[-1].removeprefix("Verified ")).parent
    data = root / "calibration"
    output = ["--output", root / "evidence-example"]
    black = predict("run", data, "--estimator", "B1", "--concurrency", 2, *output)
    black_report = predict("report", black["directory"])
    abstention = black_report["assessments"][0]
    print("Simulated invoice | black B1", abstention["execution"])
    print("Measure |", abstention["measurements"][0])
    gray = [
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
    point = ["--concurrency", 2, "--duration", 0.1]
    original = predict("run", data, *gray, *point, "--repetitions", 3)
    bootstrap = predict("uncertainty", data, *gray, *point, "--inner-repetitions", 3)
    joined = predict(
        "report", original["directory"], "--with-bootstrap", bootstrap["directory"]
    )
    row = joined["assessments"][0]
    print("Conditional B4", row["prediction"]["throughput_per_s"], "workflows/s")
    b = row["bootstrap"]
    m = b["metrics"]["throughput_per_s"]
    print(
        f"Bootstrap [{m['lower']}, {m['upper']}] | {m['valid'] / b['requested']:.0%} valid | {b['abstentions'] / b['requested']:.0%} abstained"
    )
    settings = [
        *gray,
        "--scenarios",
        "examples/scenarios.json",
        "--duration",
        0.2,
        "--repetitions",
        3,
        "--slo",
        "examples/prediction_criteria.json",
    ]
    finite = predict("sensitivity", data, *settings, "--concurrency-grid", "2,8,12")
    report = predict("report", finite["directory"])
    row = report["assessments"][-1]
    y = row["structural"]["responses"]["throughput_per_s"]
    print(
        "N=12 scenario range", y["scenarios"]["low"], round(y["scenarios"]["high"], 2)
    )
    print("N=12 interaction", round(y["interaction"], 2), "workflows/s")
    print("N=12 SLO", row["structural"]["slo"]["state"])
    for advice in row["measurements"]:
        if "jointly" in advice and "throughput_per_s" in advice:
            print("Measure |", advice)
    all_pass = predict("sensitivity", data, *settings, "--concurrency-grid", "1,2")
    print(
        "N=1,2 scenario grid",
        predict("report", all_pass["directory"])["grids"][-1]["state"],
    )
    assert report["empirical_predictive_coverage"] is None
    print("Simulated evidence | empirical coverage unavailable")
    print("Report directory", finite["directory"])
    print("Elapsed seconds", round(perf_counter() - start, 2))
    json.dumps(report, allow_nan=False)


if __name__ == "__main__":
    main()
