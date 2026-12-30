#!/bin/sh
# Analysis of the runs that complete every table (29 Dec 2026), after scripts/run_complete.sh.
#   1. resilience of the Adaptive-random channels of the split-payment add-on (fresh seeds)
#   2. fresh-seed comparisons with the add-ons merged (analysis/v2, analysis/v3)
#   3. year folders with every arm: results/MS_years_all (single path: MS + MS_C2 + MS_HT; results/MS_years, which
#      Table V and Fig. 2 come from, is left as it is) and results/MS_mpp_years (split: MS_mpp + MS_C2_mpp + MS_HT_mpp)
#   4. tables: table_mpp, table_years_mpp, table_years_ht (scripts/make_mpp_tables.py), table_frontier
#      (scripts/make_v2_tables.py)
set -e
cd "$(dirname "$0")/.."
export PYTHONPATH=.:scripts
G=configs/resilience_graphs.json
S4=2023-11-25,2024-11-25,2025-11-25,2026-11-15
test -f results/MS_complete.done
python scripts/resilience.py --ms results/MS_v3_addon --graphs $G --only $S4 --out results/MS_v3_addon_resilience \
    --workers 2 > results/MS_v3_addon_resilience.log 2>&1
cd scripts
PYTHONPATH=..:. python analyze_v2.py --set v2 --runs ../results/MS_v2 --extra-runs ../results/MS_v2_addon \
    --res ../results/MS_v2_resilience --out ../analysis/v2 > ../analysis/v2.log
PYTHONPATH=..:. python analyze_v2.py --set v3 --runs ../results/MS_v3_mpp --extra-runs ../results/MS_v3_addon \
    --res ../results/MS_v3_resilience --extra-res ../results/MS_v3_addon_resilience --out ../analysis/v3 > ../analysis/v3.log
cd ..
rm -rf results/MS_years_all results/MS_mpp_years analysis/years_all analysis/mpp_years
mkdir -p analysis/years_all analysis/mpp_years
python scripts/build_years.py --ms results/MS --extra results/MS_C2,results/MS_HT --partial-arms target_pairs \
    --exclude 2020-09-21,2021-05-23,2021-10-30,2021-12-09 --out results/MS_years_all > analysis/years_all/build.log
python scripts/build_years.py --ms results/MS_mpp --extra results/MS_C2_mpp,results/MS_HT_mpp --drop-arms hybrid \
    --partial-arms target_pairs --out results/MS_mpp_years > analysis/mpp_years/build.log
cd scripts
PYTHONPATH=..:. python analyze_ms.py --ms ../results/MS_years_all --insample "" --out ../analysis/years_all > ../analysis/years_all.log
PYTHONPATH=..:. python analyze_ms.py --ms ../results/MS_mpp_years --insample "" --out ../analysis/mpp_years > ../analysis/mpp_years.log
PYTHONPATH=..:. python make_mpp_tables.py --single ../results/MS_years_all --split ../results/MS_mpp_years \
    --fresh ../analysis/v3/v3_comparisons.csv --fresh-runs ../results/MS_v3_mpp --out ../tables --csv ../analysis/mpp_years \
    > ../analysis/mpp_years/tables.log
cd ..
python scripts/make_v2_tables.py
echo "done: tables/table_mpp.tex, table_years_mpp.tex, table_years_ht.tex, table_frontier.tex"
