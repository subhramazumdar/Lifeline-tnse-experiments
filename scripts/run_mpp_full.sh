#!/bin/sh
# Split payments on the full design (12 snapshots, seeds 101-110): MS design (configs/MS_mpp_full.json) and the
# random-pair control (configs/MS_C2_mpp_full.json), snapshot by snapshot, the four snapshots already run with
# seeds 101-105 first. Resumable: finished (snapshot, seed) tasks are skipped.
cd "$(dirname "$0")/.." || exit 1
export PYTHONPATH=.:scripts
G=configs/resilience_graphs.json
path() { python -c "import json,sys; print(json.load(open('$G'))[sys.argv[1]])" "$1"; }
for s in 2023-11-25 2024-11-25 2025-11-25 2026-11-15 2023-05-16 2023-08-10 2024-01-02 2024-03-16 2025-01-16 2025-05-25 2026-01-15 2026-05-25; do
  python scripts/run.py --config configs/MS_mpp_full.json --snapshot "$(path $s)" --workers 2 --out results/MS_mpp/$s >> results/MS_mpp_$s.log 2>&1
  python scripts/run.py --config configs/MS_C2_mpp_full.json --snapshot "$(path $s)" --workers 2 --out results/MS_C2_mpp/$s >> results/MS_C2_mpp_$s.log 2>&1
  echo "$s done $(date -u +%H:%M)" >> results/MS_mpp_full_progress.log
done
echo "all done" > results/MS_mpp_full.done
