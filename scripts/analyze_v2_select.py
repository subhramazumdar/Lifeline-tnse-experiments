"""Choice of the Hybrid share f on the 2020 design snapshot (plan: results/MS_v2_plan.md, part 1).

    python scripts/analyze_v2_select.py

Rule fixed in the plan: the largest f in {1/8, 1/4, 1/2} for which Hybrid's mean success at its own best n
(n in {1000, 2000, 4000}) is at least C1's at C1's own best n, C1 from the saved 2020 run on the same seeds
(results/MS/2020-09-21). If none qualifies, f = 1/8. Also checks that the new runs reproduce the saved Base
outcomes payment by payment. Writes results/MS_v2_select/selection.json.
"""
import glob
import json
import os

import numpy as np
import pandas as pd

OLD = "results/MS/2020-09-21"
NEW = "results/MS_v2_select"
SHARES = [("f125", 0.125), ("f250", 0.25), ("f500", 0.5)]
GRID = [1000, 2000, 4000]

old = pd.concat([pd.read_csv(f) for f in glob.glob(f"{OLD}/rows_*.csv")])
c1 = old[(old.arm == "c1_splice") & old.n.isin(GRID)].groupby("n").success.mean()
ad = old[(old.arm == "adaptive") & old.n.isin(GRID)].groupby("n").success.mean()
base_old = old[old.arm == "base"].success.mean()
out = dict(c1_by_n=(c1 * 100).round(3).to_dict(), c1_best=float(c1.max() * 100), c1_best_n=int(c1.idxmax()),
           adaptive_best=float(ad.max() * 100), adaptive_best_n=int(ad.idxmax()), base=float(base_old * 100),
           shares={})
same_base = True
for tag, f in SHARES:
    new = pd.concat([pd.read_csv(x) for x in glob.glob(f"{NEW}/{tag}/rows_*.csv")])
    h = new[new.arm == "hybrid"].groupby("n").success.mean()
    for x in glob.glob(f"{NEW}/{tag}/dump_*.npz"):
        y = os.path.join(OLD, os.path.basename(x))
        same_base &= bool(np.array_equal(np.load(x)["out_base"], np.load(y)["out_base"]))
    out["shares"][tag] = dict(f=f, by_n=(h * 100).round(3).to_dict(), best=float(h.max() * 100), best_n=int(h.idxmax()),
                              minus_c1=float((h.max() - c1.max()) * 100), minus_adaptive=float((h.max() - ad.max()) * 100))
ok = [f for tag, f in SHARES if out["shares"][tag]["best"] >= out["c1_best"]]
out["chosen_f"] = max(ok) if ok else 0.125
out["rule_met"] = bool(ok)
out["base_identical_to_saved_runs"] = same_base
json.dump(out, open(f"{NEW}/selection.json", "w"), indent=1)
print(json.dumps(out, indent=1))
