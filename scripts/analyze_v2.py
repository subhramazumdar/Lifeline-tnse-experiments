"""Fresh-seed test of the success-resilience rules (plan: results/MS_v2_plan.md, part 1 and its amendment).

    cd scripts && python analyze_v2.py --runs ../results/MS_v2 --res ../results/MS_v2_resilience --out ../analysis/v2

Year value = mean over the year's 3 snapshots, per seed; each arm at its own best n per year (n in 1000, 2000,
4000); pooled = mean of the 4 year means, t-interval over years; Wilcoxon signed-rank over the 40 (year, seed)
pairs; Holm over the three primary comparisons (H1, H2 on success; H3 on neighbor-failure resilience).
Resilience values are at n = 2,000 (neighbor failure is computed at n = 2,000 only), as in Section VII-G.
Writes v2_comparisons.csv, v2_frontier.csv and v2_summary.json.

Add-on runs on the same snapshots, seeds, balances and workloads (configs/MS_v2_addon.json: T2 and C2 with single
paths; configs/MS_v3_addon.json: triangle closing and Adaptive-random with split payments) are merged with
--extra-runs and their resilience rows with --extra-res; their Base rows must equal those of the main run.
"""
import argparse
import glob
import json
import os

import numpy as np
import pandas as pd

from analyze import ci, holm, wilcoxon_p

YEARS = ["2023", "2024", "2025", "2026"]
SETS = dict(
    # part 1: single path, fresh seeds 111-115, 12 snapshots
    v2=dict(arms=["base", "c1_splice", "lifeline", "c3_random_partner", "adaptive", "adaptive_random", "hybrid",
                  "target_pairs", "c2_random_pairs"],
            primary=[("hybrid", "c1_splice"), ("hybrid", "adaptive")], primary_resilience=True,
            secondary=[("adaptive_random", "adaptive"), ("c3_random_partner", "c1_splice"),
                       ("c3_random_partner", "adaptive"), ("lifeline", "c1_splice"), ("adaptive", "c1_splice"),
                       ("adaptive", "lifeline"), ("adaptive_random", "c1_splice"), ("hybrid", "lifeline"),
                       ("hybrid", "c3_random_partner"), ("target_pairs", "c2_random_pairs"),
                       ("c2_random_pairs", "lifeline"), ("c3_random_partner", "c2_random_pairs"),
                       ("c1_splice", "c2_random_pairs"), ("lifeline", "c2_random_pairs"), ("target_pairs", "lifeline")],
            resil_arms=("hybrid", "adaptive", "adaptive_random", "c3_random_partner", "lifeline"),
            frontier=["c1_splice", "adaptive", "adaptive_random", "hybrid", "c3_random_partner", "lifeline",
                      "target_pairs", "c2_random_pairs"]),
    # amendment 3: split payments, fresh seeds 111-115, one snapshot per year
    v3=dict(arms=["base", "c1_splice", "lifeline", "c3_random_partner", "adaptive", "hybrid", "target_pairs",
                  "c2_random_pairs", "adaptive_random", "triangle"],
            primary=[("lifeline", "c1_splice"), ("c2_random_pairs", "lifeline"), ("target_pairs", "c2_random_pairs")],
            primary_resilience=False,
            secondary=[("hybrid", "c1_splice"), ("hybrid", "adaptive"), ("adaptive", "c1_splice"),
                       ("c3_random_partner", "c2_random_pairs"), ("target_pairs", "lifeline"),
                       ("target_pairs", "c3_random_partner"), ("target_pairs", "c1_splice"),
                       ("c2_random_pairs", "c1_splice"), ("c3_random_partner", "c1_splice"),
                       ("c3_random_partner", "lifeline"), ("c3_random_partner", "adaptive"),
                       ("c3_random_partner", "hybrid"), ("lifeline", "triangle"), ("adaptive_random", "adaptive"),
                       ("adaptive_random", "c1_splice")],
            resil_arms=("lifeline", "c3_random_partner", "adaptive", "hybrid", "target_pairs", "c2_random_pairs",
                        "adaptive_random"),
            frontier=["c1_splice", "lifeline", "adaptive", "adaptive_random", "hybrid", "c3_random_partner",
                      "c2_random_pairs", "target_pairs"]))


def load_runs(d):
    fr = []
    for f in glob.glob(os.path.join(d, "*", "rows_*.csv")):
        x = pd.read_csv(f)
        x["snap"] = os.path.basename(os.path.dirname(f))
        fr.append(x)
    R = pd.concat(fr, ignore_index=True)
    R["rule"] = R["rule"].fillna("") if "rule" in R else ""
    R["arm"] = np.where(R["arm"] == "rule", R["rule"], R["arm"])     # partner rules (triangle) as arms
    R["year"] = R.snap.str[:4]
    return R


def merge_extra(R, d):
    """Rows of an add-on run on the same snapshots and seeds; its Base must equal the main run's."""
    X = load_runs(d)
    for (snap, seed), g in X[X.arm == "base"].groupby(["snap", "seed"]):
        b0 = R[(R.arm == "base") & (R.snap == snap) & (R.seed == seed)].success
        if len(b0) != 1 or not np.isclose(b0.iloc[0], g.success.iloc[0]):
            raise SystemExit(f"{d} {snap} seed {seed}: Base differs from the main run; the runs are not paired")
    X = X[X.arm != "base"]
    both = set(X.arm) & set(R.arm)
    if both:
        raise SystemExit(f"{d}: arms {both} are also in the main run")
    return pd.concat([R, X[X.snap.isin(R.snap.unique())]], ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    for k in ("runs", "res", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--set", default="v2", choices=sorted(SETS))
    ap.add_argument("--seeds", default="", help="comma-separated seeds to keep (default: all)")
    ap.add_argument("--extra-runs", default="", help="comma-separated add-on run folders (results/MS_v2_addon)")
    ap.add_argument("--extra-res", default="", help="comma-separated resilience folders of the add-on runs")
    a = ap.parse_args()
    X = SETS[a.set]
    ARMS, PRIMARY, SECONDARY = X["arms"], X["primary"], X["secondary"]
    os.makedirs(a.out, exist_ok=True)
    R = load_runs(a.runs)
    for d in [x for x in a.extra_runs.split(",") if x]:
        R = merge_extra(R, d)
    if a.seeds:
        R = R[R.seed.isin([int(x) for x in a.seeds.split(",")])]
    done = R.groupby("snap").seed.nunique()
    print("seeds per snapshot:", done.to_dict())
    Y = R.groupby(["year", "arm", "n", "seed"]).success.mean().reset_index()   # year value per seed
    S, nstar = {}, {}
    for (y, arm), g in Y.groupby(["year", "arm"]):
        m = g.groupby("n").success.mean()
        nstar[(y, arm)] = int(m.idxmax())
        S[(y, arm)] = g[g.n == nstar[(y, arm)]].set_index("seed").success.sort_index()

    # resilience at n = 2,000, per (year, seed): neighbor failure and top-25 hubs (single-channel targets in the LCC)
    qf = [f for d in [a.res] + [x for x in a.extra_res.split(",") if x] for f in glob.glob(os.path.join(d, "*", "rows_s*.csv"))]
    Q = pd.concat([pd.read_csv(f).assign(snap=os.path.basename(os.path.dirname(f))) for f in qf], ignore_index=True) \
        if qf else pd.DataFrame(columns=["snap", "seed", "arm", "n", "scenario", "targets_in_lcc", "single_targets_in_lcc"])
    have_res = bool(qf)
    Q["year"] = Q.snap.str[:4]
    if a.seeds:
        Q = Q[Q.seed.isin([int(x) for x in a.seeds.split(",")])]
    Q2 = Q[Q.n == 2000]
    resil = {}
    for scen, col in [("neighbor", "single_targets_in_lcc"), ("top10", "targets_in_lcc"), ("top25", "targets_in_lcc"),
                      ("top100", "targets_in_lcc"), ("rand10", "targets_in_lcc")]:
        z = Q2[Q2.scenario == scen].groupby(["year", "arm", "seed"])[col].mean().reset_index()
        for (y, arm), g in z.groupby(["year", "arm"]):
            resil[(scen, y, arm)] = g.set_index("seed")[col].sort_index()

    rows, primary_p = [], []

    def compare(x, z, kind, scen=None):
        per_year, pairs = [], []
        for y in YEARS:
            if kind == "success":
                d = 100 * (S[(y, x)] - S[(y, z)])
            else:
                d = 100 * (resil[(scen, y, x)] - resil[(scen, y, z)])
            per_year.append(d.mean())
            pairs.extend(d.values)
        m, lo, hi = ci(np.array(per_year))
        return dict(comparison=f"{x} - {z}", measure=kind if kind == "success" else f"resilience {scen}",
                    mean=round(m, 2), lo=round(lo, 2), hi=round(hi, 2), wilcoxon_p=wilcoxon_p(np.array(pairs)),
                    years_positive=int(sum(v > 0 for v in per_year)),
                    per_year=" ".join(f"{v:+.2f}" for v in per_year))

    for x, z in PRIMARY:
        r = compare(x, z, "success"); r["role"] = "primary"; rows.append(r)
    if X["primary_resilience"] and have_res:
        r = compare("hybrid", "adaptive", "resilience", "neighbor"); r["role"] = "primary"; rows.append(r)
    adj = holm([r["wilcoxon_p"] for r in rows])
    for r, p in zip(rows, adj):
        r["holm_p"] = float(p)
    for x, z in SECONDARY:
        r = compare(x, z, "success"); r["role"] = "secondary"; rows.append(r)
    for scen in (("neighbor", "top25", "rand10") if have_res else ()):
        for x in X["resil_arms"]:
            if x == "hybrid" and scen == "neighbor":
                continue
            r = compare(x, "c1_splice", "resilience", scen); r["role"] = "resilience"; rows.append(r)
    if "target_pairs" in ARMS and "c2_random_pairs" in ARMS:
        for n in sorted(Y[Y.arm == "target_pairs"].n.unique()):
            per = []
            for y in YEARS:
                g = Y[(Y.year == y) & (Y.n == n)].pivot_table(index="seed", columns="arm", values="success")
                if "target_pairs" in g and "c2_random_pairs" in g:
                    per.append(100 * (g["target_pairs"] - g["c2_random_pairs"]).mean())
            if len(per) >= 2:
                m, lo, hi = ci(np.array(per))
                rows.append(dict(comparison="target_pairs - c2_random_pairs", measure=f"success at n={int(n)}",
                                 mean=round(m, 2), lo=round(lo, 2), hi=round(hi, 2), role="fixed_n",
                                 years_positive=int(sum(v > 0 for v in per)),
                                 per_year=" ".join(f"{v:+.2f}" for v in per)))
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(a.out, f"{a.set}_comparisons.csv"), index=False)

    fr = []
    for arm in X["frontier"]:
        succ = [S[(y, arm)].mean() * 100 for y in YEARS]
        gain = [(S[(y, arm)] - S[(y, "base")]).mean() * 100 for y in YEARS]
        m, lo, hi = ci(np.array(succ))
        r = dict(arm=arm, success=round(m, 2), success_lo=round(lo, 2), success_hi=round(hi, 2),
                 gain_over_base=round(float(np.mean(gain)), 2), nstar=" ".join(str(nstar[(y, arm)]) for y in YEARS))
        for scen in ("neighbor", "top10", "top25", "top100", "rand10"):
            r[f"resil_{scen}"] = round(float(np.mean([resil[(scen, y, arm)].mean() * 100 for y in YEARS])), 1) \
                if have_res and all((scen, y, arm) in resil for y in YEARS) else np.nan
        fr.append(r)
    F = pd.DataFrame(fr)
    F.to_csv(os.path.join(a.out, f"{a.set}_frontier.csv"), index=False)
    share_new = R[(R.n == 2000) & R.arm.isin(["adaptive", "adaptive_random", "hybrid"])].groupby("arm").adaptive_share_new.mean() \
        if "adaptive_share_new" in R else pd.Series(dtype=float)
    json.dump(dict(nstar={f"{y} {arm}": nstar[(y, arm)] for (y, arm) in nstar}, share_new_channel_full_c=share_new.to_dict(),
                   seeds_per_snapshot=done.to_dict()), open(os.path.join(a.out, f"{a.set}_summary.json"), "w"), indent=1)
    with pd.option_context("display.width", 250, "display.max_rows", 200, "display.max_columns", 30):
        print(T.to_string(index=False))
        print(F.to_string(index=False))


if __name__ == "__main__":
    main()
