"""Numbers that put the effects in context (added 30 Dec 2026):
  - the budget as a share of the network's capacity (Table II of the paper);
  - the share of failed payments that each arm removes at its best n, per year, with single paths and split payments;
  - the success gain on the payments that the targets send or receive (from analysis/years/years_gain_split.csv);
  - each arm's paired difference to the top-up at every n (analysis/years/diff_to_c1_by_n.csv, drawn in Fig. 2).
Writes analysis/years/context_numbers.csv and analysis/years/diff_to_c1_by_n.csv.
    python scripts/context_numbers.py        (from the repository root)"""
import json
import numpy as np
import pandas as pd
from scipy import stats

YEARS = (2023, 2024, 2025, 2026)
B_BTC = 6.0


def load(folder, y):
    R = pd.read_csv(f"{folder}/{y}/rows_years.csv")
    R["rule"] = R["rule"].fillna("")
    R["arm2"] = np.where(R["arm"] == "rule", R["rule"], R["arm"])
    return R


def at_best_n(R, arm):
    m = R[R.arm2 == arm].groupby("n").success.mean()
    return 100 * m.max()


rows = []
for y in YEARS:
    info = [json.load(open(f"results/MS/{s}/run_info.json"))["snapshot"]
            for s in json.load(open(f"results/MS_years/{y}/run_info.json"))["members"]]
    cap = np.mean([i["capacity_btc"] for i in info])
    rows.append(dict(year=y, mode="", quantity="budget share of network capacity (%)", arm="", value=100 * B_BTC / cap))
    for mode, folder, arms in (("single", "results/MS_years_all", ("c1_splice", "lifeline", "adaptive", "c3_random_partner", "c2_random_pairs", "ideal")),
                               ("split", "results/MS_mpp_years", ("c1_splice", "lifeline", "adaptive", "c3_random_partner", "c2_random_pairs"))):
        R = load(folder, y)
        base = 100 * R[R.arm2 == "base"].success.mean()
        for arm in arms:
            gain = at_best_n(R, arm) - base
            rows.append(dict(year=y, mode=mode, quantity="gain over Base (pp)", arm=arm, value=gain))
            rows.append(dict(year=y, mode=mode, quantity="share of Base's failed payments removed (%)", arm=arm,
                             value=100 * gain / (100 - base)))
G = pd.read_csv("analysis/years/years_gain_split.csv")
for _, r in G[G.n.isin([1000, 2000])].iterrows():
    rows.append(dict(year=int(r.year), mode="single", quantity=f"gain on the targets' own payments at n={int(r.n)} (pp)",
                     arm=r.arm, value=r.gain_own_pp / r.own_share))
pd.DataFrame(rows).to_csv("analysis/years/context_numbers.csv", index=False)

D = []
for mode, folder in (("single", "results/MS_years"), ("split", "results/MS_mpp_years")):
    for y in YEARS:
        P = load(folder, y).query("n > 0").pivot_table(index=["n", "seed"], columns="arm2", values="success")
        for arm in ("lifeline", "c2_random_pairs", "c3_random_partner", "adaptive", "triangle"):
            for n, g in P.groupby(level="n"):
                d = 100 * (g[arm] - g["c1_splice"]).dropna().values
                h = stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
                D.append(dict(mode=mode, year=y, arm=arm, n=int(n), seeds=len(d), mean=d.mean(), lo=d.mean() - h, hi=d.mean() + h))
pd.DataFrame(D).to_csv("analysis/years/diff_to_c1_by_n.csv", index=False)
print("wrote analysis/years/context_numbers.csv and analysis/years/diff_to_c1_by_n.csv")
