#!/bin/sh
# Runs that complete every table (29 Dec 2026): fresh-seed add-ons (T2 and C2 with single paths; triangle closing
# and Adaptive-random with split payments), then Hybrid and T2 on the full design with single paths and with split
# payments. All are add-ons on the same seeds, balances and workloads as the runs they complete. Resumable.
cd "$(dirname "$0")/.." || exit 1
export PYTHONPATH=.:scripts
G=configs/resilience_graphs.json
S4="2023-11-25 2024-11-25 2025-11-25 2026-11-15"
ALL="2023-11-25 2024-11-25 2025-11-25 2026-11-15 2023-05-16 2023-08-10 2024-01-02 2024-03-16 2025-01-16 2025-05-25 2026-01-15 2026-05-25"
path() { python -c "import json,sys; print(json.load(open('$G'))[sys.argv[1]])" "$1"; }
for s in $S4; do
  python scripts/run.py --config configs/MS_v2_addon.json --snapshot "$(path $s)" --workers 2 --out results/MS_v2_addon/$s >> results/MS_v2_addon_$s.log 2>&1
  python scripts/run.py --config configs/MS_v3_addon.json --snapshot "$(path $s)" --workers 2 --out results/MS_v3_addon/$s >> results/MS_v3_addon_$s.log 2>&1
  echo "fresh $s done $(date -u +%H:%M)" >> results/MS_complete_progress.log
done
for s in $ALL; do
  python scripts/run.py --config configs/MS_HT.json --snapshot "$(path $s)" --workers 2 --out results/MS_HT/$s >> results/MS_HT_$s.log 2>&1
  echo "single $s done $(date -u +%H:%M)" >> results/MS_complete_progress.log
done
for s in $ALL; do
  python scripts/run.py --config configs/MS_HT_mpp.json --snapshot "$(path $s)" --workers 2 --out results/MS_HT_mpp/$s >> results/MS_HT_mpp_$s.log 2>&1
  echo "split $s done $(date -u +%H:%M)" >> results/MS_complete_progress.log
done
echo "all done" > results/MS_complete.done
