"""Proposition 3 (new channel versus top-up) as a network-level predictor (plan: results/MS_v2_plan.md, part 3).

    PYTHONPATH=.:scripts python scripts/prop5_predictor.py --ms results/MS --graphs configs/resilience_graphs.json \
        --out analysis/predictor [--workers 2]

Uses only what is known before the evaluation workload is routed: the initial balances (re-drawn from the run's
seed), the workload, the target order, the partners each arm drew (replayed as in resilience.py) and widest-path
values on the initial balances. No outcome of a simulated payment enters the prediction.

For every payment that a single-channel target among the first n sends or receives, the predictor applies the
conditions of Proposition 3 in workload order. It tracks only the targets' own channels: the old channel (both
sides), the top-up (C1: c/2 on each side of the old channel) and the new channel (c/2 on each side). The rest of
the network stays at its initial widest paths W(x -> y). A payment succeeds if some combination of an exit
(the old channel, else the new one) and an entry (likewise at the receiver) has enough local balance and a wide
enough path between them; that route is applied to the local balances. Payments that involve no single-channel
target are outside the predictor (predicted to change by nothing).

Writes analysis/predictor/pred_rows.csv (one row per snapshot, seed, arm, n: predicted and observed successes on
the in-scope payments, observed successes on all payments) and the year summaries made by analyze_predictor.py.
"""
import argparse
import json
import os
import sys
from multiprocessing import get_context

import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lifeline.graph import load_snapshot  # noqa: E402
from lifeline.rebalance import skew_balances  # noqa: E402
from lifeline.routing import widest_from  # noqa: E402
from resilience import adaptive_mask, replay, rngs  # noqa: E402

ARMS = ("base", "c1_splice", "lifeline", "adaptive")
OUT_KEY = dict(base="out_base", c1_splice="out_c1_{n}", lifeline="out_lifeline_{n}", adaptive="out_adaptive_{n}")


def predict(src, dst, amt, scope, leaf_target, nb, x0, y0, newp, newq, partner, Wf, Wr):
    """Sequential local prediction for one arm and n.

    leaf_target[v]: v is a single-channel target; nb[v]: its neighbour; x0/y0[v]: v's / neighbour's side of the
    old channel (after any top-up); newp/newq[v]: v's / partner's side of the new channel (0 if none);
    partner[v]: partner or -1. Wf(e, f) = W(e -> f), Wr(f, s) = W(s -> f) on the initial balances.
    """
    x = dict(x0); y = dict(y0); p = dict(newp); q = dict(newq)
    ok = np.zeros(src.shape[0], dtype=bool)
    for k in np.nonzero(scope)[0]:
        s, t, a = int(src[k]), int(dst[k]), int(amt[k])
        exits = []                  # (kind, node) ; kind 0 old channel, 1 new channel, 2 the sender itself
        if leaf_target[s]:
            if x[s] >= a:
                exits.append((0, nb[s]))
            if partner[s] >= 0 and p[s] >= a:
                exits.append((1, partner[s]))
        else:
            exits.append((2, s))
        entries = []
        if leaf_target[t]:
            if y[t] >= a:
                entries.append((0, nb[t]))
            if partner[t] >= 0 and q[t] >= a:
                entries.append((1, partner[t]))
        else:
            entries.append((2, t))
        done = False
        for ke, e in exits:
            for kf, f in entries:
                if e == f:
                    w = np.iinfo(np.int64).max
                elif ke == 2:
                    w = Wr(f, e)
                else:
                    w = Wf(e, f)
                if w >= a:
                    if ke == 0:
                        x[s] -= a; y[s] += a
                    elif ke == 1:
                        p[s] -= a; q[s] += a
                    if kf == 0:
                        y[t] -= a; x[t] += a
                    elif kf == 1:
                        q[t] -= a; p[t] += a
                    done = True
                    break
            if done:
                break
        ok[k] = done
    return ok


def run_one(args):
    snap, seed, ms, graph_path = args
    cfg = json.load(open(os.path.join(ms, snap, "run_info.json")))["config"]
    cond = cfg["conditions"][0]
    pcn = load_snapshot(graph_path, merge="sum", require_policy=bool(cfg.get("require_policy", False)))
    scores = dict(np.load(os.path.join(ms, snap, "scores.npz")))
    d = np.load(os.path.join(ms, snap, f"dump_{cond['name']}_s{seed}.npz"))
    r_skew = rngs(seed, cond["cid"])[0]
    bal0 = skew_balances(pcn, r_skew, prior=cond.get("prior", "profiles"))
    src, dst, amt, order = d["src"], d["dst"], d["amt"], d["order"]
    deg = pcn.degree
    B = int(cfg["budget_sat"])
    # check that the re-drawn balances are the run's: W(u -> t) for leaf senders must match the saved values
    leafpay = np.nonzero(deg[src] == 1)[0]
    nb_all = np.full(pcn.n, -1, dtype=np.int64)
    leaves = np.nonzero(deg == 1)[0]
    for v in leaves:
        nb_all[v] = int(pcn.neighbours(int(v))[0])
    chk = leafpay[:50]
    ok_chk = all(widest_from(pcn, bal0, int(nb_all[src[k]]))[dst[k]] == d["W_u"][k] for k in chk[:10])
    # old channel arc of each leaf: arc v -> u
    arc_vu = np.full(pcn.n, -1, dtype=np.int64)
    for v in leaves:
        arc_vu[v] = pcn.out_arcs[pcn.indptr[v]]
    cfg_c2 = dict(conditions=[dict(cid=cond["cid"])], n_grid=[])
    chans, _ = replay(pcn, scores, order, seed, cfg, cfg_c2)
    grid = cfg["n_grid"]
    # widest-path values needed: exits are neighbours of leaf targets and partners; entries the same
    maxn = max(grid)
    tgt_all = order[:maxn]
    leaf_t_all = tgt_all[deg[tgt_all] == 1]
    partners_all = set()
    for (arm, n), (ini, par) in chans.items():
        if arm in ("lifeline", "adaptive"):
            partners_all.update(int(h) for h in par)
    hubs = set(int(nb_all[v]) for v in leaf_t_all) | partners_all
    # forward: W(e -> .) for every hub e; reverse: W(. -> f) for every hub f (balances of the reverse arcs)
    bal_rev = bal0.copy()
    bal_rev[0::2], bal_rev[1::2] = bal0[1::2], bal0[0::2]
    R = np.unique(np.concatenate([src, dst, np.array(sorted(hubs), dtype=np.int64)]))
    pos = np.full(pcn.n, -1, dtype=np.int64)
    pos[R] = np.arange(R.shape[0])
    fwd, rev = {}, {}
    for h in hubs:                       # keep only the columns that a query can ask for
        fwd[h] = widest_from(pcn, bal0, h)[R]
        rev[h] = widest_from(pcn, bal_rev, h)[R]

    def Wf(e, f):
        return int(fwd[e][pos[f]])

    def Wr(f, s):
        return int(rev[f][pos[s]])

    rows = []
    for n in grid:
        c = B // n
        half = c // 2
        targets = order[:n]
        lt = np.zeros(pcn.n, dtype=bool)
        lt[targets[deg[targets] == 1]] = True
        scope = lt[src] | lt[dst]
        amask = adaptive_mask(pcn, scores, targets)
        for arm in ARMS:
            x0, y0, p0, q0 = {}, {}, {}, {}
            partner = np.full(pcn.n, -1, dtype=np.int64)
            topup = set()
            if arm == "c1_splice":
                topup = set(int(v) for v in targets)
            elif arm == "adaptive":
                topup = set(int(v) for v in targets[~amask])
            if arm in ("lifeline", "adaptive"):
                ini, par = chans[(arm, n)]
                partner[ini] = par
            for v in np.nonzero(lt)[0]:
                v = int(v)
                a = int(arc_vu[v])
                x0[v] = int(bal0[a]) + (half if v in topup else 0)
                y0[v] = int(bal0[a ^ 1]) + (c - half if v in topup else 0)
                p0[v] = half if partner[v] >= 0 else 0
                q0[v] = c - half if partner[v] >= 0 else 0
            ok = predict(src, dst, amt, scope, lt, nb_all, x0, y0, p0, q0, partner, Wf, Wr)
            obs = d[OUT_KEY[arm].format(n=n)] == 0
            rows.append(dict(snapshot=snap, seed=seed, arm=arm, n=n, n_scope=int(scope.sum()),
                             pred_scope=int(ok[scope].sum()), obs_scope=int(obs[scope].sum()),
                             obs_all=int(obs.sum()), n_pay=int(src.shape[0]), n_hubs=len(hubs),
                             check_balances=ok_chk))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ms", default="results/MS")
    ap.add_argument("--graphs", default="configs/resilience_graphs.json")
    ap.add_argument("--out", default="analysis/predictor")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--only", default="")
    ap.add_argument("--seeds", default="")
    a = ap.parse_args()
    graphs = json.load(open(a.graphs))
    snaps = sorted(graphs) if not a.only else a.only.split(",")
    os.makedirs(a.out, exist_ok=True)
    tasks = []
    for snap in snaps:
        cfg = json.load(open(os.path.join(a.ms, snap, "run_info.json")))["config"]
        seeds = cfg["seeds"] if not a.seeds else [int(s) for s in a.seeds.split(",")]
        tasks += [(snap, s, a.ms, graphs[snap]) for s in seeds]
    rows = []
    with get_context("fork").Pool(a.workers) as pool:
        for r in pool.imap_unordered(run_one, tasks):
            rows += r
            print("done", r[0]["snapshot"], r[0]["seed"], "balances check", r[0]["check_balances"], flush=True)
    df = pd.DataFrame(rows).sort_values(["snapshot", "seed", "arm", "n"])
    df.to_csv(os.path.join(a.out, "pred_rows.csv" if not a.only else f"pred_rows_{a.only.replace(',', '_')}.csv"),
              index=False)


if __name__ == "__main__":
    main()
