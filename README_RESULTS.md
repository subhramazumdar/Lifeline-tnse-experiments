# Lifeline experiments: code, raw results, analysis

> **Note.** This is the dated research log, kept as it was written. Its sections follow the order of the work, earlier sections use the numbering of earlier drafts (for example "Proposition 5" for Proposition 3 of the paper), and some early findings were revised by later runs. The numbers in the paper come from the files listed in `README.md`.

Every number below is computed by `scripts/analyze.py` or `scripts/analyze_ms.py` from the
`rows_*.csv` files in `results/`. Nothing was typed in by hand.

## Contents
- `lifeline/`: simulator. It covers graph loading, numba routing, Revive LP, workloads, centralities, the arms (Lifeline, C1 top-up, C2 random pairs, C3 random partner, Adaptive, Triangle), and the experiment loop. `tests/` holds the tests (`python -m pytest tests`).
- `scripts/run.py`: runs one config on one snapshot. The run is resumable and writes one CSV and one NPZ per (condition, seed).
- `scripts/prepare_snapshot.py`: converts the Bitcoin Data Labs daily tables to describegraph JSON.
- `scripts/ingest_bdl.sh`: converts those tables and runs the multi-snapshot design on each.
- `configs/E1.json`: the Sep 2020 snapshot, three workloads, seeds 1–10, all arms.
- `configs/MS.json`: the multi-snapshot design, seeds 101–110.
- `results/MS_prereg.md`: the analysis plan for the multi-snapshot study, written before its runs.
- `results/MS/SNAPSHOTS.md`: snapshot sources, commits, checksums and the cleaning rule.
- `analysis/E1_2020/`, `analysis/ms/`: tables (CSV), `table_ms.tex`, figures (PDF/PNG).

## Reproduce
```
python scripts/run.py --config configs/MS.json --snapshot <describegraph.json> --workers 2 --out results/MS/<YYYY-MM-DD>
python scripts/analyze_ms.py --ms results/MS --insample 2020-09-21 --out analysis/ms
python scripts/run.py --config configs/E1.json --snapshot LN_2020.09.21-08.00.01.json --workers 2 --out results/E1
python scripts/analyze.py --e1 results/E1 --out analysis/E1_2020
```
Run the analysis scripts from inside `scripts/`, or put `scripts/` on PYTHONPATH (`analyze_ms.py` imports from `analyze.py`).

## Main findings so far (snapshots 2020-09-21, 2021-10-30, 2023-05-16; 10 seeds each)
1. **Lifeline vs. ProfitPilot-style triangle closing** (same targets, n and capital):
   - Lifeline is higher at every n on every snapshot, by +0.07 to +0.47 pp. Every 95% CI is above 0 (`analysis/ms/exploratory_fixed_n_differences.csv`).
   - Pre-specified comparison at each arm's best n, pooled over the out-of-sample snapshots: +0.15 pp [0.02, 0.28], Holm p = 0.0003.
   - Triangle partners have a median degree of 1,100–2,000, so nearly all triangle channels go to the single largest hub.
2. **Lifeline vs. C1** (the same capital added to the target's largest existing channel):
   - Lifeline is higher at n ≤ 1000 (≥ 600k sat per target) on all three snapshots, by +0.14 to +0.65 pp.
   - C1 is higher at n ≥ 2000 (≤ 300k sat per target), by 0.8 to 5.9 pp.
   - The crossover is where c/2 falls below the largest payment (250k sat). That matches Proposition 5's condition α ≤ c/2.
   - The fixed-n comparison is exploratory. The pre-specified comparison at each arm's best n favours C1: −1.05 pp [−1.10, −1.00].
3. **Adaptive** (the Proposition 5 rule: a new channel only if the neighbour is weak, otherwise a top-up):
   - It equals Lifeline at small n and is close to C1 at large n.
   - At its best n, out of sample, Adaptive − C1 = 0.00 pp [−0.23, 0.22], so no detectable gain.
4. **Sep 2020, three workloads** (E1, original cleaning, n grid up to 3200):
   - Lifeline − C1 = +0.06 pp [−0.14, 0.26]
   - Lifeline − C3 = −0.28 [−0.50, −0.06]
   - Lifeline − C2 = +0.84 [0.58, 1.11]
   - Revive − Base = −0.79
   - Lifeline+Revive − Lifeline = −0.76
   - Revive moves no flow over new channels.
   - C1's best n is at the edge of this grid (3200), so this comparison may flatter Lifeline. The wider grid of the multi-snapshot study is the main evidence.
5. **Proposition 5 test** (payments from single-channel senders, 2020, all three workloads):
   - Where the neighbour's widest path is below the amount, Lifeline beats C1 by +9 to +14 pp.
   - Where it is not, C1 is ahead by 3 to 5 pp.
6. **Base failures:** 97% are access shortfalls at an endpoint; transit failures are about 2%.

## Added on 28 Dec (secondary runs, plan in results/MS_secondary_plan.md)
7. **Proposition 5, both conditions** (`analysis/ms/extra_prop5_2x2.csv`): payments of single-channel targets, on all three snapshots and at n = 1000, 2000 and 4000.
   - W_u < amount <= c/2 (only a new channel can serve): Lifeline beats C1 by +4.9 to +13.6 pp.
   - amount > c/2 and W_u >= amount: C1 is ahead by 14.4 to 27.4 pp.
   - Both can serve: the two are within 1.5 pp.
8. **Partner rules** at n = 2000 (`analysis/secondary/rules.csv`):
   - Eigenvector, degree, betweenness, cycle gain and widest path are within 0.01 pp of each other.
   - Triangle is 0.12 and 0.17 pp lower than eigenvector.
   - A random partner is 0.16 and 0.46 pp higher. Random partners are weak nodes themselves: under C3, payments involving no target gain 1.25 to 1.76 pp (`extra_gain_split.csv`).
9. **Budget** at 2, 6 and 12 BTC (`analysis/secondary/budget.csv`):
   - Lifeline beats C1 exactly when c >= 600k sat, so the crossover scales with B, as predicted in advance.
   - Lifeline beats Triangle in all 15 settings.
10. **Workload variants** (`analysis/secondary/robust.csv`):
    - Uniform balances: same pattern as the main runs.
    - Log-normal amounts: Lifeline stays ahead up to n = 2000.
    - Degree-weighted endpoints: every difference is below 0.5 pp.
    - Lifeline beats Triangle in every setting.

## Not yet run
- Snapshots 2022, 2023-11-25, 2024-11-25, 2025-11-25, 2026-11-15. The files are on Hugging Face, which the workspace could not reach. See `results/MS/SNAPSHOTS.md`.
- Multi-part payments. The simulator routes each payment over a single path. With MPP, a small new channel could combine with existing ones, which could change finding 2.

## Added on 28 Dec (later): four Bitcoin Data Labs daily snapshots, Nov 2023 to Nov 2026
Snapshots 2023-11-25, 2024-11-25, 2025-11-25 and 2026-11-15 (sources and checksums: `results/MS/SNAPSHOTS.md`), run with
the unchanged `configs/MS.json`, seeds 101-110. The pre-registered analysis now pools six out-of-sample snapshots
(Oct 2021 to Nov 2026): `analysis/ms/pooled_out_of_sample.csv`.
- P1 Lifeline - Triangle: +0.61 pp [0.17, 1.06], Holm p < 1e-10, positive on 6 of 6. Without Nov 2023 and Nov 2026 (the two
  smaller daily-table graphs): +0.37 [-0.05, 0.79].
- P2 Adaptive - C1: +0.55 pp [-0.03, 1.12], Holm p < 1e-7, positive on 5 of 6; the CI over snapshot means includes 0, so by the
  plan's rule no claim is made.
- P3 Lifeline - C1: -0.58 pp [-1.04, -0.11], Holm p < 1e-8; C1 ahead on 5 of 6, level on Nov 2023 (+0.13 [-0.13, 0.39]).
- Fixed n: Lifeline - C1 > 0 at n <= 1000 on all seven snapshots (+0.14 to +1.38); Lifeline - Triangle > 0 at every n on every
  snapshot (+0.07 to +1.15, every 95% CI above 0) (`analysis/ms/fixed_n_differences_all.csv`).
- Proposition 5 groups (`analysis/ms/extra_prop5_2x2.csv`): only-new-channel +4.9 to +34.5 pp; top-up favoured -10.6 to -27.4 pp;
  both within 1.5 pp; neither: success at most 9.3%.
- Sensitivity views (not part of the plan) were computed with `analyze_ms.py` on subsets of `results/MS`.

## Added on 28 Dec (latest): year-level results, three snapshots per year, 2021 and 2023-2026
Fifteen snapshots, three per year (sources and checksums: `results/MS/SNAPSHOTS.md`), run with the unchanged `configs/MS.json`.
`scripts/run_year_analysis.sh` rebuilds everything: `build_years.py` averages each year's snapshots per seed into
`results/MS_years/<YYYY>/`; `analyze_ms.py` on that folder gives `analysis/years_ms/` (pooled over the five years, n* per
year, Fig. 4); `analyze_years.py` gives `analysis/years/` (spread between a year's snapshots, fixed-n differences, Prop. 5
groups, gain split, failure facts, eigenvector statistics, Table V); `make_paper_tables.py --years` gives Tables III and VI.
2022 is omitted: the only partial source, the Amboss event log, failed the check fixed in advance (`results/MS_validation/`).
The 2020 snapshot stays out of the year results (Adaptive was designed on it).
- P1 Lifeline - Triangle: +0.62 pp [0.30, 0.93] over years, Holm p < 1e-8; positive in 5 of 5 years and on 15 of 15 snapshots.
- P2 Adaptive - C1: +0.54 pp [0.07, 1.01], Holm p < 1e-10; positive in 4 of 5 years (2021: -0.11 [-0.32, 0.10]). By the plan's
  rule (Holm p < 0.05 and the interval over the pooling unit excludes 0), Adaptive beats C1.
- P3 Lifeline - C1: -0.58 pp [-1.04, -0.11], Holm p < 1e-8; negative in every year and on 14 of 15 snapshots.
- Pooled over the 15 snapshots (the plan's unit) instead of years: P1 +0.61 [0.42, 0.81], P2 +0.53 [0.25, 0.80], P3 -0.55 [-0.83, -0.28]
  (`analysis/ms/pooled_out_of_sample.csv`).
- One 2022 instance, outside the year results: Amboss graph of 25 Nov 2022 (`results/MS_validation/amboss-2022-11-25`),
  compared with the Amboss and complete graphs of 16 May 2023 in `analysis/years/amboss_2022_comparison.csv`
  (P1 +0.90, P2 +1.04, P3 +0.02 [-0.10, 0.14]; Prop. 5 groups as predicted).

## Paper results restricted to 2023-2026 (28 Dec, latest)
At the authors' choice the paper reports the four most recent years, 2023-2026, three snapshots each (12 snapshots);
`EXCLUDE` in `scripts/run_year_analysis.sh` leaves out 2020-09-21 and the three 2021 snapshots. The five-year results
(2021 and 2023-2026) are kept in `analysis/years_ms_with2021/` and `analysis/years_with2021/`, and the paper reports them
in one sentence (Section VI-D).
- P1 Lifeline - Triangle: +0.72 pp [0.52, 0.92] over four years, Holm p < 1e-7; positive in every year and on 12 of 12 snapshots.
- P2 Adaptive - C1: +0.70 pp [0.49, 0.91], Holm p < 1e-11; positive in every year and on 12 of 12 snapshots.
- P3 Lifeline - C1: -0.42 pp [-0.65, -0.19], Holm p < 1e-7; negative in every year and on 11 of 12 snapshots.
- Over the 12 snapshots (the plan's unit): P1 +0.72 [0.52, 0.91], P2 +0.68 [0.42, 0.94], P3 -0.39 [-0.61, -0.18].
- Partner rules (Table VII) now on 2023-05-16 and 2025-11-25 (`results/MS_rules/`); the 2021-10-30 rules run moved to
  `results/MS_superseded/rules_2021-10-30`.
- The 2022 Amboss instance is no longer in the paper; it stays in `results/MS_validation/` and
  `analysis/years/amboss_2022_comparison.csv`.

## Random-pair control C2 on the 12 snapshots of 2023-2026 (28 Dec, after the main results)
Run at Reviewer 2's request (R2.2) with `configs/MS_C2.json`: the arms of `MS.json` replaced by `c2_random_pairs`, no
partner rules, Revive and Ideal skipped (`references: false`), same budget, n grid, seeds 101-110 and workload.
The runner seeds balances and workloads by (seed, condition), not by arm, so Base in `results/MS_C2/` equals Base in
`results/MS/` for all 120 (snapshot, seed) pairs, which `build_years.py --extra` and `analyze_c2.py` check.
Results in `analysis/years/c2_comparisons.csv` (log `analysis/years_c2.log`); C2 is also a column of Table V and a
curve of Fig. 4. Pooled over the four years, each arm at its own n*:
- C2 - Base +6.33 pp [5.14, 7.53] (5.50-7.32 by year): 90% of Lifeline's gain over Base, 85% of C1's.
- Lifeline - C2 +0.67 pp [0.47, 0.87], Wilcoxon p = 1.8e-12; positive in every year (0.54-0.83) and on 12 of 12 snapshots.
  At fixed n: +0.54 to +1.42 for n <= 2000 in every year, -0.03 to -0.52 for n >= 4000.
- C1 - C2 +1.09 [0.81, 1.38]; C3 - C2 +1.38 [0.65, 2.11]; Adaptive - C2 +1.79 [1.58, 2.00]; all 12 of 12 snapshots.
- C2's n* is 2000 in every year (4000 on 2025-11-25 and 2026-05-25).
P1-P3 and every other number are unchanged: only rows for C2 were added to the pooled and per-year files.

## Resilience to node failures (29 Dec, graph connectivity only; plan written first: results/MS_resilience_plan.md)
`scripts/resilience.py` rebuilds, for each snapshot and seed, the exact channels each arm added (replaying the runner's
random draws; Lifeline at n = 2,000 re-routed reproduces all 5,000 payment outcomes of seed 101 on every snapshot, see
results/MS_resilience.log) and applies three failure models: own-neighbor failure of single-channel targets, random
failure of 5/10/20% of nodes, removal of the 10/25/50/100/200 highest-degree nodes. `scripts/analyze_resilience.py`
writes analysis/resilience/ (levels, paired differences, table_resilience.tex = Table IX of the paper).
At n = 2,000, pooled over the four years (share of targets in the largest connected component):
- Own neighbor fails (single-channel targets): Lifeline 100.0%, C3 98.4%, triangle 95.7%, C2 32.2%, Adaptive 23.5%, C1 0.0%.
- Random 10% of nodes: Lifeline 99.1% vs C1 90.5% (+8.6 pp [6.5, 10.7], 12 of 12 snapshots).
- Top 10 / 25 hubs: Lifeline 97.7% / 91.8%, C1 67.1% / 58.5%, triangle 73.1% / 58.6%, C3 93.7% / 90.0%.
- Top 50 / 100 / 200 hubs: C3 ahead of Lifeline by 5.8 / 21.3 / 36.5 pp on all 12 snapshots; at 200 Lifeline is level with C1.
- Whole graph: Lifeline - C1 in the share of all surviving nodes in the LCC is +2.1 pp (random 10%) and +3.3 to +7.2 pp (10-100 hubs).
Predictions held except that at 10 hubs Adaptive, not triangle closing, kept the fewest targets among the arms that add channels.

## 29 Dec 2026: HRAP moved to the supplement; Proposition 3 predictor; split payments; fresh-seed tests
Plan, with predictions written before each run and three dated amendments: `results/MS_v2_plan.md`.
Proposition numbering in the paper changed: the structural fact is Proposition 1, BCA Theorem 2, and the new-channel
versus top-up condition (called "Proposition 5" in older file comments) is Proposition 3.

Code changes (all off by default; with them off the simulator reproduces the saved runs exactly: one full MS.json seed
on 2020-09-21 re-run gives identical rows and all 26 outcome arrays, results/MS_v2_select/regress.log):
- `lifeline/routing.py`: `max_parts`, `min_part` = split payments by recursive halving (LND's multi-path scheme):
  try the full amount, else halves, up to 16 parts of >= 10,000 sat, parts routed in sequence, all-or-nothing.
- `lifeline/experiment.py`: arms `hybrid`, `adaptive_random`, `target_pairs` (T2), C2 at the loop end
  (`c2_in_loop_end`); a 7th random stream for them; `dump_channels` saves each arm's channels in the dumps.
- `lifeline/arms.py`: `target_pairs`. `scripts/resilience.py` reads saved channels when present.
- Tests: `tests/test_mpp.py` (split succeeds where one path fails, failed splits roll back, max_parts = 1 is the
  default routing, T2 pairs each target at most once). `python -m pytest tests -q`: 10 passed.

### Proposition 3 as a network-level predictor (no new runs; `scripts/prop5_predictor.py`, `scripts/analyze_predictor.py`)
From initial balances (re-drawn from each seed and checked against the saved widest-path values), the workload,
the targets, the partners and widest paths on the initial balances; no simulated outcome. Payments sent or received
by single-channel targets are processed in workload order with Proposition 3's conditions, tracking only the
targets' own channels. Results (analysis/predictor/, 12 snapshots, seeds 101-110, 20 year x n points each):
- Lifeline - C1: sign right in 20/20, Pearson r = 0.996, mean abs. error 0.30 pp (0.05 pp on the covered payments).
- Adaptive - C1: sign right in 20/20, r = 0.984, MAE 0.21 pp (0.02 pp on the covered payments).
- First n at which the top-up is ahead: predicted 2,000 in every year = simulated.
- Best n of C1, Lifeline, Adaptive: right in 11 of 12 (miss: Lifeline 2023, 0.19 pp between n = 1,000 and 2,000).
- The covered payments carry 84-85% of each arm's simulated gain over Base. Figure: analysis/predictor/fig_predictor.pdf.

### Point 1: choice of the Hybrid share on 2020 (results/MS_v2_select/selection.json)
Hybrid below C1 at every share f = 1/8, 1/4, 1/2 (by 0.56, 1.32, 2.43 pp); rule not met, so f = 1/8 as planned.

### Split payments, seeds 101-105, one snapshot per year (results/MS_mpp, results/MS_C2_mpp; analysis/mpp/)
Same balances, workloads, targets and partners as the single-path runs (Base of the C2 runs identical; the channels
in the split-payment dumps equal the replayed single-path channels, 30 of 30 checked). Each arm at its own best n per
snapshot, mean over the 4 snapshots [t-interval over snapshots]:
- Base 46.09% -> 47.03%.
- Lifeline - C1: single path -0.29 [-0.80, 0.22]; split +1.10 [0.19, 2.02], 4/4 snapshots; ahead at every n
  on every snapshot (+0.14 to +1.63; single path -4.02 to +1.32).
- Adaptive - C1 +1.29 [0.49, 2.09]; Lifeline - Triangle +0.94 [0.41, 1.48]; Hybrid - C1 +1.52 [-0.05, 3.09].
- C2 - Base +12.20 (single path +6.96); C2 - Lifeline +3.15 [0.70, 5.61]; C2 - C1 +4.26; C3 - C2 +0.42 [-0.25, 1.08].
  C2's and C3's best n is the top of the grid (6,400).

### Split payments on fresh seeds 111-115, one snapshot per year (results/MS_v3_mpp; analysis/v3/; amendment 3)
Pooled over the four years, each arm at its own best n [t-interval over years]; Holm over S1-S3:
- S1 Lifeline - C1 +1.03 [0.19, 1.87], 4/4 years, Holm p = 0.0002 (confirmed); Lifeline ahead at every n in every year.
- S2 C2 - Lifeline +2.98 [1.23, 4.74], 4/4 years, Holm p = 6e-6 (confirmed); C2's best n 6,400 (grid top) in every year.
- S3 T2 - C2 -1.19 [-3.27, 0.88], positive in 1/4 years (not confirmed). At equal n <= 2,000 T2 is ahead
  (+0.87, +1.11, +1.12 at n = 500, 1000, 2000; 11 of 12 year-n cases); T2 runs only where 2n <= nodes.
- C3 (random partner) best: C3 - C2 +0.58 [0.27, 0.89] (4/4), C3 - Lifeline +3.56 [1.57, 5.56], C3 - C1 +4.60
  [2.44, 6.75], C3 - Adaptive +3.38, C3 - Hybrid +2.98 [1.07, 4.90]. Hybrid - C1 +1.61 [0.21, 3.02], Hybrid - Adaptive
  +0.40 [-0.24, 1.04]. Adaptive - C1 +1.22 [0.42, 2.01].
- Resilience at n = 2,000 (results/MS_v3_resilience): own neighbor fails: Lifeline 100.0, Hybrid 98.2, C3 98.0,
  T2 95.9, C2 33.3, Adaptive 25.2, C1 0.0%. Top 25 hubs: Lifeline 91.2, C3 88.9, Hybrid 88.8, T2 83.0, C2 67.3,
  Adaptive 60.8, C1 54.7. Top 100 hubs: C3 79.9, Hybrid 79.5, T2 71.7, C2 56.3, Lifeline 55.6. Random 10%: 89.7-99.0.

### Single-path fresh-seed test of Hybrid, seeds 111-115, same four snapshots (results/MS_v2; analysis/v2/; amendment 4)
- H1 Hybrid - C1 +0.30 [-0.55, 1.14], 3/4 years, Holm p = 0.035: interval over years includes 0 (not supported).
- H2 Hybrid - Adaptive -0.53 [-0.88, -0.18], 0/4 years: below the -0.5 limit the plan set, so Hybrid does not win both.
- H3 neighbor failure: Hybrid 98.1% vs Adaptive 25.3% (+72.85 [67.61, 78.08]); predicted >= 99%, slightly missed.
- Replications: Adaptive - C1 +0.83 [0.21, 1.45] (4/4); Lifeline - C1 -0.32 [-0.70, 0.05]; Adaptive-random -
  Adaptive -0.10 [-0.40, 0.21] (prediction |d| < 0.3 held); C3 - C1 +0.48 [-0.59, 1.56]; C3 - Adaptive -0.34.
Tables: tables/table_mpp.tex (Table VII) and tables/table_frontier.tex (Table XI) from scripts/make_v2_tables.py.
Paper numbers checked against these files: 43/43.

### Split payments on the full design (12 snapshots, seeds 101-110; results/MS_mpp, results/MS_C2_mpp)
`scripts/run_mpp_full.sh` (configs/MS_mpp_full.json, configs/MS_C2_mpp_full.json; same balances, workloads, targets
and partners as configs/MS.json and MS_C2.json, only the routing differs), then `scripts/run_mpp_year_analysis.sh`
(build_years.py --drop-arms hybrid, analyze_ms.py, make_mpp_tables.py). The four snapshots run first with seeds
101-105 also have Hybrid rows, which are left out. Year values as in the paper; pooled = mean of the four years,
t-interval over years; Holm over P1-P3 (analysis/mpp_years/mpp_full_comparisons.csv):
- P3 Lifeline - C1 +0.93 [0.50, 1.36], 4/4 years, Holm p = 1.1e-7 (single path -0.42 [-0.65, -0.19]).
  Ahead at every n in every year, +0.18 to +1.26 (single path -2.88 to +1.12).
- P2 Adaptive - C1 +1.11 [0.79, 1.42]; P1 Lifeline - Triangle +0.79 [0.56, 1.02]; both 4/4 years.
- C3 - C1 +4.16 [3.03, 5.28]; C3 - Lifeline +3.22 [1.76, 4.69]; C3 - C2 +0.61 [0.39, 0.82]; C2 - Lifeline +2.62
  [1.01, 4.22]; C2 - C1 +3.55; all 4/4 years. C2's best n is 6,400 in every year, C3's 4,000 (2023, 2024) or 6,400.
- Gain over Base: Lifeline 7.01 -> 8.41, C1 7.43 -> 7.48, C3 7.71 -> 11.64, C2 6.33 -> 11.03; Base 47.98 -> 49.00.
Paper: Table VII (tables/table_mpp.tex), Fig. 5 (fig_mpp_success_vs_n.pdf = analysis/mpp_years/fig_ms_success_vs_n.pdf),
supplementary Table S1 (tables/table_years_mpp.tex). 21/21 numbers in the text checked against these files.
Partner rule (paper, Sec. IV): the protocol takes the rule as a parameter; the ranked (eigenvector) rule stays the
pre-specified Lifeline arm, and the spread rule (C3) is recommended for deployment.
Fig. 2's legend now reads "Adaptive (Prop. 3)" (analyze_ms.py re-run on results/MS_years; pooled results unchanged).

### Runs that complete every table (29 Dec 2026, late; plan amendment 5 in results/MS_v2_plan.md)
`scripts/run_complete.sh` (resumable), then `scripts/run_complete_analysis.sh`. All add-ons are paired with the runs
they complete: Base equals the main runs' on every snapshot and seed (checked by build_years.py and analyze_v2.py).
- Fresh seeds 111-115, one snapshot per year: configs/MS_v2_addon.json (T2 and C2, single paths) -> results/MS_v2_addon;
  configs/MS_v3_addon.json (triangle closing and Adaptive-random, split payments) -> results/MS_v3_addon, resilience
  of its Adaptive-random channels in results/MS_v3_addon_resilience. Merged by analyze_v2.py --extra-runs/--extra-res.
  Single paths: T2 - C2 +1.07 [0.13, 2.00] (4/4 years); Lifeline - C2 +0.70 [0.53, 0.87]. Split payments:
  Lifeline - Triangle +0.84 [0.35, 1.33] (4/4); Adaptive-random - Adaptive +0.25 [-0.17, 0.66]; Adaptive-random
  resilience 28.3 / 61.1 / 93.7 (neighbor fails / top 25 hubs / random 10%). Every earlier value of analysis/v2 and
  analysis/v3 is unchanged.
- Full design, 12 snapshots, seeds 101-110: configs/MS_HT.json (Hybrid f = 1/8 and T2, single paths) -> results/MS_HT
  and configs/MS_HT_mpp.json (split payments) -> results/MS_HT_mpp. Year folders: results/MS_years_all (MS + MS_C2 +
  MS_HT; results/MS_years, behind Table V and Fig. 3, is unchanged and equals MS_years_all on all its rows) and
  results/MS_mpp_years (MS_mpp + MS_C2_mpp + MS_HT_mpp; the early Hybrid rows of MS_mpp left out). T2 enters a year
  only at the n run on all three snapshots (build_years.py --partial-arms): n <= 4,000, and n <= 2,000 in 2026.
  Single paths: Hybrid - C1 +0.21 [-0.11, 0.53] (3/4 years); Hybrid - Adaptive -0.49 [-0.67, -0.31] (0/4);
  T2 - C2 +1.19 [0.40, 1.98] (4/4). Split payments: Hybrid - C1 +1.45 [1.00, 1.91] (4/4); Hybrid - Adaptive +0.35
  [0.17, 0.52]; Hybrid - C3 -2.71 [-4.18, -1.23]; T2 - C2 -1.07 [-3.60, 1.46] (1/4), but at every common n up to
  2,000 T2 is ahead in every year (+0.16 to +2.21). All four predictions of amendment 5 held.
  P1-P3 and every other earlier comparison are unchanged (analysis/mpp_years/mpp_full_comparisons.csv).
Tables: tables/table_mpp.tex (Table VII, no empty cell), table_years_mpp.tex (Table S1, now with Hybrid and T2),
table_years_ht.tex (Table S2, new), table_frontier.tex (Table XI, no empty cell). scripts/make_v2_tables.py now writes
only Table XI and stops if a cell is missing; make_mpp_tables.py stops if a fresh-seed comparison is missing.
Structural dashes elsewhere: "none" (empty group, Table VI, make_paper_tables.py) and "ref." (reference rule,
Table VIII, analyze_secondary.py).

### Numbering in the 12-page version (30 Dec 2026, latest)
The main paper is 12 pages (TNSE charges for every page beyond 10) and keeps every result and every answer to a
reviewer; the supplement holds the HRAP proof, the ProfitPilot comparison and the per-year split-payment values.
Main paper: Table I related work; II snapshots (table_years.tex); III on-chain cost; IV main results
(table_years_ms.tex); V Proposition 3 test (table_prop5_years.tex); VI single-path versus split payments
(table_mpp.tex); VII partner rules (table_rules.tex); VIII resilience (table_resilience.tex); IX success versus
resilience (table_frontier.tex); X 2020 snapshot (table_e1.tex); XI budget (table_budget.tex); XII workloads and
balances (table_robust.tex); Fig. 1 pipeline; Fig. 2 each arm's paired difference to the top-up at every n, one
column per year, single-path and split rows (fig_success_vs_n_both.pdf: scripts/context_numbers.py, then
scripts/fig_success_both.py, from analysis/years/diff_to_c1_by_n.csv); the context numbers in the abstract and
Sections I and VI (budget 0.13% of capacity, share of failed payments removed, gain on the targets' own payments) are
in analysis/years/context_numbers.csv;
Fig. 3 predictor (fig_predictor.pdf).
Supplement: Table S1 ProfitPilot comparison; S2 split payments per year (table_years_mpp.tex); S3 Hybrid and T2 per
year (table_years_ht.tex); Fig. S1 HRAP gadgets; Fig. S2 channel funding. Earlier sections of this file use the
numbering of the 18-page version.
