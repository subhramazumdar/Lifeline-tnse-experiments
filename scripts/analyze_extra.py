"""Per-snapshot diagnostics for the multi-snapshot study, from results/MS/<snapshot>/.

    python analyze_extra.py --ms ../results/MS --out ../analysis/ms

Writes
  extra_snapshot_facts.csv  failing senders per seed (phi > 0), Base failure breakdown,
                            Lifeline channel use and partner fee revenue at Lifeline's n*
  extra_gain_split.csv      change in success relative to Base at n, split into payments
                            whose sender or receiver is a target ("targets' own") and all
                            other payments; shares of the evaluation workload
  extra_prop5_2x2.csv       Proposition 5, both conditions: payments of single-channel targets
                            grouped by (W_u < amount) x (amount <= c/2), n = 1000, 2000, 4000
  extra_prop5.csv           Proposition 5 test: payments sent by single-channel targets,
                            grouped by W_u (widest-path value from the sender's only
                            neighbor to the destination, initial balances) against the
                            amount and by quartile of W_u; Lifeline - C1 success (pp)
"""
import argparse
import glob
import os

import numpy as np
import pandas as pd

from analyze import ci


def nstar_of(R, arm):
    m = R[R.arm == arm].groupby("n").success.mean()
    return int(m.idxmax())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ms", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    facts, split, p5, p5x = [], [], [], []
    for d in sorted(glob.glob(os.path.join(a.ms, "*"))):
        files = sorted(glob.glob(os.path.join(d, "rows_*.csv")))
        if not files:
            continue
        snap = os.path.basename(d)
        R = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
        n_l = nstar_of(R, "lifeline")
        base = R[R.arm == "base"]
        life = R[(R.arm == "lifeline") & (R.n == n_l)]
        seeds = sorted(R.seed.unique())
        nfail, recs = [], []
        for s in seeds:
            z = np.load(os.path.join(d, f"dump_tx5k_a250k_s{s}.npz"))
            nfail.append(int((z["phi"] > 0).sum()))
            # gain split at Lifeline's n* for Lifeline and C1
            for n in (1000, 2000, 4000):
                if f"out_lifeline_{n}" not in z.files:
                    continue
                tg = np.zeros(z["phi"].shape[0], dtype=bool)
                tg[z["order"][:n]] = True
                own = tg[z["src"]] | tg[z["dst"]]
                ok0 = z["out_base"] == 0
                for arm, key in (("Lifeline", "lifeline"), ("C1", "c1"), ("C3", "c3")):
                    ok = z[f"out_{key}_{n}"] == 0
                    split.append(dict(snapshot=snap, seed=s, n=n, arm=arm, own_share=own.mean(),
                                      gain_own_pp=100 * (ok[own].sum() - ok0[own].sum()) / own.size,
                                      gain_other_pp=100 * (ok[~own].sum() - ok0[~own].sum()) / own.size))
            # Proposition 5 test at Lifeline's n*
            tg = np.zeros(z["phi"].shape[0], dtype=bool)
            tg[z["order"][:n_l]] = True
            sel = tg[z["src"]] & (z["W_u"] >= 0)
            recs.append(pd.DataFrame(dict(seed=s, W=z["W_u"][sel], amt=z["amt"][sel],
                                          life=(z[f"out_lifeline_{n_l}"][sel] == 0).astype(float),
                                          c1=(z[f"out_c1_{n_l}"][sel] == 0).astype(float))))
        # Proposition 5, both conditions: (W_u < amount) x (amount <= c/2), at several n
        B = 600_000_000
        for n in (1000, 2000, 4000):
            recs2 = []
            for s in seeds:
                z = np.load(os.path.join(d, f"dump_tx5k_a250k_s{s}.npz"))
                if f"out_lifeline_{n}" not in z.files:
                    continue
                tg = np.zeros(z["phi"].shape[0], dtype=bool)
                tg[z["order"][:n]] = True
                sel = tg[z["src"]] & (z["W_u"] >= 0)
                W, amt = z["W_u"][sel], z["amt"][sel]
                grp = np.where(W < amt, "W_u<a", "W_u>=a").astype(object) + np.where(amt <= (B // n) // 2, ", a<=c/2", ", a>c/2")
                recs2.append(pd.DataFrame(dict(seed=s, g=grp, life=(z[f"out_lifeline_{n}"][sel] == 0).astype(float),
                                               c1=(z[f"out_c1_{n}"][sel] == 0).astype(float))))
            if not recs2:
                continue
            P2 = pd.concat(recs2, ignore_index=True)
            for g, sub in P2.groupby("g"):
                per = sub.groupby("seed")[["life", "c1"]].mean()
                m, lo, hi = ci(100 * (per["life"] - per["c1"]).values)
                p5x.append(dict(snapshot=snap, n=n, c_half=(B // n) // 2, group=g, payments=len(sub),
                                lifeline_success=round(100 * sub.life.mean(), 1), c1_success=round(100 * sub.c1.mean(), 1),
                                lifeline_minus_c1=round(m, 2), lo=round(lo, 2), hi=round(hi, 2)))
        facts.append(dict(snapshot=snap, lifeline_nstar=n_l,
                          failing_senders_mean=np.mean(nfail), failing_senders_min=min(nfail), failing_senders_max=max(nfail),
                          base_success=100 * base.success.mean(),
                          base_fail_access_sender=100 * base.fail_access_sender.mean(),
                          base_fail_access_receiver=100 * base.fail_access_receiver.mean(),
                          base_fail_transit=100 * base.fail_transit.mean(),
                          access_share_of_failures=100 * (base.fail_access.sum() / (base.fail_access + base.fail_transit).sum()),
                          lifeline_frac_new_used=100 * life.frac_new_used.mean(),
                          lifeline_frac_new_transit=100 * life.frac_new_transit.mean(),
                          partner_rev_sat_median=life.partner_rev_msat_median.mean() / 1000,
                          partner_rev_sat_mean=life.partner_rev_msat_mean.mean() / 1000))
        P = pd.concat(recs, ignore_index=True)
        P["q"] = pd.qcut(P["W"].rank(method="first"), 4, labels=["Q1", "Q2", "Q3", "Q4"])
        P["bottleneck"] = np.where(P["W"] < P["amt"], "W_u < amount", "W_u >= amount")
        for key in ("q", "bottleneck"):
            for g, sub in P.groupby(key, observed=True):
                per = sub.groupby("seed")[["life", "c1"]].mean()
                m, lo, hi = ci(100 * (per["life"] - per["c1"]).values)
                p5.append(dict(snapshot=snap, n=n_l, group=str(g), payments=len(sub),
                               lifeline_minus_c1=round(m, 2), lo=round(lo, 2), hi=round(hi, 2)))
    F = pd.DataFrame(facts)
    F.to_csv(os.path.join(a.out, "extra_snapshot_facts.csv"), index=False)
    S = pd.DataFrame(split)
    G = S.groupby(["snapshot", "n", "arm"]).agg(own_share=("own_share", "mean"), gain_own_pp=("gain_own_pp", "mean"),
                                                gain_other_pp=("gain_other_pp", "mean")).reset_index()
    G.to_csv(os.path.join(a.out, "extra_gain_split.csv"), index=False)
    pd.DataFrame(p5).to_csv(os.path.join(a.out, "extra_prop5.csv"), index=False)
    pd.DataFrame(p5x).to_csv(os.path.join(a.out, "extra_prop5_2x2.csv"), index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(F.round(2).to_string(index=False))
        print(G.round(3).to_string(index=False))
        print(pd.DataFrame(p5).to_string(index=False))
        print(pd.DataFrame(p5x).to_string(index=False))


if __name__ == "__main__":
    main()
