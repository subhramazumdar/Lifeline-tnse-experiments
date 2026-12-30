"""Split (multi-path) payments versus single-path payments (plan: results/MS_v2_plan.md, part 2).

    cd scripts && python analyze_mpp.py --single ../results/MS --mpp ../results/MS_mpp --out ../analysis/mpp

The split-payment runs use the MS.json design on one snapshot per year (2023-11-25, 2024-11-25, 2025-11-25,
2026-11-15), seeds 101-105, with the same balances, workloads, targets and partners as the single-path runs (same
seeds and condition id; the routing alone differs). Comparisons are paired within (snapshot, seed). Each arm at its
own best n per snapshot and routing mode; pooled = mean over the four snapshots (one per year), t-interval over
them. Writes mpp_by_n.csv, mpp_comparisons.csv and mpp_base.csv.
"""
import argparse
import os

import numpy as np
import pandas as pd

from analyze import ci
from analyze_ms import at_nstar, load

COMPS = [("lifeline", "c1_splice"), ("adaptive", "c1_splice"), ("lifeline", "triangle"),
         ("c3_random_partner", "c1_splice"), ("hybrid", "c1_splice"), ("hybrid", "adaptive"),
         ("lifeline", "base"), ("c1_splice", "base"), ("lifeline", "c2_random_pairs"),
         ("c3_random_partner", "c2_random_pairs"), ("c1_splice", "c2_random_pairs"), ("adaptive", "c2_random_pairs"),
         ("c2_random_pairs", "base"), ("c3_random_partner", "lifeline")]


def main():
    ap = argparse.ArgumentParser()
    for k in ("single", "mpp", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--c2single", default="")
    ap.add_argument("--c2mpp", default="")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    M, _ = load(a.mpp)
    S, _ = load(a.single)
    snaps = sorted(M.snap.unique())
    seeds = sorted(M.seed.unique())
    S = S[S.snap.isin(snaps) & S.seed.isin(seeds) & (S.arm2 != "revive") & (S.arm2 != "ideal")]
    if a.c2single and a.c2mpp:
        # the random-pair control C2 (separate runs with the same seeds, balances and workloads): its Base must
        # equal the main runs' Base in both routing modes
        for X, d in ((S, a.c2single), (M, a.c2mpp)):
            C, _ = load(d)
            C = C[C.snap.isin(snaps) & C.seed.isin(seeds)]
            b1 = X[X.arm2 == "base"].set_index(["snap", "seed"]).success.sort_index()
            b2 = C[C.arm2 == "base"].set_index(["snap", "seed"]).success.sort_index()
            if not (b1.index.equals(b2.index) and (b1.values == b2.values).all()):
                raise SystemExit(f"Base differs between {d} and the main runs")
            X.drop(X.index[X.arm2 == "c2_random_pairs"], inplace=True)
            if X is S:
                S = pd.concat([S, C[C.arm2 != "base"]], ignore_index=True)
            else:
                M = pd.concat([M, C[C.arm2 != "base"]], ignore_index=True)
        print("C2 runs paired: Base identical in both routing modes")
    M["mode"], S["mode"] = "split", "single"
    A = pd.concat([S, M], ignore_index=True)
    # Base and access failures
    b = A[A.arm2 == "base"].groupby(["snap", "mode"])[["success", "fail_access_sender", "fail_access_receiver",
                                                        "fail_transit"]].mean().mul(100).round(2)
    b.to_csv(os.path.join(a.out, "mpp_base.csv"))
    rows = []
    # by n: Lifeline - C1 and Adaptive - C1, single versus split
    for (snap, mode, n), g in A[A.n > 0].groupby(["snap", "mode", "n"]):
        p = g.pivot_table(index="seed", columns="arm2", values="success")
        for x, z in [("lifeline", "c1_splice"), ("adaptive", "c1_splice"), ("c3_random_partner", "c1_splice")]:
            m, lo, hi = ci(100 * (p[x] - p[z]).values)
            rows.append(dict(snap=snap, mode=mode, n=int(n), comparison=f"{x} - {z}", mean=round(m, 2),
                             lo=round(lo, 2), hi=round(hi, 2)))
    byn = pd.DataFrame(rows)
    byn.to_csv(os.path.join(a.out, "mpp_by_n.csv"), index=False)
    out = []
    for mode in ("single", "split"):
        X = A[A["mode"] == mode]
        St, nstar = at_nstar(X)
        for x, z in COMPS:
            if (snaps[0], x) not in St or (snaps[0], z) not in St:
                continue
            per = [100 * (St[(s, x)] - St[(s, z)]).mean() for s in snaps]
            m, lo, hi = ci(np.array(per))
            out.append(dict(mode=mode, comparison=f"{x} - {z}", mean=round(m, 2), lo=round(lo, 2), hi=round(hi, 2),
                            per_snapshot=" ".join(f"{v:+.2f}" for v in per),
                            nstar_x=" ".join(str(nstar[(s, x)]) for s in snaps),
                            nstar_z=" ".join(str(nstar[(s, z)]) for s in snaps)))
    C = pd.DataFrame(out)
    C.to_csv(os.path.join(a.out, "mpp_comparisons.csv"), index=False)
    with pd.option_context("display.width", 250, "display.max_rows", 300):
        print(b.to_string())
        print(C.to_string(index=False))
        print(byn[byn.comparison == "lifeline - c1_splice"].pivot_table(index=["snap", "n"], columns="mode",
                                                                         values="mean").to_string())


if __name__ == "__main__":
    main()
