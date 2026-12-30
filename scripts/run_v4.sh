#!/bin/sh
# Runs of results/MS_v2_plan.md, amendments 3 and 4 (29 Dec 2026): split payments on fresh seeds 111-115 (one
# snapshot per year), the single-path fresh-seed test on the same four snapshots and seeds, then resilience of the
# channels of both runs and of the split-payment runs on seeds 101-105. Resumable.
cd "$(dirname "$0")/.." || exit 1
export PYTHONPATH=.:scripts
G=configs/resilience_graphs.json
S4="2023-11-25 2024-11-25 2025-11-25 2026-11-15"
path() { python -c "import json,sys; print(json.load(open('$G'))[sys.argv[1]])" "$1"; }
for s in $S4; do
  python scripts/run.py --config configs/MS_v3_mpp.json --snapshot "$(path $s)" --workers 2 --out results/MS_v3_mpp/$s >> results/MS_v3_mpp_$s.log 2>&1
done
python scripts/resilience.py --ms results/MS_v3_mpp --graphs $G --only 2023-11-25,2024-11-25,2025-11-25,2026-11-15 --out results/MS_v3_resilience --workers 2 > results/MS_v3_resilience.log 2>&1
for s in $S4; do
  python scripts/run.py --config configs/MS_v2.json --snapshot "$(path $s)" --workers 2 --out results/MS_v2/$s >> results/MS_v2_$s.log 2>&1
done
python scripts/resilience.py --ms results/MS_v2 --graphs $G --only 2023-11-25,2024-11-25,2025-11-25,2026-11-15 --out results/MS_v2_resilience --workers 2 > results/MS_v2_resilience.log 2>&1
python scripts/resilience.py --ms results/MS_mpp --graphs $G --only 2023-11-25,2024-11-25,2025-11-25,2026-11-15 --out results/MS_mpp_resilience --workers 2 > results/MS_mpp_resilience.log 2>&1
echo "all runs done" > results/MS_v4_runs.done
