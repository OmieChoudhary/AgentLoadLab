#!/usr/bin/env bash
set -euo pipefail
mkdir -p runs
work=$(mktemp -d runs/quickstart.XXXXXXXX)
cfg=configs/invoice-erp.json
agentloadlab validate "$cfg"
agentloadlab simulate run "$cfg" --duration 0.25 --concurrency 1 --seed 41 --detailed --json --output "$work/sim" > "$work/sim.json"
obs=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["directory"])' "$work/sim.json")/observable
data="$work/calibration"
agentloadlab calibrate build "$obs/workflows.jsonl" --requests "$obs/requests.jsonl" --origin simulated --size 5 --sampling-seed 7 --start-ns 0 --end-ns 250000000 --cutoff-ns 250000000 --reference-concurrency 1 --output "$data"
agentloadlab predict run "$data" --estimator B1 --concurrency 2 --output "$work/prediction"
gray=(--regime gray --metadata examples/prediction_limits.json --slo examples/prediction_criteria.json --duration 0.2 --repetitions 3 --seed 42 --output "$work/prediction")
agentloadlab predict run "$data" --estimator B4 --concurrency 2 "${gray[@]}"
agentloadlab predict compare "$data" --concurrency 2 --replay-timing declared "${gray[@]}"
agentloadlab predict sweep "$data" --concurrency-grid 1,2,4 --estimators B3,B4 --replay-timing declared "${gray[@]}" --json > "$work/sweep.json"
folder=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["directory"])' "$work/sweep.json")
agentloadlab predict inspect "$folder" --json > "$work/verified.json"
cmp "$work/sweep.json" "$work/verified.json"
echo "Verified $work/verified.json"
