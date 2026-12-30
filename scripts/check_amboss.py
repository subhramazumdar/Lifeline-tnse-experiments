"""Check the Amboss event-log graph against a complete graph of the same day (rule in results/MS/SNAPSHOTS.md).

    cd scripts && python check_amboss.py --amboss ../results/MS_validation/amboss-2023-05-16 \
        --full ../results/MS/2023-05-16 --out ../results/MS_validation/check_2023-05-16.json

The Amboss graphs of 2022 are used only if P1 (Lifeline - Triangle), P3 (Lifeline - C1), each at the arms' own n*,
and Lifeline - C1 at every n have the same sign on both graphs and differ by at most 1 pp (means over seeds).
Exit status 0 if the rule holds, 1 if not.
"""
import argparse
import json
import os
import sys

import pandas as pd

from analyze_ms import load, at_nstar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--amboss", required=True)
    ap.add_argument("--full", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    vals = {}
    for tag, d in (("amboss", a.amboss), ("full", a.full)):
        parent, name = os.path.split(os.path.abspath(d))
        R, _ = load(parent)
        R = R[R.snap == name]
        S, nstar = at_nstar(R)
        v = {"P1": 100 * (S[(name, "lifeline")].mean() - S[(name, "triangle")].mean()),
             "P3": 100 * (S[(name, "lifeline")].mean() - S[(name, "c1_splice")].mean())}
        for n in sorted(R[R.n > 0].n.unique()):
            m = R[R.n == n].groupby("arm2").success.mean()
            v[f"L-C1 n={int(n)}"] = 100 * (m["lifeline"] - m["c1_splice"])
        v["Base"] = 100 * S[(name, "base")].mean()
        vals[tag] = v
    rows, ok = [], True
    for k in vals["full"]:
        f, b = vals["full"][k], vals["amboss"][k]
        if k == "Base":
            rows.append(dict(quantity=k, full=round(f, 2), amboss=round(b, 2), counts=False))
            continue
        same = (f > 0) == (b > 0)
        close = abs(f - b) <= 1.0
        ok &= same and close
        rows.append(dict(quantity=k, full=round(f, 2), amboss=round(b, 2), same_sign=bool(same),
                         within_1pp=bool(close), counts=True))
    json.dump({"rule_holds": bool(ok), "rows": rows}, open(a.out, "w"), indent=1)
    print(pd.DataFrame(rows).to_string(index=False))
    print("rule holds" if ok else "rule fails")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
