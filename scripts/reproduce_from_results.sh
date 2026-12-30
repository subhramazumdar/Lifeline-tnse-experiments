#!/bin/sh
# Rebuild every table and figure of the paper from the files in results/, without the snapshot graphs and without
# re-running any simulation. Run from the repository root:
#     sh scripts/reproduce_from_results.sh
# The table files of the paper then lie in analysis/paper_tables, analysis/years_ms, analysis/secondary,
# analysis/resilience and tables/ (the list is in README.md). Takes a few minutes on one core.
set -e
cd "$(dirname "$0")/.."
export PYTHONPATH=.:scripts
# fixed date stamp in the PDFs, so that a re-run leaves the committed figures unchanged
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-1798588800}

echo "1/7 the 2020 snapshot, three workloads (Table X)"
(cd scripts && python analyze.py --e1 ../results/E1 --out ../analysis/E1_2020 > ../analysis/E1_2020/analyze.log)

echo "2/7 year-level results, random-pair control (Tables II, IV, V and X)"
sh scripts/run_year_analysis.sh > /dev/null

echo "3/7 partner rules, budget and workload variants (Tables VII, XI and XII)"
(cd scripts && python analyze_secondary.py --root ../results --out ../analysis/secondary > ../analysis/secondary.log)

echo "4/7 resilience (Table VIII)"
(cd scripts && python analyze_resilience.py --res ../results/MS_resilience --out ../analysis/resilience > ../analysis/resilience/analyze.log)

echo "5/7 fresh seeds, split payments and the arms that complete every table (Tables VI and IX, supplement S2 and S3)"
# scripts/run_complete_analysis.sh without its first step, which rebuilds results/MS_v3_addon_resilience from the graphs
python scripts/analyze_v2_select.py > analysis/v2_select.log
(cd scripts && python analyze_v2.py --set v2 --runs ../results/MS_v2 --extra-runs ../results/MS_v2_addon \
    --res ../results/MS_v2_resilience --out ../analysis/v2 > ../analysis/v2.log)
(cd scripts && python analyze_v2.py --set v3 --runs ../results/MS_v3_mpp --extra-runs ../results/MS_v3_addon \
    --res ../results/MS_v3_resilience --extra-res ../results/MS_v3_addon_resilience --out ../analysis/v3 > ../analysis/v3.log)
rm -rf results/MS_years_all results/MS_mpp_years analysis/years_all analysis/mpp_years
mkdir -p analysis/years_all analysis/mpp_years
python scripts/build_years.py --ms results/MS --extra results/MS_C2,results/MS_HT --partial-arms target_pairs \
    --exclude 2020-09-21,2021-05-23,2021-10-30,2021-12-09 --out results/MS_years_all > analysis/years_all/build.log
python scripts/build_years.py --ms results/MS_mpp --extra results/MS_C2_mpp,results/MS_HT_mpp --drop-arms hybrid \
    --partial-arms target_pairs --out results/MS_mpp_years > analysis/mpp_years/build.log
(cd scripts && python analyze_ms.py --ms ../results/MS_years_all --insample "" --out ../analysis/years_all > ../analysis/years_all.log)
(cd scripts && python analyze_ms.py --ms ../results/MS_mpp_years --insample "" --out ../analysis/mpp_years > ../analysis/mpp_years.log)
(cd scripts && python make_mpp_tables.py --single ../results/MS_years_all --split ../results/MS_mpp_years \
    --fresh ../analysis/v3/v3_comparisons.csv --fresh-runs ../results/MS_v3_mpp --out ../tables --csv ../analysis/mpp_years \
    > ../analysis/mpp_years/tables.log)
python scripts/make_v2_tables.py > /dev/null

echo "6/7 Proposition 3 as a predictor (Fig. 3)"
python scripts/analyze_predictor.py > analysis/predictor.log
python scripts/fig_predictor.py

echo "7/7 context numbers and Fig. 2"
python scripts/context_numbers.py
python scripts/fig_success_both.py
echo "done"
