# LIFELINE: simulation code and results

Code, configurations, result files and analysis plans for the paper

> Y. M. Raut and S. Mazumdar, "LIFELINE: Budgeted Channel Augmentation for Access Liquidity in Payment Channel
> Networks," submitted to *IEEE Transactions on Network Science and Engineering*.

The simulator routes payments over public Lightning Network snapshots and compares ways of adding the same capital:
a new channel to a well-connected partner (Lifeline), a top-up of the node's existing channel (C1), random channels
(C2), a new channel to a random partner (C3), triangle closing as in ProfitPilot, and the Adaptive rule derived from
Proposition 3 of the paper. Every number in the paper is computed by the scripts here from the files in `results/`.

## What is in this repository
| Folder or file | Contents |
|---|---|
| `lifeline/` | The simulator: graph loading, routing, rebalancing, workloads, centralities and the arms. |
| `scripts/` | Run, analysis, table and figure scripts. |
| `configs/` | The configuration of every run. |
| `tests/` | Unit tests (`python -m pytest tests`). |
| `results/` | Raw outputs of every run: `rows_*.csv` (one row per arm, n and seed), `dump_*.npz` (per-payment outcomes), `run_info.json` and logs. |
| `analysis/` | Year-level results, comparisons, context numbers and the data behind each figure. |
| `tables/` | Table files written by `make_mpp_tables.py` and `make_v2_tables.py`. |
| `ANALYSIS_PLAN_*.md` | The analysis plans, each written before the runs it covers, with dated amendments. |
| `SNAPSHOTS.md` | Source, commit and SHA-256 checksum of every snapshot, and the cleaning rule. |
| `README_RESULTS.md` | The dated research log (see the note at its top). |

The snapshot graphs are not included. They belong to their providers; `SNAPSHOTS.md` says where to download each one.

## Install
Python 3.13 with the versions in `requirements.txt`:
```
pip install -r requirements.txt
python -m pytest tests        # 10 tests
```

## Reproduce every table and figure from the results (no snapshots needed, about one minute)
```
sh scripts/reproduce_from_results.sh
```
This rebuilds the analysis from `results/` without running any simulation. The files of the paper are then:

| Paper | File |
|---|---|
| Table II, snapshots | `analysis/paper_tables/table_years.tex` |
| Table IV, main results | `analysis/years/table_years_ms.tex` |
| Table V, test of Proposition 3 | `analysis/paper_tables/table_prop5_years.tex` |
| Table VI, single-path versus split payments | `tables/table_mpp.tex` |
| Table VII, partner rules | `analysis/secondary/table_rules.tex` |
| Table VIII, resilience | `analysis/resilience/table_resilience.tex` |
| Table IX, success versus resilience | `tables/table_frontier.tex` |
| Table X, the 2020 snapshot | `analysis/paper_tables/table_e1.tex` |
| Table XI, budget | `analysis/secondary/table_budget.tex` |
| Table XII, workloads and balances | `analysis/secondary/table_robust.tex` |
| Fig. 2, paired differences to the top-up | `analysis/years/fig_success_vs_n_both.pdf` (data: `analysis/years/diff_to_c1_by_n.csv`) |
| Fig. 3, Proposition 3 as a predictor | `analysis/predictor/fig_predictor.pdf` (data: `analysis/predictor/pred_year_n.csv`) |
| Context numbers in the abstract and Sections I and VI | `analysis/years/context_numbers.csv` |
| Supplement, Table S2 (split payments per year) | `tables/table_years_mpp.tex` |
| Supplement, Table S3 (Hybrid and T2 per year) | `tables/table_years_ht.tex` |

Tables I and III of the paper (related work, on-chain cost) are not computed. Two steps need the snapshot graphs and
are not part of the script: the resilience rebuild (`scripts/resilience.py`, whose outputs are in
`results/MS*_resilience/`) and the per-payment predictor (`scripts/prop5_predictor.py`, whose output is
`analysis/predictor/pred_rows.csv`). The figures are redrawn with plain matplotlib, so their PDFs differ slightly in
appearance (not in data) from the ones in the paper.

## Layout
- `lifeline/graph.py`: loads an LND `describegraph` JSON (or a .zip of one) into a PCN.
  - Optionally drops channels with no announced policy (`require_policy`).
  - Parallel channels are merged by summing their capacity.
- `lifeline/routing.py`: numba single-path routing over channel balances.
  - Outcome codes: 0 = success, 1 = sender access shortfall, 3 = receiver access shortfall, 2 = transit shortfall.
  - Also computes widest (max-bottleneck) paths.
- `lifeline/rebalance.py`: balance initialisation, the Revive cyclic-rebalancing LP (HiGHS), and the Ideal 50/50 reference.
- `lifeline/workload.py`: payment workloads (endpoints, amounts).
- `lifeline/centrality.py`: eigenvector, degree, betweenness, closeness, cycle gain, widest-path score, and the triangle score.
- `lifeline/arms.py`, the arms; all use the same targets, the same n and the same total capital:
  - Lifeline: a new channel from each target to a partner chosen by centrality.
  - C1: top-up (splice) of the target's largest existing channel.
  - C2: n random non-adjacent pairs.
  - C3: the same targets with a uniformly random partner.
  - Triangle: a ProfitPilot-style partner, the best 2-hop non-adjacent node.
- `lifeline/experiment.py`: one replicate (one workload condition, one seed). It covers calibration, target selection, every arm, evaluation, and the Adaptive arm (Proposition 3 of the paper).
- `scripts/run.py`: runs a config on a snapshot in parallel.
  - It is resumable and writes `rows_<cond>_s<seed>.csv` and `dump_<cond>_s<seed>.npz` per task.
- `scripts/analyze.py`: tables and figure for a single-snapshot run (E1).
- `scripts/analyze_ms.py`: tables, `table_ms.tex` and figures for the multi-snapshot study.
- `scripts/analyze_extra.py`: per-snapshot diagnostics from the multi-snapshot dumps:
  - failing senders and the Base failure breakdown;
  - the gain split (targets' own payments versus all others);
  - channel use and partner fees;
  - the Proposition 3 tests (called Proposition 5 in older file names and comments).
- `scripts/analyze_secondary.py`: tables for the partner-rule, budget and workload-variant runs.
- `scripts/make_paper_tables.py`: the snapshot, Proposition 3 and Sep 2020 tables of the paper.
- `scripts/prepare_snapshot.py`: converts Bitcoin Data Labs daily policy tables (`bdl`), the channel table of their GitHub repository (`bdlgh`), Core Lightning `listchannels` dumps (`cln`) and the Amboss gossip event log at a given day (`amboss`) to describegraph JSON.
- `scripts/build_years.py`, `scripts/analyze_years.py`, `scripts/run_year_analysis.sh`: the year-level results (each year the mean of its three snapshots, per seed).
- `scripts/resilience.py`, `scripts/analyze_resilience.py`: the resilience analysis (Table IX): rebuild each arm's channels, then own-neighbor, random and hub-removal failures; plan in `ANALYSIS_PLAN_resilience.md`. Edit `configs/resilience_graphs.json` to point at the snapshot JSON files.
- `scripts/analyze_c2.py`: the random-pair control C2 against the other arms, per year, pooled and at fixed n; checks that Base is identical in the C2 and main runs.
- `scripts/check_amboss.py`: the check, fixed before it was run, that kept the Amboss 2022 graphs out.
- `scripts/ingest_bdl.sh`: runs the converter and the multi-snapshot config for each such table.
- `configs/`:
  - `E1.json`: Sep 2020 snapshot, three workloads, seeds 1–10. Run.
  - `MS.json`: the multi-snapshot design, seeds 101–110. Run on 2020-09-21 and on fifteen snapshots, three per year in 2021 and 2023-2026 (list in SNAPSHOTS.md).
  - `MS_C2.json`: the random-pair control C2 on the same seeds, budget, grid and workload as `MS.json`, run after the main results on the twelve 2023-2026 snapshots into `results/MS_C2/<YYYY-MM-DD>`; `run_year_analysis.sh` adds its rows to the year results.
  - `MS_rules.json`: seven partner rules at n = 2000 (run on 2021-10-30 and 2023-05-16).
  - `MS_B2.json` and `MS_B12.json`: budgets of 2 and 12 BTC (run on 2023-05-16).
  - `MS_robust.json`: log-normal amounts, degree-weighted endpoints, uniform balance prior (run on 2023-05-16).
  - `E1b.json` and `E5*.json`: older grid-extension and robustness configs for the Sep 2020 run. Not run; superseded by the MS_* configs.
- `SNAPSHOTS.md`: where each snapshot comes from, with commits and checksums.
- `ANALYSIS_PLAN_multisnapshot.md`: the analysis plan, written before the multi-snapshot runs.
- `ANALYSIS_PLAN_secondary.md`: the plan for the partner-rule, budget and workload runs. It was written before those runs, after the main results had been seen, and it states the budget prediction.

## Re-running the simulations
These commands need the snapshot graphs (see `SNAPSHOTS.md`).
```
# one snapshot, multi-snapshot design
python scripts/run.py --config configs/MS.json --snapshot <describegraph.json> --workers 2 --out results/MS/<YYYY-MM-DD>
cd scripts && python analyze_ms.py --ms ../results/MS --insample 2020-09-21 --out ../analysis/ms

# Sep 2020 snapshot, three workloads
python scripts/run.py --config configs/E1.json --snapshot LN_2020.09.21-08.00.01.json --workers 2 --out results/E1
cd scripts && python analyze.py --e1 ../results/E1 --out ../analysis/E1_2020

# secondary runs and all paper tables (run from scripts/)
python run.py --config ../configs/MS_rules.json --snapshot <json> --workers 2 --out ../results/MS_rules/<YYYY-MM-DD>
python run.py --config ../configs/MS_B2.json   --snapshot <2023 json> --workers 2 --out ../results/MS_budget/B2
python run.py --config ../configs/MS_B12.json  --snapshot <2023 json> --workers 2 --out ../results/MS_budget/B12
python run.py --config ../configs/MS_robust.json --snapshot <2023 json> --workers 2 --out ../results/MS_robust/2023-05-16
python analyze_extra.py --ms ../results/MS --out ../analysis/ms
python analyze_secondary.py --root ../results --out ../analysis/secondary
python make_paper_tables.py --ms ../results/MS --analysis ../analysis --out ../analysis/paper_tables

# Bitcoin Data Labs daily tables (data/policies/year=YYYY/date=YYYYMMDD.parquet)
scripts/ingest_bdl.sh <path>/date=20241125.parquet ...

# the four Bitcoin Data Labs snapshots of the paper (files from huggingface.co/datasets/BitcoindataLabs/ln-gossip-daily)
for d in 2023-11-25 2024-11-25 2025-11-25 2026-11-15; do
  python scripts/prepare_snapshot.py bdl date=${d//-/}.parquet LN_bdl_$d.json
  python scripts/run.py --config configs/MS.json --snapshot LN_bdl_$d.json --workers 2 --out results/MS/$d
done
cd scripts && python analyze_ms.py --ms ../results/MS --insample 2020-09-21 --out ../analysis/ms
python analyze_extra.py --ms ../results/MS --out ../analysis/ms
python make_paper_tables.py --ms ../results/MS --analysis ../analysis --out ../analysis/paper_tables

# year-level results of the paper (three snapshots per year, 2021 and 2023-2026)
python scripts/prepare_snapshot.py cln listchannels-2021-05-23.json LN_cln_2021-05-23.json      # Core Lightning listchannels
python scripts/prepare_snapshot.py amboss tgbl-ln_edgelist.csv LN_amboss_2023-05-16.json 2023-05-16   # Amboss event log
# ... run configs/MS.json on every snapshot into results/MS/<YYYY-MM-DD>/ as above, and the random-pair control:
#   python scripts/run.py --config configs/MS_C2.json --snapshot <json> --workers 2 --out results/MS_C2/<YYYY-MM-DD>
# resilience (graph only, about 8 minutes on 2 cores):
#   python scripts/resilience.py --ms results/MS --graphs configs/resilience_graphs.json --out results/MS_resilience --check
#   cd scripts && python analyze_resilience.py --res ../results/MS_resilience --out ../analysis/resilience
# then (EXTRA= turns the C2 rows off, e.g. when EXCLUDE brings in 2021):
sh scripts/run_year_analysis.sh <folder with the snapshot JSON files>   # 2023-2026; set EXCLUDE to change the years
# the Amboss check that decided to leave 2022 out:
cd scripts && python check_amboss.py --amboss ../results/MS_validation/amboss-2023-05-16 --full ../results/MS/2023-05-16 --out check.json
# the one 2022 instance, reported apart from the year results:
python compare_2022.py --root ../results --out ../analysis/years/amboss_2022_comparison.csv
```

Run time on 2 CPU cores, per snapshot of about 15k nodes with `MS.json`: about 20–25 minutes.

## Runs added on 29 Dec 2026 (plan with predictions and dated amendments: ANALYSIS_PLAN_v2.md)

```
# Proposition 3 as a network-level predictor (no new runs; uses results/MS of seeds 101-110)
PYTHONPATH=.:scripts python scripts/prop5_predictor.py --ms results/MS --graphs configs/resilience_graphs.json --out analysis/predictor
python scripts/analyze_predictor.py                    # pred_year_n.csv, pred_nstar.csv, pred_summary.json

# Hybrid share chosen on the 2020 snapshot (configs/MS_v2_select_f*.json), then
python scripts/analyze_v2_select.py

# split payments (max_parts = 16, min_part = 10,000 sat in the condition) and the fresh-seed tests
sh scripts/run_v4.sh                                    # MS_v3_mpp (split, seeds 111-115), MS_v2 (single path,
                                                        # seeds 111-115), resilience of both and of MS_mpp
#   paired split-payment runs, seeds 101-105:  configs/MS_mpp.json and configs/MS_C2_mpp.json on
#   2023-11-25, 2024-11-25, 2025-11-25, 2026-11-15 (same balances, workloads, targets and partners as MS.json)
cd scripts
PYTHONPATH=.:.. python analyze_mpp.py --single ../results/MS --mpp ../results/MS_mpp --c2single ../results/MS_C2 --c2mpp ../results/MS_C2_mpp --out ../analysis/mpp
PYTHONPATH=.:.. python analyze_v2.py --set v3 --runs ../results/MS_v3_mpp --res ../results/MS_v3_resilience --out ../analysis/v3
PYTHONPATH=.:.. python analyze_v2.py --set v2 --runs ../results/MS_v2 --res ../results/MS_v2_resilience --seeds 111,112,113,114,115 --out ../analysis/v2
cd .. && python scripts/make_v2_tables.py               # tables/table_frontier.tex (after run_complete_analysis.sh below)
```
To run the split-payment design on every snapshot and all ten seeds, use `configs/MS_mpp.json` with
`"seeds": [101, ..., 110]` and the 12 snapshots; on 2 cores this takes about 15-25 minutes per snapshot and 5 seeds.
With `max_parts` left out (or 1), every run reproduces the single-path results exactly.

Split payments on the full design (12 snapshots, seeds 101-110, about 4 hours on 2 cores):
```
sh scripts/run_mpp_full.sh            # results/MS_mpp, results/MS_C2_mpp
sh scripts/run_mpp_year_analysis.sh   # needs results/MS_years (run_year_analysis.sh) and analysis/v3 (fresh seeds)
```

Runs that complete every table (Hybrid and T2 on the full design in both routing modes; T2 and C2 with single paths
and triangle closing and Adaptive-random with split payments on the fresh seeds; about 3.5 hours on 2 cores), and their
analysis, which writes Tables VII and XI and supplementary Tables S1 and S2:
```
sh scripts/run_complete.sh            # results/MS_v2_addon, MS_v3_addon, MS_HT, MS_HT_mpp; resumable
sh scripts/run_complete_analysis.sh   # needs the runs above, run_mpp_full.sh and the fresh-seed runs
```
