"""Split payments on the full design: comparison with single-path routing (tables of Section VI-C). Do not edit
the outputs by hand.

    cd scripts && PYTHONPATH=.:.. python make_mpp_tables.py --single ../results/MS_years --split ../results/MS_mpp_years \
        --fresh ../analysis/v3/v3_comparisons.csv --out ../tables --csv ../analysis/mpp_years

Both year folders are made by build_years.py (each year the mean of its three snapshots, per seed), from the
single-path runs (results/MS + results/MS_C2 + results/MS_HT, in results/MS_years_all) and from the split-payment
runs (results/MS_mpp + results/MS_C2_mpp + results/MS_HT_mpp; the early Hybrid rows of results/MS_mpp left out).
T2 runs only where 2n <= nodes, so its best n is taken over the n run on all three snapshots of a year. Each arm at its own best n per year; pooled = mean of the four year means, t-interval over years;
Wilcoxon signed-rank over the 40 (year, seed) pairs; Holm over P1-P3 within each routing mode.
Writes tables/table_mpp.tex (comparisons, single path / split payments / split payments on fresh seeds),
tables/table_years_mpp.tex (success per year with split payments), tables/table_years_ht.tex (Hybrid and T2 per year
with single paths) and analysis/mpp_years/mpp_full_comparisons.csv, mpp_full_fixed_n.csv.
"""
import argparse
import os

import numpy as np
import pandas as pd

from analyze import ci, holm, wilcoxon_p
from analyze_ms import at_nstar, load

ARMS = ["base", "lifeline", "c1_splice", "c2_random_pairs", "c3_random_partner", "adaptive", "triangle", "hybrid",
        "target_pairs"]
NAME = {"lifeline": "Lifeline", "c1_splice": "C1", "c3_random_partner": "C3", "adaptive": "Adaptive",
        "triangle": "Triangle", "c2_random_pairs": "C2", "base": "Base", "target_pairs": "T2", "hybrid": "Hybrid"}
PRIMARY = [("P1", "lifeline", "triangle"), ("P2", "adaptive", "c1_splice"), ("P3", "lifeline", "c1_splice")]
OTHER = [("c3_random_partner", "c1_splice"), ("c3_random_partner", "lifeline"), ("c3_random_partner", "adaptive"),
         ("lifeline", "c2_random_pairs"), ("c3_random_partner", "c2_random_pairs"), ("c1_splice", "c2_random_pairs"),
         ("lifeline", "base"), ("c1_splice", "base"), ("c3_random_partner", "base"), ("c2_random_pairs", "base"),
         ("hybrid", "c1_splice"), ("hybrid", "c3_random_partner"), ("hybrid", "adaptive"), ("hybrid", "lifeline"),
         ("hybrid", "base"), ("target_pairs", "c2_random_pairs"), ("target_pairs", "lifeline"),
         ("target_pairs", "c3_random_partner"), ("target_pairs", "base")]


def comparisons(Y):
    S, nstar = at_nstar(Y)
    years = sorted(Y.snap.unique())
    out = []
    for tag, x, z in [(t, x, z) for t, x, z in PRIMARY] + [("S", x, z) for x, z in OTHER]:
        per, pairs = [], []
        for y in years:
            d = 100 * (S[(y, x)] - S[(y, z)])
            per.append(d.mean())
            pairs.extend(d.values)
        m, lo, hi = ci(np.array(per))
        out.append(dict(tag=tag, comparison=f"{x} - {z}", mean=m, lo=lo, hi=hi, wilcoxon_p=wilcoxon_p(np.array(pairs)),
                        years_positive=int(sum(v > 0 for v in per)), per_year=" ".join(f"{v:+.2f}" for v in per),
                        nstar_x=" ".join(str(nstar[(y, x)]) for y in years),
                        nstar_z=" ".join(str(nstar[(y, z)]) for y in years)))
    T = pd.DataFrame(out)
    prim = T.tag != "S"
    T.loc[prim, "holm_p"] = holm(T.loc[prim, "wilcoxon_p"].values)
    return T, S, nstar


def fmt(m, lo, hi):
    s = lambda v: f"{v:+.2f}".replace("-", "$-$")
    u = lambda v: f"{v:.2f}".replace("-", "$-$")
    return f"{s(m)} [{u(lo)}, {u(hi)}]"


def main():
    ap = argparse.ArgumentParser()
    for k in ("single", "split", "fresh", "out", "csv"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--fresh-runs", default="", help="results/MS_v3_mpp, for the Base success of the fresh seeds")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    os.makedirs(a.csv, exist_ok=True)
    Y1, _ = load(a.single)
    Y2, _ = load(a.split)
    T1, S1, n1 = comparisons(Y1)
    T2, S2, n2 = comparisons(Y2)
    T1["mode"], T2["mode"] = "single", "split"
    T = pd.concat([T1, T2], ignore_index=True)
    T.to_csv(os.path.join(a.csv, "mpp_full_comparisons.csv"), index=False)
    V = pd.read_csv(a.fresh)
    years = sorted(Y2.snap.unique())
    # fixed-n Lifeline - C1 with split payments, per year (range over years and n)
    fx = []
    for y in years:
        for n in sorted(Y2[Y2.n > 0].n.unique()):
            g = Y2[(Y2.snap == y) & (Y2.n == n)].pivot_table(index="seed", columns="arm2", values="success")
            g1 = Y1[(Y1.snap == y) & (Y1.n == n)].pivot_table(index="seed", columns="arm2", values="success")
            for x, z in [("lifeline", "c1_splice"), ("c3_random_partner", "c1_splice"), ("lifeline", "c2_random_pairs"),
                         ("hybrid", "c1_splice"), ("target_pairs", "c2_random_pairs")]:
                for mode, gg in (("", g), ("single: ", g1)):
                    if x in gg and z in gg:      # T2 only where it was run on all three snapshots of the year
                        fx.append(dict(year=y, n=int(n), comparison=f"{mode}{x} - {z}", mean=100 * (gg[x] - gg[z]).mean()))
    pd.DataFrame(fx).to_csv(os.path.join(a.csv, "mpp_full_fixed_n.csv"), index=False)

    rows = []
    b1 = np.mean([100 * S1[(y, "base")].mean() for y in years])
    b2 = np.mean([100 * S2[(y, "base")].mean() for y in years])
    b3 = "--"
    if a.fresh_runs:
        F, _ = load(a.fresh_runs)
        b3 = f"{100 * F[F.arm2 == 'base'].groupby('snap').success.mean().mean():.2f}"
    rows.append(("Base success (\\%)", f"{b1:.2f}", f"{b2:.2f}", b3))
    order = ["lifeline - c1_splice", "adaptive - c1_splice", "c3_random_partner - c1_splice", "lifeline - triangle",
             "c3_random_partner - lifeline", "lifeline - c2_random_pairs", "c3_random_partner - c2_random_pairs",
             "c1_splice - c2_random_pairs", "hybrid - c1_splice", "target_pairs - c2_random_pairs"]
    for comp in order:
        x, z = comp.split(" - ")
        cells = []
        for TT in (T1, T2):
            r = TT[TT.comparison == comp].iloc[0]
            cells.append(fmt(r["mean"], r.lo, r.hi))
        w = V[(V.measure == "success") & (V.comparison == comp)]
        w2 = V[(V.measure == "success") & (V.comparison == f"{z} - {x}")]
        if len(w):
            cells.append(fmt(w.iloc[0]["mean"], w.iloc[0].lo, w.iloc[0].hi))
        elif len(w2):
            cells.append(fmt(-w2.iloc[0]["mean"], -w2.iloc[0].hi, -w2.iloc[0].lo))
        else:
            raise SystemExit(f"{comp}: not in {a.fresh}")
        rows.append((f"{NAME[x]} $-$ {NAME[z]}", *cells))
    with open(os.path.join(a.out, "table_mpp.tex"), "w") as f:
        f.write("% generated by scripts/make_mpp_tables.py -- do not edit by hand\n")
        f.write("\\begin{tabular}{@{}llll@{}}\n\\toprule\n")
        f.write(" & \\multicolumn{2}{c}{12 snapshots, seeds 101 to 110} & 4 snapshots, seeds 111 to 115\\\\\n")
        f.write("\\cmidrule(lr){2-3}\\cmidrule(l){4-4}\n & Single path & Split payments & Split payments\\\\\n\\midrule\n")
        for r in rows:
            f.write(" & ".join(r) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")

    # success per year with split payments, each arm at its own best n
    with open(os.path.join(a.out, "table_years_mpp.tex"), "w") as f:
        f.write("% generated by scripts/make_mpp_tables.py -- do not edit by hand\n")
        f.write("\\begin{tabular}{lrrrrrrrrrr}\n\\toprule\n")
        f.write("Year & Base & Lifeline & C1 & C2 & C3 & Adaptive & Triangle & Hybrid & T2 & Lifeline$-$C1 \\\\\n\\midrule\n")
        for y in years:
            cells = [y, f"{100 * S2[(y, 'base')].mean():.2f}"]
            for arm in ARMS[1:]:
                cells.append(f"{100 * S2[(y, arm)].mean():.2f} ({n2[(y, arm)]:,})")
            d = 100 * (S2[(y, "lifeline")] - S2[(y, "c1_splice")])
            m, lo, hi = ci(d.values)
            cells.append(fmt(m, lo, hi))
            f.write(" & ".join(cells) + " \\\\\n")
        r = T2[T2.comparison == "lifeline - c1_splice"].iloc[0]
        f.write("\\midrule\nPooled (4 years) & & & & & & & & & & " + fmt(r["mean"], r.lo, r.hi) + " \\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")

    # Hybrid and T2 per year with single paths, each arm at its own best n, next to C1 and C2
    with open(os.path.join(a.out, "table_years_ht.tex"), "w") as f:
        f.write("% generated by scripts/make_mpp_tables.py -- do not edit by hand\n")
        f.write("\\begin{tabular}{lrrrrrrr}\n\\toprule\n")
        f.write("Year & Base & C1 & C2 & Hybrid & T2 & Hybrid$-$C1 & T2$-$C2 \\\\\n\\midrule\n")
        for y in years:
            cells = [y, f"{100 * S1[(y, 'base')].mean():.2f}"]
            for arm in ("c1_splice", "c2_random_pairs", "hybrid", "target_pairs"):
                cells.append(f"{100 * S1[(y, arm)].mean():.2f} ({n1[(y, arm)]:,})")
            for x, z in (("hybrid", "c1_splice"), ("target_pairs", "c2_random_pairs")):
                cells.append(fmt(*ci((100 * (S1[(y, x)] - S1[(y, z)])).values)))
            f.write(" & ".join(cells) + " \\\\\n")
        r1 = T1[T1.comparison == "hybrid - c1_splice"].iloc[0]
        r2 = T1[T1.comparison == "target_pairs - c2_random_pairs"].iloc[0]
        f.write("\\midrule\nPooled (4 years) & & & & & & " + fmt(r1["mean"], r1.lo, r1.hi) + " & "
                + fmt(r2["mean"], r2.lo, r2.hi) + " \\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")
    with pd.option_context("display.width", 250, "display.max_rows", 100):
        print(T[["mode", "tag", "comparison", "mean", "lo", "hi", "wilcoxon_p", "holm_p", "years_positive",
                 "per_year", "nstar_x", "nstar_z"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
