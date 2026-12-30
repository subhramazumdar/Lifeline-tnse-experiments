"""Average the snapshots of each calendar year into one result set per year.

    python scripts/build_years.py --ms results/MS --out results/MS_years --exclude 2020-09-21

For every year, the rows of its snapshots (results/MS/<YYYY-MM-DD>/rows_*.csv) are averaged
within (arm, rule, n, seed): each numeric column becomes the mean over that year's snapshots,
so every snapshot of a year has equal weight. The result is written as
results/MS_years/<YYYY>/rows_years.csv with a run_info.json, in the layout of a single
snapshot, so scripts/analyze_ms.py runs on it unchanged: n* is then the grid value that maximizes
the year's mean success, paired differences are taken within (year, seed), and the pooled
comparisons are over years. With --extra (results/MS_C2, or a comma-separated list such as
results/MS_C2,results/MS_HT), the rows of add-on runs on the same snapshots, seeds and workloads (the random-pair
control C2; Hybrid and T2) are added to each snapshot before averaging; their Base rows must equal those of the main
runs and are then dropped. With --partial-arms (target_pairs, which runs only where 2n <= nodes), an (arm, n) cell of
such an arm that is missing in some snapshot of a year is left out of that year, and the cells left out are printed. run_info.json records the member snapshots, their sizes after
cleaning and the year means of those sizes. Snapshots listed in --exclude are left out.
"""
import argparse
import glob
import json
import os

import numpy as np
import pandas as pd

KEYS = ["arm", "rule", "n", "seed"]
CONFIG_KEYS = ("budget_sat", "n_grid", "seeds", "arms", "rules", "rules_n", "main_rule", "require_policy")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ms", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--exclude", default="", help="comma-separated snapshots to leave out")
    ap.add_argument("--extra", default="", help="comma-separated add-on result folders with the same snapshot names "
                    "(results/MS_C2,results/MS_HT)")
    ap.add_argument("--partial-arms", default="", help="comma-separated arms whose grid may differ between snapshots "
                    "(target_pairs); their cells missing in some snapshot of a year are left out of that year")
    ap.add_argument("--drop-arms", default="", help="comma-separated arms to leave out (e.g. hybrid, run on some snapshots only)")
    a = ap.parse_args()
    exclude = {x for x in a.exclude.split(",") if x}
    snaps = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(a.ms, "*", "run_info.json")))
    snaps = [s for s in snaps if s not in exclude]
    by_year = {}
    for s in snaps:
        by_year.setdefault(s[:4], []).append(s)
    for y, members in sorted(by_year.items()):
        frames, infos, cfg0 = [], {}, None
        for s in members:
            d = os.path.join(a.ms, s)
            ri = json.load(open(os.path.join(d, "run_info.json")))
            cfg = {k: ri["config"].get(k) for k in CONFIG_KEYS}
            if cfg0 is None:
                cfg0, ri0 = cfg, ri
            elif cfg != cfg0:
                raise SystemExit(f"{s}: configuration differs from {members[0]}: "
                                 f"{ {k: (cfg0[k], cfg[k]) for k in cfg if cfg[k] != cfg0[k]} }")
            R = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(d, "rows_*.csv")))], ignore_index=True)
            R["rule"] = R["rule"].fillna("")
            drop = {x for x in a.drop_arms.split(",") if x}
            R = R[~R.arm.isin(drop)]
            for extra in [x for x in a.extra.split(",") if x]:
                files = sorted(glob.glob(os.path.join(extra, s, "rows_*.csv")))
                if not files:
                    raise SystemExit(f"{s}: no add-on rows in {extra}")
                X = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
                X["rule"] = X["rule"].fillna("")
                b0 = R[R.arm == "base"].set_index("seed").success.sort_index()
                b1 = X[X.arm == "base"].set_index("seed").success.sort_index()
                if not b1.index.equals(b0.index) or not np.allclose(b0.values, b1.values):
                    raise SystemExit(f"{s}: Base differs between {a.ms} and {extra}; the runs are not paired")
                X = X[X.arm != "base"]
                if set(X.arm) & set(R.arm):
                    raise SystemExit(f"{s}: arms {set(X.arm) & set(R.arm)} are in two result folders")
                R = pd.concat([R, X], ignore_index=True)
            R["member"] = s
            frames.append(R)
            infos[s] = ri["snapshot"]
        R = pd.concat(frames, ignore_index=True)
        cnt = R.groupby(KEYS).member.nunique()
        partial = {x for x in a.partial_arms.split(",") if x}
        short = cnt[(cnt != len(members)) & cnt.index.get_level_values("arm").isin(partial)]
        if len(short):
            cells = sorted({(k[0], int(k[2])) for k in short.index})
            print(f"{y}: left out (arm, n) {cells}: not run on every snapshot of the year")
            R = R[~R.set_index(["arm", "n"]).index.isin(cells)]
            cnt = R.groupby(KEYS).member.nunique()
        if (cnt != len(members)).any():
            bad = cnt[cnt != len(members)]
            raise SystemExit(f"{y}: {len(bad)} (arm, rule, n, seed) cells are missing in some snapshot, e.g. {bad.index[0]}")
        num = [c for c in R.columns if c not in KEYS and c != "member" and pd.api.types.is_numeric_dtype(R[c])]
        const = [c for c in R.columns if c not in KEYS + num + ["member", "snapshot"]]
        Y = R.groupby(KEYS)[num].mean().reset_index()
        for c in const:
            v = R.groupby(KEYS)[c].first().reset_index(drop=True)
            Y[c] = v.values
        Y["snapshot"] = f"year {y}"
        Y["rule"] = Y["rule"].replace("", np.nan)
        out = os.path.join(a.out, y)
        os.makedirs(out, exist_ok=True)
        Y.to_csv(os.path.join(out, "rows_years.csv"), index=False)
        mean = {k: float(np.mean([infos[s][k] for s in members]))
                for k in ("nodes", "channels", "raw_channels", "capacity_btc", "degree1_nodes", "degree1_share")}
        info = dict(mean, nodes=int(round(mean["nodes"])), channels=int(round(mean["channels"])),
                    degree1_nodes=int(round(mean["degree1_nodes"])), members=members, per_member=infos)
        json.dump({"config": ri0["config"], "snapshot": info, "members": members,
                   "note": "year means of the member snapshots; built by scripts/build_years.py"},
                  open(os.path.join(out, "run_info.json"), "w"), indent=1)
        print(f"{y}: {len(members)} snapshots {members}; {len(Y)} rows; mean nodes {info['nodes']:,}, "
              f"single-channel share {100 * info['degree1_share']:.1f}%")


if __name__ == "__main__":
    main()
