"""Turn result files into the paper's tables and figures.

    python scripts/analyze.py --e1 results/E1 [--e2 results/E2] --out analysis

Every number printed or written here is computed from the rows_*.csv and
dump_*.npz files; nothing is entered by hand.

Conventions
  * For each condition and capital-adding arm, n* is the grid value that maximizes
    the mean success over seeds; every seed is then read at that n* (one n* per arm
    and condition, so no per-seed maximum inflates the result).
  * 95% CIs are t-intervals over seeds. Paired differences are taken within a seed
    (same balances, same workloads). Two-sided Wilcoxon signed-rank tests; Holm
    correction over all differences reported in the main table.
  * "Pooled" = mean over all (condition, seed) pairs, with a t-interval over them.
"""
import argparse
import glob
import json
import os

import numpy as np
import pandas as pd
from scipy import stats

CURVE_ARMS = ["lifeline", "lifeline_revive", "c1_splice", "c2_random_pairs", "c3_random_partner", "oracle"]
FLAT_ARMS = ["base", "revive", "ideal"]
LABEL = {"base": "Base", "revive": "Revive", "ideal": "Ideal", "lifeline": "Lifeline",
         "lifeline_revive": "Lifeline+Revive", "c1_splice": "C1", "c2_random_pairs": "C2",
         "c3_random_partner": "C3", "oracle": "Oracle"}


def ci(x):
    x = np.asarray(x, dtype=float)
    m = x.mean()
    if len(x) < 2:
        return m, np.nan, np.nan
    h = stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))
    return m, m - h, m + h


def wilcoxon_p(d):
    d = np.asarray(d, dtype=float)
    if np.allclose(d, 0):
        return 1.0
    return float(stats.wilcoxon(d, zero_method="wilcox", alternative="two-sided").pvalue)


def holm(ps):
    ps = np.asarray(ps, dtype=float)
    order = np.argsort(ps)
    adj = np.empty_like(ps)
    run = 0.0
    m = len(ps)
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * ps[i]))
        adj[i] = run
    return adj


def load_rows(dirs):
    files = [f for d in dirs.split(",") for f in sorted(glob.glob(os.path.join(d, "rows_*.csv")))]
    if not files:
        raise SystemExit(f"no result files in {dirs}")
    R = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    # runs that extend the n grid repeat Base/Revive/Ideal with identical seeds: keep one copy
    key = ["cond", "seed", "arm", "rule", "n"]
    R["rule"] = R["rule"].fillna("")
    return R.drop_duplicates(subset=key, keep="first").reset_index(drop=True)


def load_dump(dirs, cond, seed):
    """Merge the per-payment arrays of one (condition, seed) across run directories."""
    out = {}
    for d in dirs.split(","):
        f = os.path.join(d, f"dump_{cond}_s{seed}.npz")
        if os.path.exists(f):
            z = np.load(f)
            for k in z.files:
                out.setdefault(k, z[k])
    return out


def fmt(m, lo, hi, nd=2):
    return f"{m:.{nd}f} [{lo:.{nd}f}, {hi:.{nd}f}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1", required=True)
    ap.add_argument("--e2")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    R = load_rows(a.e1)
    R["success_pct"] = 100 * R["success"]
    conds = list(dict.fromkeys(R["cond"]))
    seeds = sorted(R["seed"].unique())
    summary = {"conditions": conds, "seeds": [int(s) for s in seeds], "n_seeds": len(seeds)}

    # ---------------------------------------------------------------- n* per arm
    curve = R[R["arm"].isin(CURVE_ARMS)].groupby(["cond", "arm", "n"])["success_pct"].agg(["mean", "std", "count"]).reset_index()
    curve.to_csv(os.path.join(a.out, "curves.csv"), index=False)
    nstar = curve.loc[curve.groupby(["cond", "arm"])["mean"].idxmax(), ["cond", "arm", "n"]]
    nstar = {(r.cond, r.arm): int(r.n) for r in nstar.itertuples()}

    def per_seed(cond, arm):
        if arm in FLAT_ARMS:
            s = R[(R.cond == cond) & (R.arm == arm)]
        else:
            s = R[(R.cond == cond) & (R.arm == arm) & (R.n == nstar[(cond, arm)])]
        return s.set_index("seed")["success_pct"].reindex(seeds)

    # ---------------------------------------------------------------- main table
    main_rows = []
    for c in conds:
        row = {"cond": c}
        for arm in FLAT_ARMS + CURVE_ARMS:
            m, lo, hi = ci(per_seed(c, arm).values)
            row[arm] = (m, lo, hi)
            if arm in CURVE_ARMS:
                row[arm + "_nstar"] = nstar[(c, arm)]
        main_rows.append(row)

    # ---------------------------------------------------------------- paired differences
    pairs = [("lifeline", "c1_splice"), ("lifeline", "c3_random_partner"), ("lifeline", "c2_random_pairs"),
             ("lifeline", "base"), ("c1_splice", "base"), ("c3_random_partner", "c1_splice"),
             ("lifeline_revive", "lifeline"), ("revive", "base"), ("ideal", "base")]
    diff_rows = []
    pooled = {p: [] for p in pairs}
    for c in conds:
        for x, y in pairs:
            d = (per_seed(c, x) - per_seed(c, y)).values
            pooled[(x, y)].extend(d.tolist())
            m, lo, hi = ci(d)
            diff_rows.append(dict(cond=c, diff=f"{LABEL[x]} - {LABEL[y]}", mean=m, lo=lo, hi=hi,
                                  p=wilcoxon_p(d), wins=int((d > 0).sum()), n=len(d)))
    for (x, y), d in pooled.items():
        m, lo, hi = ci(d)
        diff_rows.append(dict(cond="pooled", diff=f"{LABEL[x]} - {LABEL[y]}", mean=m, lo=lo, hi=hi,
                              p=wilcoxon_p(d), wins=int((np.array(d) > 0).sum()), n=len(d)))
    D = pd.DataFrame(diff_rows)
    D["p_holm"] = holm(D["p"].values)
    D.to_csv(os.path.join(a.out, "paired_differences.csv"), index=False)

    # ---------------------------------------------------------------- failure breakdown (Base)
    fb = R[R.arm == "base"].groupby("cond")[["success", "fail_access", "fail_transit"]].mean()
    fb["access_share_of_failures"] = fb.fail_access / (fb.fail_access + fb.fail_transit)
    fb.to_csv(os.path.join(a.out, "failure_breakdown_base.csv"))

    # ---------------------------------------------------------------- Lifeline channel use, Revive on new channels
    use = []
    for c in conds:
        s = R[(R.cond == c) & (R.arm == "lifeline") & (R.n == nstar[(c, "lifeline")])]
        lr = R[(R.cond == c) & (R.arm == "lifeline_revive") & (R.n == nstar[(c, "lifeline")])]
        use.append(dict(cond=c, n=nstar[(c, "lifeline")],
                        frac_new_used=s.frac_new_used.mean(), frac_new_transit=s.frac_new_transit.mean(),
                        partner_rev_sat_median=s.partner_rev_msat_median.mean() / 1000,
                        revive_frac_on_new=lr.revive_frac_on_new.mean() if len(lr) else np.nan))
    pd.DataFrame(use).to_csv(os.path.join(a.out, "lifeline_channel_use.csv"), index=False)

    # ---------------------------------------------------------------- Proposition 5 test
    p5 = []
    for c in conds:
        n = nstar[(c, "lifeline")]
        recs = []
        for s in seeds:
            z = load_dump(a.e1, c, s)
            tg = np.zeros(z["phi"].shape[0], dtype=bool)
            tg[z["order"][:n]] = True
            sel = tg[z["src"]] & (z["W_u"] >= 0)
            recs.append(pd.DataFrame(dict(seed=s, W=z["W_u"][sel], amt=z["amt"][sel],
                                          life=(z[f"out_lifeline_{n}"][sel] == 0).astype(float),
                                          c1=(z[f"out_c1_{n}"][sel] == 0).astype(float))))
        P = pd.concat(recs, ignore_index=True)
        P["q"] = pd.qcut(P["W"].rank(method="first"), 4, labels=["Q1", "Q2", "Q3", "Q4"])
        P["bottleneck"] = np.where(P["W"] < P["amt"], "W_u < amount", "W_u >= amount")
        for key in ["q", "bottleneck"]:
            for g, sub in P.groupby(key, observed=True):
                per = sub.groupby("seed")[["life", "c1"]].mean()
                d = 100 * (per["life"] - per["c1"]).values
                m, lo, hi = ci(d)
                p5.append(dict(cond=c, n=n, group=str(g), payments=len(sub), lifeline_minus_c1=m, lo=lo, hi=hi))
    pd.DataFrame(p5).to_csv(os.path.join(a.out, "prop5_test.csv"), index=False)

    # ---------------------------------------------------------------- partner rules (E2)
    rules_tab = None
    if a.e2 and any(glob.glob(os.path.join(d, "rows_*.csv")) for d in a.e2.split(",")):
        E = load_rows(a.e2)
        E = E[E.arm == "rule"].copy()
        E["success_pct"] = 100 * E["success"]
        out = []
        for c in dict.fromkeys(E["cond"]):
            sub = E[E.cond == c]
            eig = sub[sub.rule == "eigenvector"].set_index("seed")["success_pct"]
            for rule in ["eigenvector", "degree", "betweenness", "cycle_gain", "widest", "triangle", "random"]:
                r = sub[sub.rule == rule].set_index("seed")
                if r.empty:
                    continue
                m, lo, hi = ci(r["success_pct"].values)
                d = (r["success_pct"] - eig.reindex(r.index)).values
                dm, dlo, dhi = ci(d)
                out.append(dict(cond=c, n=int(r["n"].iloc[0]), rule=rule, success=m, lo=lo, hi=hi,
                                diff_vs_eig=dm, dlo=dlo, dhi=dhi,
                                p=wilcoxon_p(d) if rule != "eigenvector" else np.nan,
                                partner_degree_median=r["partner_degree_median"].median(),
                                targets_without_channel=r["targets_without_channel"].mean(),
                                frac_new_used=r["frac_new_used"].mean()))
        rules_tab = pd.DataFrame(out)
        rules_tab.to_csv(os.path.join(a.out, "partner_rules.csv"), index=False)

    # ---------------------------------------------------------------- LaTeX rows
    with open(os.path.join(a.out, "latex_rows.tex"), "w") as f:
        f.write("% Generated by scripts/analyze.py -- do not edit by hand\n")
        f.write("% Main table: cond & Base & Revive & Ideal & C1 & C2 & C3 & Lifeline & Lifeline+Revive\n")
        for row in main_rows:
            cells = [fmt(*row[a_], nd=2) for a_ in ["base", "revive", "ideal", "c1_splice", "c2_random_pairs",
                                                    "c3_random_partner", "lifeline", "lifeline_revive"]]
            f.write(row["cond"].replace("_", r"\_") + " & " + " & ".join(cells) + r"\\" + "\n")
        f.write("% n* (grid value maximizing the seed mean)\n")
        for row in main_rows:
            f.write("% " + row["cond"] + ": " + ", ".join(f"{LABEL[x]} {row[x + '_nstar']}" for x in CURVE_ARMS) + "\n")
        f.write("% Pooled paired differences, mean [95% CI] (Holm-adjusted p)\n")
        for r in D[D.cond == "pooled"].itertuples():
            f.write(f"% {r.diff}: {r.mean:+.2f} pp [{r.lo:+.2f}, {r.hi:+.2f}]  p_holm={r.p_holm:.2g}  wins {r.wins}/{r.n}\n")
        if rules_tab is not None:
            f.write("% Partner rules: rule & success & diff vs eigenvector & median partner degree\n")
            for r in rules_tab.itertuples():
                dd = "---" if r.rule == "eigenvector" else fmt(r.diff_vs_eig, r.dlo, r.dhi)
                f.write(f"{r.rule} & {fmt(r.success, r.lo, r.hi)} & {dd} & {r.partner_degree_median:.0f}\\\\\n")

    # ---------------------------------------------------------------- figure
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#666666", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    colors = {"lifeline": "#257de0", "c1_splice": "#f47230", "c3_random_partner": "#00b894",
              "c2_random_pairs": "#f2a600"}
    names = {"lifeline": "Lifeline", "c1_splice": "C1 top-up", "c3_random_partner": "C3 random partner",
             "c2_random_pairs": "C2 random pairs"}
    fig, axes = plt.subplots(1, len(conds), figsize=(7.16, 2.4), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, c in zip(axes, conds):
        for arm in ["lifeline", "c1_splice", "c3_random_partner", "c2_random_pairs"]:
            cc = curve[(curve.cond == c) & (curve.arm == arm)].sort_values("n")
            h = stats.t.ppf(0.975, cc["count"] - 1) * cc["std"] / np.sqrt(cc["count"])
            ax.plot(cc["n"], cc["mean"], color=colors[arm], lw=1.6, marker="o", ms=3, label=names[arm])
            ax.fill_between(cc["n"], cc["mean"] - h, cc["mean"] + h, color=colors[arm], alpha=0.15, lw=0)
        for arm, ls in [("base", "--"), ("ideal", ":")]:
            v = R[(R.cond == c) & (R.arm == arm)]["success_pct"].mean()
            ax.axhline(v, color="#666666", lw=1, ls=ls, label=LABEL[arm])
        ax.set_xscale("log")
        ax.set_title(c.replace("tx", "").replace("_a", " payments, max ").replace("k", "k"), fontsize=8, color="#191919")
        ax.set_xlabel("Channels added, n (log scale)")
        ax.grid(axis="y", color="#e6e6e6", lw=0.6)
    axes[0].set_ylabel("Payment success (%)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    fig.legend(handles, labels, loc="lower center", ncol=6, frameon=False, bbox_to_anchor=(0.5, 0.0))
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"fig_success_vs_n.{ext}"), dpi=200, bbox_inches="tight")

    # ---------------------------------------------------------------- summary json
    summary["nstar"] = {f"{k[0]}|{k[1]}": v for k, v in nstar.items()}
    summary["main"] = [{k: (list(map(float, v)) if isinstance(v, tuple) else v) for k, v in r.items()} for r in main_rows]
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=1, default=float)
    pd.set_option("display.width", 200)
    print(D[D.cond == "pooled"].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
