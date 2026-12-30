"""Year-level summary of the Proposition 3 predictor (plan: results/MS_v2_plan.md, part 3).

    python scripts/analyze_predictor.py

Input: analysis/predictor/pred_rows.csv (scripts/prop5_predictor.py). All quantities are in percentage points of
all 5,000 evaluation payments. For an arm and n:
  predicted gain over Base = (predicted successes of the arm - predicted successes of Base) on the in-scope payments
                             (payments sent or received by a single-channel target among the first n); payments out
                             of scope are predicted not to change
  observed gain over Base  = observed successes of the arm - observed successes of Base, on all payments
A year's value is the mean over its 3 snapshots of the seed values, then over the 10 seeds (95% t-interval over
seeds for the observed curves). Writes analysis/predictor/{pred_year_n.csv, pred_nstar.csv, pred_summary.json}.
"""
import json
import os

import numpy as np
import pandas as pd
from scipy import stats

IN = "analysis/predictor/pred_rows.csv"
OUT = "analysis/predictor"
YEARS = [2023, 2024, 2025, 2026]
GRAPHS = json.load(open("configs/resilience_graphs.json"))

d = pd.read_csv(IN)
d["year"] = d.snapshot.str[:4].astype(int)
d = d[d.year.isin(YEARS)]
assert d.check_balances.all(), "re-drawn balances differ from a run's"
w = d.pivot_table(index=["year", "snapshot", "seed", "n"], columns="arm",
                  values=["pred_scope", "obs_all", "obs_scope", "n_pay"])
npay = w[("n_pay", "base")]
res = pd.DataFrame(index=w.index)
for arm in ["c1_splice", "lifeline", "adaptive"]:
    res[f"pred_gain_{arm}"] = 100 * (w[("pred_scope", arm)] - w[("pred_scope", "base")]) / npay
    res[f"obs_gain_{arm}"] = 100 * (w[("obs_all", arm)] - w[("obs_all", "base")]) / npay
    res[f"obs_scope_gain_{arm}"] = 100 * (w[("obs_scope", arm)] - w[("obs_scope", "base")]) / npay
for arm in ["lifeline", "adaptive"]:
    res[f"pred_{arm}_minus_c1"] = res[f"pred_gain_{arm}"] - res["pred_gain_c1_splice"]
    res[f"obs_{arm}_minus_c1"] = res[f"obs_gain_{arm}"] - res["obs_gain_c1_splice"]
    res[f"obs_scope_{arm}_minus_c1"] = res[f"obs_scope_gain_{arm}"] - res["obs_scope_gain_c1_splice"]
res = res.reset_index()
# year value per seed: mean over the year's snapshots
per_seed = res.groupby(["year", "seed", "n"]).mean(numeric_only=True).reset_index()


def ci(x):
    x = np.asarray(x, dtype=float)
    h = stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))
    return x.mean(), x.mean() - h, x.mean() + h


rows = []
for (yr, n), g in per_seed.groupby(["year", "n"]):
    r = dict(year=yr, n=n)
    for col in [c for c in g.columns if c.startswith(("pred_", "obs_"))]:
        m, lo, hi = ci(g[col])
        r[col] = m
        if col.startswith("obs_") and "minus" in col:
            r[col + "_lo"], r[col + "_hi"] = lo, hi
    rows.append(r)
yn = pd.DataFrame(rows)
yn.to_csv(os.path.join(OUT, "pred_year_n.csv"), index=False)

# best n per arm and year, predicted versus observed
ns = []
for yr, g in yn.groupby("year"):
    for arm in ["c1_splice", "lifeline", "adaptive"]:
        ns.append(dict(year=yr, arm=arm, pred_nstar=int(g.n.values[np.argmax(g[f"pred_gain_{arm}"].values)]),
                       obs_nstar=int(g.n.values[np.argmax(g[f"obs_gain_{arm}"].values)])))
ns = pd.DataFrame(ns)
ns.to_csv(os.path.join(OUT, "pred_nstar.csv"), index=False)

summ = {}
for comp in ["lifeline_minus_c1", "adaptive_minus_c1"]:
    p, o, os_ = yn[f"pred_{comp}"].values, yn[f"obs_{comp}"].values, yn[f"obs_scope_{comp}"].values
    summ[comp] = dict(points=int(len(p)), sign_agree=int((np.sign(p) == np.sign(o)).sum()),
                      pearson_r=float(np.corrcoef(p, o)[0, 1]), mae_pp=float(np.abs(p - o).mean()),
                      pearson_r_scope=float(np.corrcoef(p, os_)[0, 1]), mae_scope_pp=float(np.abs(p - os_).mean()),
                      pred_range=[float(p.min()), float(p.max())], obs_range=[float(o.min()), float(o.max())])
for arm in ["c1_splice", "lifeline", "adaptive"]:
    p, o = yn[f"pred_gain_{arm}"].values, yn[f"obs_gain_{arm}"].values
    summ[f"gain_{arm}"] = dict(pearson_r=float(np.corrcoef(p, o)[0, 1]), mean_ratio_pred_to_obs=float(p.sum() / o.sum()),
                               scope_share_of_obs_gain=float(yn[f"obs_scope_gain_{arm}"].sum() / yn[f"obs_gain_{arm}"].sum()))
summ["nstar_agree"] = int((ns.pred_nstar == ns.obs_nstar).sum())
summ["nstar_total"] = int(len(ns))
# crossover: smallest n at which Lifeline - C1 is negative, per year
cr = {}
for yr, g in yn.sort_values("n").groupby("year"):
    def first_neg(v):
        idx = np.nonzero(v < 0)[0]
        return int(g.n.values[idx[0]]) if idx.size else None
    cr[str(yr)] = dict(pred=first_neg(g.pred_lifeline_minus_c1.values), obs=first_neg(g.obs_lifeline_minus_c1.values))
summ["first_n_with_topup_ahead"] = cr
json.dump(summ, open(os.path.join(OUT, "pred_summary.json"), "w"), indent=1)
print(yn[["year", "n", "pred_lifeline_minus_c1", "obs_lifeline_minus_c1", "obs_scope_lifeline_minus_c1",
          "pred_adaptive_minus_c1", "obs_adaptive_minus_c1"]].round(2).to_string(index=False))
print(ns.to_string(index=False))
print(json.dumps(summ, indent=1))
