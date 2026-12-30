"""Resilience of the augmented graphs to node failures (graph connectivity only; plan: results/MS_resilience_plan.md).

    PYTHONPATH=.:scripts python scripts/resilience.py --ms results/MS --graphs <dir> --out results/MS_resilience \
        [--workers 2] [--check]

For every snapshot of results/MS and every seed, the channels each arm added in the payment runs are rebuilt by
replaying the runner's random draws in the runner's order (configs/MS.json: Lifeline, C1, C3 and Adaptive for each
n, then triangle closing; configs/MS_C2.json: random pairs C2). Runs made with "dump_channels" (configs/MS_v2.json) saved each arm's
channels in the dumps, which are read instead of replayed. The targets are the saved target order of that
seed (dump_*.npz). C1 adds no channel, so its graph is the unmodified one ("c1_splice"). With --check, one seed per
snapshot is verified by re-routing the evaluation workload with the rebuilt Lifeline channels at n = 2,000 and
comparing every payment's outcome with the saved one.

Failure models, for each arm and n:
  neighbor   every single-channel target's only neighbor goes offline (one at a time);
             metric: share of those targets still in the largest connected component (LCC)
  top<k>     the k highest-degree nodes of the unmodified graph are removed, k in K_TOP
  rand<f>    a uniformly random share f of all nodes is removed (same nodes for every arm within a seed)
For top<k> and rand<f>: share of the surviving targets in the LCC, share of the surviving single-channel targets
in the LCC, and share of all surviving nodes in the LCC. Writes results/MS_resilience/<snapshot>/rows_s<seed>.csv.
"""
import argparse
import glob
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from lifeline.arms import lifeline, lifeline_triangle, partner_pool, random_pairs  # noqa: E402
from lifeline.graph import load_snapshot  # noqa: E402

K_TOP = (10, 25, 50, 100, 200)
F_RAND = (0.05, 0.10, 0.20)
N_NEIGHBOR = (2000,)          # own-neighbor failure is computed at the main n only (one LCC per distinct neighbor)


def rngs(seed, cid):
    return [np.random.default_rng(s) for s in np.random.SeedSequence([int(seed), int(cid)]).spawn(6)]


def adaptive_mask(pcn, scores, targets):
    cap_k = pcn.cap
    big_nb = np.empty(pcn.n, dtype=np.int64)
    for v in range(pcn.n):
        arcs_v = pcn.out_arcs[pcn.indptr[v]:pcn.indptr[v + 1]]
        big_nb[v] = pcn.head[arcs_v[np.argmax(cap_k[arcs_v >> 1])]] if arcs_v.size else v
    widest_u = scores["widest"][big_nb]
    leaves = np.nonzero(pcn.degree == 1)[0]
    q25 = np.quantile(scores["widest"][big_nb[leaves]], 0.25)
    return widest_u[targets] < q25


def replay(pcn, scores, order, seed, cfg, cfg_c2, bal=None):
    """Channels added by each arm, as {(arm, n): (initiators, partners)}, in the runner's order of draws."""
    zero = np.zeros(2 * pcn.m, dtype=np.int64) if bal is None else bal
    cid = cfg["conditions"][0]["cid"]
    B = int(cfg["budget_sat"])
    pool_main = partner_pool(scores, cfg.get("main_rule", "eigenvector"), pcn.n)
    pool_rand = partner_pool(scores, "random", pcn.n)
    r_arm = rngs(seed, cid)[4]
    out, keep = {}, {}
    for n in cfg["n_grid"]:
        c = B // n
        targets = order[:n]
        g, b, info = lifeline(pcn, zero, targets, pool_main, c, r_arm)
        out[("lifeline", n)] = (info["initiators"], info["partners"])
        if n == 2000:
            keep["lifeline_2000"] = (g, b)
        out[("c1_splice", n)] = (np.zeros(0, np.int64), np.zeros(0, np.int64))
        _, _, info = lifeline(pcn, zero, targets, pool_rand, c, r_arm)
        out[("c3_random_partner", n)] = (info["initiators"], info["partners"])
        m = adaptive_mask(pcn, scores, targets)
        _, _, info = lifeline(pcn, zero, targets[m], pool_main, c, r_arm)
        out[("adaptive", n)] = (info["initiators"], info["partners"])
    for n in cfg.get("rules_n", []):
        if "triangle" in cfg.get("rules", []):
            _, _, info = lifeline_triangle(pcn, zero, order[:n], scores["triangle_score"], B // n)
            out[("triangle", n)] = (info["initiators"], info["partners"])
    r_arm2 = rngs(seed, cfg_c2["conditions"][0]["cid"])[4]
    for n in cfg_c2["n_grid"]:
        _, _, info = random_pairs(pcn, zero, n, B // n, r_arm2)
        out[("c2_random_pairs", n)] = (info["initiators"], info["partners"])
    return out, keep


def lcc_member(n_nodes, eu, ev, removed):
    """Boolean mask of nodes in the largest connected component after removing `removed` (bool mask)."""
    ok = ~(removed[eu] | removed[ev])
    a, b = eu[ok], ev[ok]
    A = csr_matrix((np.ones(a.size, dtype=np.int8), (a, b)), shape=(n_nodes, n_nodes))
    _, lab = connected_components(A, directed=False)
    alive = ~removed
    cnt = np.bincount(lab[alive], minlength=lab.max() + 1)
    return (lab == np.argmax(cnt)) & alive


def run_snapshot(args):
    snap, ms_dir, graph_path, out_dir, check, only_seeds = args
    cfg = json.load(open(os.path.join(ms_dir, snap, "run_info.json")))["config"]
    cfg_c2 = json.load(open(os.path.join(ROOT, "configs", "MS_C2.json")))
    pcn = load_snapshot(graph_path, merge="sum", require_policy=bool(cfg.get("require_policy", False)))
    scores = dict(np.load(os.path.join(ms_dir, snap, "scores.npz")))
    deg0 = pcn.degree
    top_order = np.argsort(-deg0, kind="stable")
    os.makedirs(os.path.join(out_dir, snap), exist_ok=True)
    log = []
    for seed in (only_seeds or cfg["seeds"]):
        dump = np.load(os.path.join(ms_dir, snap, f"dump_{cfg['conditions'][0]['name']}_s{seed}.npz"))
        order = dump["order"].astype(np.int64)
        bal = None
        if check and seed == cfg["seeds"][0]:
            from lifeline.rebalance import skew_balances
            from lifeline.routing import evaluate
            from lifeline.workload import make_workload
            r_skew, r_cal, r_eval, r_sel, r_arm, r_orc = rngs(seed, cfg["conditions"][0]["cid"])
            bal = skew_balances(pcn, r_skew, prior="profiles")
        if cfg.get("dump_channels", False):
            # runs with dump_channels (e.g. configs/MS_v2.json) saved every arm's channels: no replay needed
            added, keep = {}, {}
            for k in dump.files:
                if k.startswith("ch_"):
                    arm, nn = k[3:].rsplit("_", 1)
                    arm = {"c3": "c3_random_partner", "c2": "c2_random_pairs"}.get(arm, arm)
                    added[(arm, int(nn))] = (dump[k][0].astype(np.int64), dump[k][1].astype(np.int64))
            if "c1_splice" in cfg.get("arms", []):
                for nn in cfg["n_grid"]:
                    added[("c1_splice", nn)] = (np.zeros(0, np.int64), np.zeros(0, np.int64))
            bal = None
        else:
            added, keep = replay(pcn, scores, order, seed, cfg, cfg_c2, bal)
        if bal is not None and "lifeline_2000" in keep:
            cond = cfg["conditions"][0]
            W = make_workload(pcn, cond["n_tx"], r_eval, amount="uniform", a_min=1_000, a_max=cond["a_max"],
                              endpoints="uniform")
            same_w = np.array_equal(W[0], dump["src"]) and np.array_equal(W[1], dump["dst"]) and np.array_equal(W[2], dump["amt"])
            g, b = keep["lifeline_2000"]
            res = evaluate(g, b, *W)
            same = int((res["outcome"] == dump["out_lifeline_2000"]).sum())
            log.append(f"{snap} seed {seed}: workload identical {same_w}; Lifeline n=2000 outcomes identical "
                       f"for {same} of {len(res['outcome'])} payments")
        rng_f = np.random.default_rng([int(seed), 7919])
        rand_sets = {f: rng_f.permutation(pcn.n)[:int(round(f * pcn.n))] for f in F_RAND}
        rows = []
        for (arm, n), (us, vs) in sorted(added.items()):
            eu = np.concatenate([pcn.cu, us]).astype(np.int64)
            ev = np.concatenate([pcn.cv, vs]).astype(np.int64)
            targets = order[:2 * n] if arm == "target_pairs" else order[:n]   # T2 serves the first 2n targets
            single = targets[deg0[targets] == 1]
            scen = [(f"top{k}", top_order[:k]) for k in K_TOP] + [(f"rand{int(100 * f)}", rand_sets[f]) for f in F_RAND]
            for name, rem in scen:
                removed = np.zeros(pcn.n, dtype=bool)
                removed[rem] = True
                inl = lcc_member(pcn.n, eu, ev, removed)
                t_alive = targets[~removed[targets]]
                s_alive = single[~removed[single]]
                rows.append(dict(snapshot=snap, seed=int(seed), arm=arm, n=int(n), scenario=name,
                                 targets_in_lcc=float(inl[t_alive].mean()) if t_alive.size else np.nan,
                                 single_targets_in_lcc=float(inl[s_alive].mean()) if s_alive.size else np.nan,
                                 nodes_in_lcc=float(inl.sum() / (~removed).sum()),
                                 new_channels=int(us.size)))
            if n in N_NEIGHBOR:
                # own-neighbor failure: each single-channel target loses its only neighbor
                nb = np.array([int(pcn.neighbours(int(v))[0]) for v in single], dtype=np.int64)
                stay = np.zeros(single.size, dtype=bool)
                has_new = np.isin(single, us) | np.isin(single, vs)
                for u in np.unique(nb[has_new]):
                    removed = np.zeros(pcn.n, dtype=bool)
                    removed[u] = True
                    inl = lcc_member(pcn.n, eu, ev, removed)
                    sel = (nb == u) & has_new
                    stay[sel] = inl[single[sel]]
                rows.append(dict(snapshot=snap, seed=int(seed), arm=arm, n=int(n), scenario="neighbor",
                                 targets_in_lcc=np.nan, single_targets_in_lcc=float(stay.mean()) if single.size else np.nan,
                                 nodes_in_lcc=np.nan, new_channels=int(us.size)))
        pd.DataFrame(rows).to_csv(os.path.join(out_dir, snap, f"rows_s{seed}.csv"), index=False)
    return snap, log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ms", required=True)
    ap.add_argument("--graphs", required=True, help="JSON of snapshot -> graph path")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--seeds", default="", help="comma-separated seeds (default: all of the run)")
    ap.add_argument("--only", default="", help="comma-separated snapshots (default: all in --graphs)")
    a = ap.parse_args()
    graphs = json.load(open(a.graphs))
    seeds = [int(x) for x in a.seeds.split(",") if x]
    only = {x for x in a.only.split(",") if x}
    tasks = [(s, a.ms, p, a.out, a.check, seeds) for s, p in sorted(graphs.items()) if not only or s in only]
    with Pool(a.workers) as pool:
        for snap, log in pool.imap_unordered(run_snapshot, tasks):
            for line in log:
                print(line, flush=True)
            print(f"{snap} done", flush=True)


if __name__ == "__main__":
    main()
