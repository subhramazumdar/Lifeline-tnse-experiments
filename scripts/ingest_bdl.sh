#!/bin/bash
# Convert Bitcoin Data Labs daily policy tables and run the multi-snapshot design on each.
#   scripts/ingest_bdl.sh <policies.parquet> [<policies.parquet> ...]
# File names must contain date=YYYYMMDD (as in data/policies/year=YYYY/date=YYYYMMDD.parquet).
set -e
cd "$(dirname "$0")/.."
mkdir -p snapdata/bdl results/MS
for f in "$@"; do
  d=$(basename "$f" | sed -n 's/.*date=\([0-9]\{8\}\).*/\1/p')
  [ -z "$d" ] && { echo "no date=YYYYMMDD in $f"; exit 1; }
  name="${d:0:4}-${d:4:2}-${d:6:2}"
  out=snapdata/bdl/LN_${name}.json
  python3 scripts/prepare_snapshot.py bdl "$f" "$out"
  sha256sum "$f" "$out" >> results/MS/bdl_checksums.txt
  python3 scripts/run.py --config configs/MS.json --snapshot "$out" --workers 2 --out results/MS/$name > results/MS_$name.log 2>&1
  echo "MS $name finished $(date)"
done
