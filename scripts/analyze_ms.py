"""Tables and figures for the multi-snapshot study (plan: results/MS_prereg.md).

    python scripts/analyze_ms.py --ms results/MS --insample 2020-09-21 --out analysis/ms

results/MS/<snapshot>/rows_*.csv are read; every number written here is computed
from those files. Conventions follow scripts/analyze.py:
  * n* = grid value maximizing the seed-mean success, per arm and snapshot.
  * Paired differences within (snapshot, seed); t-CI over seeds per snapshot.
  * Pooled over out-of-sample snapshots: mean of snapshot means with a t-CI over
    snapshots, two-sided Wilcoxon over all (snapshot, seed) pairs, Holm over P1-P3.
"""
import argparse
import glob
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from analyze import ci, wilcoxon_p, holm, fmt  # noqa: E402

ARMS = {"lifeline": "Lifeline", "c1_splice": "C1 (top-up)", "c3_random_partner": "C3 (random partner)",
        "adaptive": "Adaptive (Prop. 3)", "triangle": "Triangle (ProfitPilot-style)", "c2_random_pairs": "C2 (random pairs)",
        "hybrid": "Hybrid", "target_pairs": "T2 (target pairs)"}   # the last two: n* table only, not drawn
STYLE = {"lifeline": ("#257de0", "o", "-"), "c1_splice": ("#f47230", "s", "-"),
         "c3_random_partner": ("#00b894", "^", "--"), "adaptive": ("#f2a600", "D", "-."),
         "triangle": ("#ee7fac", "v", ":"), "c2_random_pairs": ("#7a5c3e", "x", (0, (5, 1.5, 1, 1.5)))}
PRIMARY = [("P1", "lifeline", "triangle"), ("P2", "adaptive", "c1_splice"), ("P3", "lifeline", "c1_splice")]
SECONDARY = [("lifeline", "c3_random_partner"), ("adaptive", "lifeline"), ("triangle", "c1_splice"),
             ("c1_splice", "base"), ("lifeline", "base"), ("triangle", "base"), ("adaptive", "base"),
             ("lifeline", "c2_random_pairs"), ("c1_splice", "c2_random_pairs"), ("adaptive", "c2_random_pairs"),
             ("c3_random_partner", "c2_random_pairs"), ("c2_random_pairs", "base"),
             ("hybrid", "c1_splice"), ("hybrid", "c3_random_partner"), ("hybrid", "adaptive"), ("hybrid", "base"),
             ("target_pairs", "c2_random_pairs"), ("target_pairs", "lifeline"), ("target_pairs", "base")]
# comparisons with C2, Hybrid or T2 are made only where their add-on runs exist


def load(ms_dir):
    frames, info = [], {}
    for d in sorted(glob.glob(os.path.join(ms_dir, "*"))):
        files = sorted(glob.glob(os.path.join(d, "rows_*.csv")))
        if not files:
            continue
        snap = os.path.basename(d)
        R = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
        R["rule"] = R["rule"].fillna("")
        R["arm2"] = np.where(R["arm"] == "rule", R["rule"], R["arm"])
        R["snap"] = snap
        frames.append(R)
        ri = json.load(open(os.path.join(d, "run_info.json")))
        info[snap] = dict(ri["snapshot"], seeds_done=int(R.seed.nunique()))
    if not frames:
        raise SystemExit(f"no results in {ms_dir}")
    return pd.concat(frames, ignore_index=True), info


def at_nstar(R):
    """Per (snap, arm): n* and the per-seed success at n*. Flat arms (base...) have n = 0."""
    out, nstar = {}, {}
    for (snap, arm), g in R.groupby(["snap", "arm2"]):
        m = g.groupby("n").success.mean()
        n_best = int(m.idxmax())
        nstar[(snap, arm)] = n_best
        out[(snap, arm)] = g[g.n == n_best].set_index("seed").success.sort_index()
    return out, nstar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ms", required=True)
    ap.add_argument("--insample", default="2020-09-21", help="comma-separated snapshots in-sample for Adaptive")
    ap.add_argument("--partial", default="", help="comma-separated snapshots that are partial graphs: reported per snapshot, "
                    "marked, and left out of every pooled comparison")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    R, info = load(a.ms)
    snaps = sorted(R.snap.unique())
    insample = set(a.insample.split(",")) if a.insample else set()
    partial = set(a.partial.split(",")) if a.partial else set()
    oos = [s for s in snaps if s not in insample and s not in partial]
    S, nstar = at_nstar(R)
    summary = {"snapshots": info, "out_of_sample": oos, "in_sample": sorted(insample & set(snaps)),
               "partial_graphs": sorted(partial & set(snaps))}

    # snapshot table + reference arms
    rows = []
    for s in snaps:
        r = dict(snapshot=s, **{k: info[s][k] for k in ("nodes", "channels", "capacity_btc", "degree1_share", "seeds_done")})
        for arm in ("base", "revive", "ideal"):      # Revive and Ideal are absent from add-on runs (references: false)
            r[arm] = fmt(*[100 * x for x in ci(S[(s, arm)].values)]) if (s, arm) in S else ""
        rows.append(r)
    pd.DataFrame(rows).to_csv(os.path.join(a.out, "snapshots.csv"), index=False)

    # curves
    C = (R[R.n > 0].groupby(["snap", "arm2", "n"]).success
         .agg(lambda x: tuple(100 * np.array(ci(x.values)))).reset_index())
    C[["mean", "lo", "hi"]] = pd.DataFrame(C.success.tolist(), index=C.index)
    C.drop(columns="success").to_csv(os.path.join(a.out, "curves.csv"), index=False)

    # n* table
    rows = []
    for s in snaps:
        for arm in ARMS:
            if (s, arm) in S:
                m, lo, hi = [100 * x for x in ci(S[(s, arm)].values)]
                rows.append(dict(snapshot=s, arm=ARMS[arm], n_star=nstar[(s, arm)], success=fmt(m, lo, hi)))
    pd.DataFrame(rows).to_csv(os.path.join(a.out, "nstar.csv"), index=False)

    # paired differences
    def diffs(s, x, y):
        common = S[(s, x)].index.intersection(S[(s, y)].index)
        return 100 * (S[(s, x)].loc[common].values - S[(s, y)].loc[common].values)

    rows, pooled = [], []
    for tag, x, y in [(p[0], p[1], p[2]) for p in PRIMARY] + [("S", x, y) for x, y in SECONDARY]:
        per = {}
        for s in snaps:
            if (s, x) in S and (s, y) in S:
                d = diffs(s, x, y)
                per[s] = d
                m, lo, hi = ci(d)
                rows.append(dict(comparison=f"{x} - {y}", tag=tag, snapshot=s, in_sample=s in insample, partial=s in partial,
                                 mean_pp=round(m, 2), lo=round(lo, 2), hi=round(hi, 2),
                                 wilcoxon_p=round(wilcoxon_p(d), 4), n_pairs=len(d)))
        o = [s for s in oos if s in per]
        if o:
            snap_means = np.array([per[s].mean() for s in o])
            allp = np.concatenate([per[s] for s in o])
            m, lo, hi = ci(snap_means)
            pooled.append(dict(comparison=f"{x} - {y}", tag=tag, snapshots=len(o), mean_pp=round(m, 2),
                               lo_over_snapshots=round(lo, 2) if len(o) > 1 else None,
                               hi_over_snapshots=round(hi, 2) if len(o) > 1 else None,
                               wilcoxon_p_all_pairs=wilcoxon_p(allp), n_pairs=len(allp),
                               snapshots_where_positive=int((snap_means > 0).sum())))
    D = pd.DataFrame(rows)
    D.to_csv(os.path.join(a.out, "paired_by_snapshot.csv"), index=False)
    P = pd.DataFrame(pooled)
    prim = P.tag.str.startswith("P")
    P.loc[prim, "holm_p"] = holm(P.loc[prim, "wilcoxon_p_all_pairs"].values)
    P.to_csv(os.path.join(a.out, "pooled_out_of_sample.csv"), index=False)
    summary["pooled"] = P.to_dict(orient="records")

    # triangle / adaptive diagnostics at each arm's n*
    rows = []
    for s in snaps:
        g = R[(R.snap == s) & (R.arm2 == "triangle") & (R.n == nstar.get((s, "triangle"), -1))]
        ga = R[(R.snap == s) & (R.arm2 == "adaptive") & (R.n == nstar.get((s, "adaptive"), -1))]
        rows.append(dict(snapshot=s,
                         triangle_partner_degree_median=g.get("partner_degree_median", pd.Series(dtype=float)).median(),
                         triangle_targets_without_channel=g.get("targets_without_channel", pd.Series(dtype=float)).median(),
                         adaptive_share_new=ga.get("adaptive_share_new", pd.Series(dtype=float)).median()))
    pd.DataFrame(rows).to_csv(os.path.join(a.out, "diagnostics.csv"), index=False)

    # figure 1: success vs n, one panel per snapshot
    k = len(snaps)
    cols = 2 if k == 4 else min(3, k)   # four snapshots: a 2 x 2 grid
    nrow = int(np.ceil(k / cols))
    # sized for an IEEE two-column page: 7.16 in wide for three panels, 3.5 in for one
    fig, axes = plt.subplots(nrow, cols, figsize=(7.16 if cols >= 2 else 3.5, 2.05 * nrow + 0.45),
                             squeeze=False, sharex=True)
    for i, s in enumerate(snaps):
        ax = axes[i // cols][i % cols]
        b = 100 * S[(s, "base")].mean()
        ax.axhline(b, color="#666666", lw=1, ls="--")
        ax.text(0.98, b, "Base", transform=ax.get_yaxis_transform(), ha="right", va="bottom", fontsize=7, color="#666666")
        for arm, (col, mk, ls) in STYLE.items():
            g = C[(C.snap == s) & (C.arm2 == arm)].sort_values("n")
            if len(g):
                ax.plot(g.n, g["mean"], color=col, marker=mk, ls=ls, lw=1.6, ms=4, label=ARMS[arm])
                ax.fill_between(g.n, g.lo, g.hi, color=col, alpha=0.12, lw=0)
        ax.set_xscale("log")
        grid = sorted(C[C.snap == s].n.unique())
        ax.set_xticks(grid)
        B = float(json.load(open(os.path.join(a.ms, s, "run_info.json")))["config"]["budget_sat"])
        ax.set_xticklabels([f"{int(v)}\n{B / v / 1e3:.0f}k" for v in grid], fontsize=6.5)
        ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.set_title(s + (" (in-sample for Adaptive)" if s in insample else "") + (" (partial graph)" if s in partial else ""),
                     fontsize=7.5)
        ax.grid(True, color="#e6e6e6", lw=0.6)
        ax.tick_params(labelsize=6.5)
        if i % cols == 0:
            ax.set_ylabel("Payment success (%)", fontsize=7.5)
        if i // cols == nrow - 1 or i + cols >= k:      # bottom row, or no panel below this one
            ax.set_xlabel("n  /  capital per target c (sat)", fontsize=7.5)
            ax.xaxis.set_tick_params(labelbottom=True)
    for j in range(k, nrow * cols):
        axes[j // cols][j % cols].axis("off")
    h, l = axes[0][0].get_legend_handles_labels()
    if k < nrow * cols:                                 # an empty slot: the legend goes there
        spare = axes[(nrow * cols - 1) // cols][(nrow * cols - 1) % cols]
        spare.legend(h, l, loc="center", ncol=1, fontsize=7, frameon=False, handlelength=3.0)
        fig.tight_layout(pad=0.3, w_pad=0.6)
    else:
        ncol = (5 if len(l) <= 5 else int(np.ceil(len(l) / 2))) if cols >= 2 else 2
        fig.legend(h, l, loc="lower center", ncol=ncol, fontsize=6.5, frameon=False, handlelength=2.6, columnspacing=1.2)
        leg_rows = int(np.ceil(len(l) / ncol))
        fig.tight_layout(rect=(0, (0.15 * leg_rows + 0.08) / fig.get_figheight(), 1, 1), pad=0.3, w_pad=0.6)
    # Shows: Payment success against the number of targets n at a fixed budget, one panel per result set
    #   (snapshot, or year when run on results/MS_years), arms Lifeline, C1, C3, Adaptive and Triangle, and C2
    #   where its add-on runs exist, Base dashed.
    # Methods: fig_ms_success_vs_n.pdf, fig_ms_success_vs_n.png
    # 1. Each run simulates the evaluation workload on one graph for each seed, arm and n (configs/MS.json).
    # 2. On results/MS_years each value is first averaged over the snapshots of a year, per seed (scripts/build_years.py).
    #    C2 comes from add-on runs (configs/MS_C2.json) with the same seeds, balances and workloads.
    # 3. Lines are the mean over seeds; bands are 95% t-intervals over seeds.
    # 4. The x axis is logarithmic; the second tick row gives the capital per target c = B / n.
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"fig_ms_success_vs_n.{ext}"), dpi=200)
    plt.close(fig)

    # figure 2: primary differences per snapshot (forest plot)
    fig, axes = plt.subplots(1, 3, figsize=(10, 0.45 * k + 1.4), sharey=True)
    for ax, (tag, x, y) in zip(axes, PRIMARY):
        sub = D[D.tag == tag].reset_index(drop=True)
        for i, r in sub.iterrows():
            col = "#999999" if (r.in_sample or r.partial) else "#191919"
            ax.errorbar(r.mean_pp, i, xerr=[[r.mean_pp - r.lo], [r.hi - r.mean_pp]], fmt="o", color=col, ms=4, capsize=2)
        pr = P[P.tag == tag]
        if len(pr) and pr.lo_over_snapshots.notna().all():
            r = pr.iloc[0]
            ax.errorbar(r.mean_pp, len(sub), xerr=[[r.mean_pp - r.lo_over_snapshots], [r.hi_over_snapshots - r.mean_pp]],
                        fmt="D", color="#257de0", ms=5, capsize=2)
        ax.axvline(0, color="#666666", lw=0.8)
        ax.set_yticks(range(len(sub) + 1))
        ax.set_yticklabels(list(sub.snapshot) + ["pooled (out-of-sample)"], fontsize=7)
        ax.set_title(f"{tag}: {ARMS.get(x, x)} - {ARMS.get(y, y)}", fontsize=8)
        ax.set_xlabel("Difference in success (pp)", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.grid(True, axis="x", color="#e6e6e6", lw=0.6)
    axes[0].invert_yaxis()
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"fig_ms_primary_differences.{ext}"), dpi=200)
    plt.close(fig)

    # LaTeX table: one row per snapshot, success (%) at each arm's n* and the primary differences
    def cell(s, arm):
        if (s, arm) not in S:
            return "--"
        m, lo, hi = [100 * x for x in ci(S[(s, arm)].values)]
        return f"{m:.2f}" + (f" ({nstar[(s, arm)]})" if arm in ARMS else "")

    def dcell(tag, s):
        r = D[(D.tag == tag) & (D.snapshot == s)]
        return "--" if r.empty else f"{r.mean_pp.iloc[0]:+.2f} [{r.lo.iloc[0]:+.2f}, {r.hi.iloc[0]:+.2f}]"
    lines = [r"% generated by scripts/analyze_ms.py from results/MS -- do not edit by hand",
             r"\begin{tabular}{lrrrrrrrrr}", r"\toprule",
             r"Snapshot & Nodes & Base & Lifeline & C1 & C3 & Adaptive & Triangle & Lifeline$-$Triangle & Lifeline$-$C1 \\",
             r"\midrule"]
    for s in snaps:
        mark = (r"$^\dagger$" if s in insample else "") + (r"$^\ddagger$" if s in partial else "")
        lines.append(f"{s}{mark} & {info[s]['nodes']:,} & {cell(s, 'base')} & {cell(s, 'lifeline')} & {cell(s, 'c1_splice')} & "
                     f"{cell(s, 'c3_random_partner')} & {cell(s, 'adaptive')} & {cell(s, 'triangle')} & "
                     f"{dcell('P1', s)} & {dcell('P3', s)} \\\\")
    pr = {r["tag"]: r for r in pooled if r["tag"] in ("P1", "P3")}
    if all(t in pr and pr[t]["lo_over_snapshots"] is not None for t in ("P1", "P3")):
        f = lambda r: f"{r['mean_pp']:+.2f} [{r['lo_over_snapshots']:+.2f}, {r['hi_over_snapshots']:+.2f}]"
        lines += [r"\midrule", f"Pooled (out-of-sample) & & & & & & & & {f(pr['P1'])} & {f(pr['P3'])} \\\\"]
    lines += [r"\bottomrule", r"\end{tabular}"]
    open(os.path.join(a.out, "table_ms.tex"), "w").write("\n".join(lines) + "\n")

    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=1, default=str)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(pd.read_csv(os.path.join(a.out, "snapshots.csv")).to_string(index=False))
        print(pd.read_csv(os.path.join(a.out, "nstar.csv")).to_string(index=False))
        print(D[D.tag != "S"].to_string(index=False))
        print(P.to_string(index=False))
        print(pd.read_csv(os.path.join(a.out, "diagnostics.csv")).to_string(index=False))


if __name__ == "__main__":
    main()
