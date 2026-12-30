#!/bin/sh
# Year-level results with split payments (12 snapshots, seeds 101-110), next to the single-path ones.
# Needs results/MS_mpp, results/MS_C2_mpp (scripts/run_mpp_full.sh), results/MS_years (scripts/run_year_analysis.sh)
# and analysis/v3/v3_comparisons.csv (fresh seeds, scripts/analyze_v2.py --set v3).
set -e
rm -rf results/MS_mpp_years analysis/mpp_years
mkdir -p analysis/mpp_years
python scripts/build_years.py --ms results/MS_mpp --extra results/MS_C2_mpp --drop-arms hybrid --out results/MS_mpp_years
cd scripts
PYTHONPATH=..:. python analyze_ms.py --ms ../results/MS_mpp_years --insample "" --out ../analysis/mpp_years > ../analysis/mpp_years.log
PYTHONPATH=..:. python make_mpp_tables.py --single ../results/MS_years --split ../results/MS_mpp_years \
    --fresh ../analysis/v3/v3_comparisons.csv --fresh-runs ../results/MS_v3_mpp --out ../tables --csv ../analysis/mpp_years
echo "split-payment year results in analysis/mpp_years and tables/table_mpp.tex, tables/table_years_mpp.tex"
