#!/bin/sh
# Year-level tables and figure of the paper, from results/MS (run from the repository root).
#   EXCLUDE=2020-09-21,2021-05-23,2021-10-30,2021-12-09 sh scripts/run_year_analysis.sh [graph_dir]
# graph_dir: where the snapshot JSON files are, if they moved since the runs (for the eigenvector statistics).
# EXCLUDE: snapshots left out of the year results; the paper uses 2023-2026 (the default below).
# EXTRA: add-on runs of the random-pair control C2 on the same snapshots (configs/MS_C2.json); they exist for
#   2023-2026 only, so set EXTRA= (empty) when EXCLUDE brings in other snapshots.
set -e
GD=${1:-}
EXCLUDE=${EXCLUDE:-2020-09-21,2021-05-23,2021-10-30,2021-12-09}
EXTRA=${EXTRA-results/MS_C2}
rm -rf results/MS_years analysis/years_ms
python scripts/build_years.py --ms results/MS --out results/MS_years --exclude "$EXCLUDE" ${EXTRA:+--extra "$EXTRA"}
cd scripts
PYTHONPATH=..:. python analyze_ms.py --ms ../results/MS --insample 2020-09-21 --out ../analysis/ms > ../analysis/ms/analyze_ms.log
PYTHONPATH=..:. python analyze_extra.py --ms ../results/MS --out ../analysis/ms > ../analysis/ms/analyze_extra.log
PYTHONPATH=..:. python analyze_ms.py --ms ../results/MS_years --insample "" --out ../analysis/years_ms > ../analysis/years_ms.log
PYTHONPATH=..:. python analyze_years.py --ms ../results/MS --years ../results/MS_years --out ../analysis/years \
    --pooled ../analysis/years_ms/pooled_out_of_sample.csv ${GD:+--eigen --graph-dir "$GD"} > ../analysis/years.log
PYTHONPATH=..:. python make_paper_tables.py --ms ../results/MS --analysis ../analysis --out ../analysis/paper_tables \
    --years ../results/MS_years
[ -z "$EXTRA" ] || PYTHONPATH=..:. python analyze_c2.py --ms ../results/MS --c2 "../$EXTRA" --years ../results/MS_years \
    --out ../analysis/years > ../analysis/years_c2.log
echo "year-level analysis written to analysis/years_ms, analysis/years and analysis/paper_tables"
