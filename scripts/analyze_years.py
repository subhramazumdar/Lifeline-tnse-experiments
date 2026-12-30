"""Year-level diagnostics that need the per-snapshot payment dumps, plus the spread between
the snapshots of a year.

    cd scripts && python analyze_years.py --ms ../results/MS --years ../results/MS_years --out ../analysis/years

Run scripts/build_years.py and scripts/analyze_ms.py on results/MS_years first; this script
reads the same rows and uses analyze_ms.load / at_nstar for each year's n*. Every year value is
the mean over that year's snapshots, taken per seed, so each snapshot of a year has equal weight;
intervals are 95% t-intervals over the 10 seeds of those year means.

Writes
  years_within_spread.csv  per year and comparison: the paired difference at the year's n* of each
                           arm, for each member snapshot, and its minimum and maximum over them
  years_fixed_n.csv        per year, n and comparison: year-mean paired difference with a t-CI over seeds
  years_prop5_2x2.csv      Proposition 5, both conditions, at n = 1000, 2000, 4000
  years_gain_split.csv     gain over Base on targets' own payments and on all other payments
  years_facts.csv          failing senders, Base failure breakdown, Lifeline channel use and
                           partner fee revenue at the year's Lifeline n*
  snapshot_eigen.csv       per snapshot: largest entry of the unit eigenvector, median degree of
                           the 100 top-ranked nodes
"""
import argparse
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

from analyze import ci
from analyze_ms import load, at_nstar

COMPS = [("P1", "lifeline", "triangle"), ("P2", "adaptive", "c1_splice"), ("P3", "lifeline", "c1_splice"),
         ("S", "lifeline", "c3_random_partner"), ("S", "adaptive", "lifeline"), ("S", "lifeline", "base"),
         ("S", "c1_splice", "base"), ("S", "triangle", "base"), ("S", "revive", "base"), ("S", "ideal", "base")]
B = 600_000_000


def per_seed(R, snap, arm, n):
    g = R[(R.snap == snap) & (R.arm2 == arm) & (R.n == n)]
    return g.set_index("seed").success.sort_index()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ms", required=True)
    ap.add_argument("--years", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--eigen", action="store_true", help="also compute snapshot_eigen.csv (loads every graph)")
    ap.add_argument("--graph-dir", default="", help="where to look for a graph whose run-time path no longer exists")
    ap.add_argument("--pooled", default="", help="analysis/years_ms/pooled_out_of_sample.csv: also write table_years_ms.tex")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    Y, yinfo = load(a.years)
    S_y, nstar_y = at_nstar(Y)
    members = {y: json.load(open(os.path.join(a.years, y, "run_info.json")))["members"] for y in sorted(Y.snap.unique())}
    R, _ = load(a.ms)

    # spread between the snapshots of a year, at the year's n* of each arm
    rows = []
    for y, mem in members.items():
        for tag, x, z in COMPS:
            if (y, x) not in nstar_y or (y, z) not in nstar_y:
                continue
            nx, nz = nstar_y[(y, x)], nstar_y[(y, z)]
            vals = {}
            for s in mem:
                d = 100 * (per_seed(R, s, x, nx) - per_seed(R, s, z, nz))
                vals[s] = d.mean()
            yd = 100 * (S_y[(y, x)] - S_y[(y, z)])
            m, lo, hi = ci(yd.values)
            rows.append(dict(year=y, tag=tag, comparison=f"{x} - {z}", n_x=nx, n_z=nz, year_mean=round(m, 2),
                             lo=round(lo, 2), hi=round(hi, 2), snapshots=len(mem),
                             min_over_snapshots=round(min(vals.values()), 2), max_over_snapshots=round(max(vals.values()), 2),
                             per_snapshot=json.dumps({k: round(v, 2) for k, v in vals.items()})))
    pd.DataFrame(rows).to_csv(os.path.join(a.out, "years_within_spread.csv"), index=False)

    # fixed-n differences per year
    rows = []
    for y in members:
        for n in sorted(Y[Y.n > 0].n.unique()):
            for x, z in [("lifeline", "c1_splice"), ("lifeline", "triangle"), ("lifeline", "c3_random_partner"),
                         ("adaptive", "lifeline"), ("adaptive", "c1_splice")]:
                d = 100 * (per_seed(Y, y, x, n) - per_seed(Y, y, z, n))
                if d.notna().all() and len(d):
                    m, lo, hi = ci(d.values)
                    rows.append(dict(year=y, n=int(n), comp=f"{x}-{z}", mean=round(m, 2), lo=round(lo, 2), hi=round(hi, 2)))
    pd.DataFrame(rows).to_csv(os.path.join(a.out, "years_fixed_n.csv"), index=False)

    # per-snapshot, per-seed records from the payment dumps
    p5, split, nfail = [], [], []
    for y, mem in members.items():
        for s in mem:
            d = os.path.join(a.ms, s)
            for f in sorted(glob.glob(os.path.join(d, "dump_tx5k_a250k_s*.npz"))):
                seed = int(f.rsplit("_s", 1)[1].split(".")[0])
                z = np.load(f)
                nfail.append(dict(year=y, snapshot=s, seed=seed, failing=int((z["phi"] > 0).sum())))
                ok0 = z["out_base"] == 0
                for n in (1000, 2000, 4000):
                    if f"out_lifeline_{n}" not in z.files:
                        continue
                    tg = np.zeros(z["phi"].shape[0], dtype=bool)
                    tg[z["order"][:n]] = True
                    own = tg[z["src"]] | tg[z["dst"]]
                    for arm, key in (("Lifeline", "lifeline"), ("C1", "c1"), ("C3", "c3")):
                        ok = z[f"out_{key}_{n}"] == 0
                        split.append(dict(year=y, snapshot=s, seed=seed, n=n, arm=arm, own_share=own.mean(),
                                          gain_own_pp=100 * (ok[own].sum() - ok0[own].sum()) / own.size,
                                          gain_other_pp=100 * (ok[~own].sum() - ok0[~own].sum()) / own.size))
                    sel = tg[z["src"]] & (z["W_u"] >= 0)
                    W, amt = z["W_u"][sel], z["amt"][sel]
                    grp = np.where(W < amt, "W_u<a", "W_u>=a").astype(object) + np.where(amt <= (B // n) // 2, ", a<=c/2", ", a>c/2")
                    life = (z[f"out_lifeline_{n}"][sel] == 0).astype(float)
                    c1 = (z[f"out_c1_{n}"][sel] == 0).astype(float)
                    for g in np.unique(grp):
                        k = grp == g
                        p5.append(dict(year=y, snapshot=s, seed=seed, n=n, group=g, payments=int(k.sum()),
                                       life=life[k].mean(), c1=c1[k].mean()))
    P5, SP, NF = pd.DataFrame(p5), pd.DataFrame(split), pd.DataFrame(nfail)
    P5.to_csv(os.path.join(a.out, "per_seed_prop5_2x2.csv"), index=False)

    rows = []
    for (y, n, g), sub in P5.groupby(["year", "n", "group"]):
        sub = sub.assign(diff=100 * (sub.life - sub.c1))
        per = sub.groupby("seed")["diff"].mean()          # mean over the year's snapshots, per seed
        m, lo, hi = ci(per.values)
        snap_means = sub.groupby("snapshot")[["life", "c1", "diff"]].mean()
        rows.append(dict(year=y, n=n, c_half=(B // n) // 2, group=g, payments=int(sub.payments.sum()),
                         snapshots_with_group=len(snap_means),
                         lifeline_success=round(100 * snap_means.life.mean(), 1), c1_success=round(100 * snap_means.c1.mean(), 1),
                         lifeline_minus_c1=round(m, 2), lo=round(lo, 2), hi=round(hi, 2),
                         min_over_snapshots=round(snap_means["diff"].min(), 2), max_over_snapshots=round(snap_means["diff"].max(), 2)))
    pd.DataFrame(rows).to_csv(os.path.join(a.out, "years_prop5_2x2.csv"), index=False)

    G = SP.groupby(["year", "n", "arm"]).agg(own_share=("own_share", "mean"), gain_own_pp=("gain_own_pp", "mean"),
                                             gain_other_pp=("gain_other_pp", "mean")).reset_index()
    G.to_csv(os.path.join(a.out, "years_gain_split.csv"), index=False)

    rows = []
    for y in members:
        n_l = nstar_y[(y, "lifeline")]
        base = Y[(Y.snap == y) & (Y.arm2 == "base")]
        life = Y[(Y.snap == y) & (Y.arm2 == "lifeline") & (Y.n == n_l)]
        nf = NF[NF.year == y]
        per = nf.groupby("seed").failing.mean()
        rows.append(dict(year=y, lifeline_nstar=n_l, failing_senders_mean=per.mean(),
                         failing_senders_min_any_snapshot=int(nf.failing.min()),
                         failing_senders_min_by_snapshot=json.dumps(nf.groupby("snapshot").failing.min().to_dict()),
                         base_success=100 * base.success.mean(),
                         base_fail_access_sender=100 * base.fail_access_sender.mean(),
                         base_fail_access_receiver=100 * base.fail_access_receiver.mean(),
                         base_fail_transit=100 * base.fail_transit.mean(),
                         access_share_of_failures=100 * (base.fail_access.sum() / (base.fail_access + base.fail_transit).sum()),
                         lifeline_frac_new_used=100 * life.frac_new_used.mean(),
                         lifeline_frac_new_transit=100 * life.frac_new_transit.mean(),
                         partner_rev_sat_median=life.partner_rev_msat_median.mean() / 1000,
                         partner_rev_sat_mean=life.partner_rev_msat_mean.mean() / 1000))
    pd.DataFrame(rows).to_csv(os.path.join(a.out, "years_facts.csv"), index=False)

    if a.eigen:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
        from lifeline.graph import load_snapshot
        from lifeline.centrality import eigenvector
        rows = []
        year_members = {s for mem in members.values() for s in mem}
        for p in sorted(glob.glob(os.path.join(a.ms, "*", "run_info.json"))):
            if os.path.basename(os.path.dirname(p)) not in year_members:
                continue
            ri = json.load(open(p))
            path = ri["snapshot_path"]
            if not os.path.exists(path) and a.graph_dir:     # graph moved since the run: find it by file name
                hits = glob.glob(os.path.join(a.graph_dir, "**", os.path.basename(path)), recursive=True)
                path = hits[0] if hits else path
            pcn = load_snapshot(path, merge="sum", require_policy=True)
            x = eigenvector(pcn)
            top = np.argsort(-x)[:100]
            rows.append(dict(snapshot=os.path.basename(os.path.dirname(p)), max_entry=round(float(x.max()), 3),
                             top100_median_degree=float(np.median(pcn.degree[top]))))
        pd.DataFrame(rows).to_csv(os.path.join(a.out, "snapshot_eigen.csv"), index=False)

    # LaTeX table for the paper: one row per year, success at each arm's n*, P1 and P3 with the range over the year's snapshots
    if a.pooled:
        W = pd.read_csv(os.path.join(a.out, "years_within_spread.csv"), dtype={"year": str})
        PO = pd.read_csv(a.pooled).set_index("tag")

        def cell(y, arm):
            return f"{100 * S_y[(y, arm)].mean():.2f}" + (f" ({nstar_y[(y, arm)]:,})" if arm != "base" else "")

        def dcell(y, tag):
            r = W[(W.year == y) & (W.tag == tag)].iloc[0]
            return (r"\makecell[r]{" + f"{r.year_mean:+.2f} [{r.lo:+.2f}, {r.hi:+.2f}]" + r"\\{\tiny(" +
                    f"{r.min_over_snapshots:+.2f} to {r.max_over_snapshots:+.2f}" + r")}}")
        c2 = all((y, "c2_random_pairs") in S_y for y in members)      # C2 add-on runs (configs/MS_C2.json)
        lines = [r"% generated by scripts/analyze_years.py from results/MS" + (", results/MS_C2" if c2 else "") +
                 r" and results/MS_years -- do not edit by hand",
                 r"\begin{tabular}{l" + "r" * (9 if c2 else 8) + "}", r"\toprule",
                 r"Year & Base & Lifeline & C1 & " + ("C2 & " if c2 else "") +
                 r"C3 & Adaptive & Triangle & Lifeline$-$Triangle & Lifeline$-$C1 \\", r"\midrule"]
        for y in members:
            lines.append(f"{y} & {cell(y, 'base')} & {cell(y, 'lifeline')} & {cell(y, 'c1_splice')} & " +
                         (f"{cell(y, 'c2_random_pairs')} & " if c2 else "") + f"{cell(y, 'c3_random_partner')} & "
                         f"{cell(y, 'adaptive')} & {cell(y, 'triangle')} & {dcell(y, 'P1')} & {dcell(y, 'P3')} \\\\")
        f = lambda t: f"{PO.loc[t, 'mean_pp']:+.2f} [{PO.loc[t, 'lo_over_snapshots']:+.2f}, {PO.loc[t, 'hi_over_snapshots']:+.2f}]"
        lines += [r"\midrule", f"Pooled ({len(members)} years) & & & & & & & " + ("& " if c2 else "") + f"{f('P1')} & {f('P3')} \\\\",
                  r"\bottomrule", r"\end{tabular}"]
        import re
        lines = [re.sub(r"(?<![\w$])-(\d)", r"$-$\1", ln) if not ln.startswith("%") else ln for ln in lines]
        open(os.path.join(a.out, "table_years_ms.tex"), "w").write("\n".join(lines) + "\n")

    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.max_colwidth", 80):
        for f in ("years_within_spread", "years_prop5_2x2", "years_facts", "years_gain_split"):
            print(f"== {f}")
            print(pd.read_csv(os.path.join(a.out, f + ".csv")).round(2).to_string(index=False))


if __name__ == "__main__":
    main()
