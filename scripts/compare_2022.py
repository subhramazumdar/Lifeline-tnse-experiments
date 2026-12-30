"""The one 2022 instance: the Amboss graph of 25 Nov 2022, set beside the Amboss graph of 16 May 2023 (same source,
same gaps) and the complete graph of that 2023 day. Kept out of the year results (see results/MS/SNAPSHOTS.md).

    cd scripts && python compare_2022.py --root ../results --out ../analysis/years/amboss_2022_comparison.csv

Each value is the mean over the 10 seeds with a 95% t-interval; P1-P3 are taken at each arm's own n*.
"""
import argparse
import glob
import os

import numpy as np
import pandas as pd

from analyze import ci
from analyze_ms import load, at_nstar

B = 600_000_000
GROUPS = {"W_u<a, a<=c/2": "only new channel", "W_u>=a, a<=c/2": "both", "W_u>=a, a>c/2": "top-up favoured",
          "W_u<a, a>c/2": "neither"}


def summarize(parent, name):
    R, info = load(parent)
    R = R[R.snap == name]
    S, nstar = at_nstar(R)
    rows = {}

    def d(x, z):
        v = 100 * (S[(name, x)] - S[(name, z)])
        return ci(v.values)
    rows["Base success (%)"] = ci(100 * S[(name, "base")].values)
    rows["P1 Lifeline - Triangle"] = d("lifeline", "triangle")
    rows["P2 Adaptive - C1"] = d("adaptive", "c1_splice")
    rows["P3 Lifeline - C1"] = d("lifeline", "c1_splice")
    rows["Adaptive - Lifeline"] = d("adaptive", "lifeline")
    for n in sorted(R[R.n > 0].n.unique()):
        g = R[R.n == n].pivot_table(index="seed", columns="arm2", values="success")
        rows[f"Lifeline - C1, n={int(n)}"] = ci(100 * (g["lifeline"] - g["c1_splice"]).values)
    d0 = os.path.join(parent, name)
    p5 = []
    for f in sorted(glob.glob(os.path.join(d0, "dump_tx5k_a250k_s*.npz"))):
        z = np.load(f)
        for n in (1000, 2000, 4000):
            tg = np.zeros(z["phi"].shape[0], dtype=bool)
            tg[z["order"][:n]] = True
            sel = tg[z["src"]] & (z["W_u"] >= 0)
            W, amt = z["W_u"][sel], z["amt"][sel]
            grp = np.where(W < amt, "W_u<a", "W_u>=a").astype(object) + np.where(amt <= (B // n) // 2, ", a<=c/2", ", a>c/2")
            life = (z[f"out_lifeline_{n}"][sel] == 0).astype(float)
            c1 = (z[f"out_c1_{n}"][sel] == 0).astype(float)
            for gname in np.unique(grp):
                k = grp == gname
                p5.append(dict(f=f, n=n, group=gname, diff=100 * (life[k].mean() - c1[k].mean())))
    P = pd.DataFrame(p5)
    for (n, g), sub in P.groupby(["n", "group"]):
        rows[f"Prop. 5 {GROUPS[g]}, n={n}"] = ci(sub["diff"].values)
    return rows, info[name]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cols = {}
    for label, parent, name in [("Amboss 2022-11-25", "MS_validation", "amboss-2022-11-25"),
                                ("Amboss 2023-05-16", "MS_validation", "amboss-2023-05-16"),
                                ("Complete 2023-05-16", "MS", "2023-05-16")]:
        rows, inf = summarize(os.path.join(a.root, parent), name)
        cols[label] = {k: f"{m:+.2f} [{lo:+.2f}, {hi:+.2f}]" for k, (m, lo, hi) in rows.items()}
        cols[label]["nodes / channels / BTC"] = f"{inf['nodes']:,} / {inf['channels']:,} / {inf['capacity_btc']:,.0f}"
        cols[label]["single-channel share"] = f"{100 * inf['degree1_share']:.1f}%"
    T = pd.DataFrame(cols)
    T.to_csv(a.out)
    with pd.option_context("display.width", 250, "display.max_colwidth", 40):
        print(T.to_string())


if __name__ == "__main__":
    main()
