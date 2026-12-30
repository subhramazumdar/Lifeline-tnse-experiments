"""The random-pair control C2 (configs/MS_C2.json, run after the main results at Reviewer 2's request).

    python scripts/build_years.py --ms results/MS --extra results/MS_C2 --out results/MS_years --exclude ...
    cd scripts && python analyze_c2.py --ms ../results/MS --c2 ../results/MS_C2 --years ../results/MS_years \
        --out ../analysis/years

C2 adds n channels of capacity c = B/n between uniformly random non-adjacent node pairs, with the same budget,
seeds, balances and workloads as the other arms (the runner seeds balances and workloads by (seed, condition),
not by arm). Base success in the C2 runs must equal that of the main runs for every (snapshot, seed); the script
stops otherwise. Comparisons are paired within (year, seed), each arm at its own n*, as for P1-P3; pooled values
are the mean of the year means with a t-interval over years and a Wilcoxon signed-rank test over all (year, seed)
pairs. Per snapshot, the same comparison is made within (snapshot, seed). Writes c2_comparisons.csv.
"""
import argparse
import os

import numpy as np
import pandas as pd

from analyze import ci, wilcoxon_p
from analyze_ms import load, at_nstar

PAIRS = [("lifeline", "c2_random_pairs"), ("c1_splice", "c2_random_pairs"), ("c3_random_partner", "c2_random_pairs"),
         ("adaptive", "c2_random_pairs"), ("c2_random_pairs", "base"), ("c1_splice", "base"), ("lifeline", "base")]


def main():
    ap = argparse.ArgumentParser()
    for k in ("ms", "c2", "years", "out"):
        ap.add_argument("--" + k, required=True)
    a = ap.parse_args()
    R, _ = load(a.ms)
    R2, _ = load(a.c2)
    b1 = R[R.arm2 == "base"].set_index(["snap", "seed"]).success
    b2 = R2[R2.arm2 == "base"].set_index(["snap", "seed"]).success
    if not b2.index.isin(b1.index).all() or not np.allclose(b1.loc[b2.index].values, b2.values):
        raise SystemExit("Base success differs between the main and the C2 runs: the runs are not paired")
    print(f"Base identical on all {len(b2)} (snapshot, seed) pairs of the C2 runs")
    snaps = sorted(R2.snap.unique())
    P = pd.concat([R[R.snap.isin(snaps)], R2[R2.arm2 != "base"]], ignore_index=True)
    Sp, nsp = at_nstar(P)

    Y, _ = load(a.years)
    S, nstar = at_nstar(Y)
    years = sorted(Y.snap.unique())
    rows = []
    for x, z in PAIRS:
        per_year, pairs = [], []
        for y in years:
            d = 100 * (S[(y, x)] - S[(y, z)])
            m, lo, hi = ci(d.values)
            per_year.append(m)
            pairs.extend(d.values)
            sn = [s for s in snaps if s.startswith(y)]
            sm = [100 * (Sp[(s, x)] - Sp[(s, z)]).mean() for s in sn]
            rows.append(dict(level="year", year=y, comparison=f"{x} - {z}", n_x=nstar[(y, x)], n_z=nstar[(y, z)],
                             mean=round(m, 2), lo=round(lo, 2), hi=round(hi, 2),
                             min_over_snapshots=round(min(sm), 2), max_over_snapshots=round(max(sm), 2)))
        m, lo, hi = ci(np.array(per_year))
        sm = np.array([100 * (Sp[(s, x)] - Sp[(s, z)]).mean() for s in snaps])
        rows.append(dict(level="pooled", year=f"{len(years)} years", comparison=f"{x} - {z}", mean=round(m, 2),
                         lo=round(lo, 2), hi=round(hi, 2), wilcoxon_p=wilcoxon_p(np.array(pairs)),
                         years_positive=int(sum(v > 0 for v in per_year)), snapshots_positive=int((sm > 0).sum()),
                         snapshots=len(snaps), min_over_snapshots=round(sm.min(), 2), max_over_snapshots=round(sm.max(), 2)))
    for y in years:
        for n in sorted(Y[Y.n > 0].n.unique()):
            g = Y[(Y.snap == y) & (Y.n == n)].pivot_table(index="seed", columns="arm2", values="success")
            for x in ("lifeline", "c1_splice", "c3_random_partner"):
                m, lo, hi = ci(100 * (g[x] - g["c2_random_pairs"]).values)
                rows.append(dict(level="fixed_n", year=y, comparison=f"{x} - c2_random_pairs", n_x=int(n), n_z=int(n),
                                 mean=round(m, 2), lo=round(lo, 2), hi=round(hi, 2)))
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(a.out, "c2_comparisons.csv"), index=False)
    print("C2 n* by year:", {y: nstar[(y, "c2_random_pairs")] for y in years})
    print("C2 n* by snapshot:", {s: nsp[(s, "c2_random_pairs")] for s in snaps})
    with pd.option_context("display.width", 220, "display.max_rows", 300):
        print(T.to_string(index=False))


if __name__ == "__main__":
    main()
