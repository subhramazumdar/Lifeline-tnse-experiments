"""One replicate = one (snapshot, condition, seed).

Protocol (Section VI of the paper):
  1. Skew balances (seeded).
  2. Draw a CALIBRATION workload and an independent EVALUATION workload.
  3. phi(v) = number of v's own payments that failed on the calibration workload
     (base graph).  Lifeline, C1 and C3 target the top-n nodes by phi.
  4. Every arm is evaluated on the same evaluation workload, from the same skewed
     balances.  The "oracle" arm instead takes phi from the evaluation workload
     itself, which is what the previous code did; it is reported only as an upper
     bound on what perfect targeting could achieve.
"""
import time

import numpy as np

from .arms import lifeline, lifeline_triangle, partner_pool, random_pairs, select_targets, splice_in, target_pairs
from .rebalance import ideal_5050, revive_lp, skew_balances
from .routing import evaluate, widest_from
from .workload import make_workload

ARMS_CURVE = ("lifeline", "lifeline_revive", "c1_splice", "c2_random_pairs", "c3_random_partner", "oracle")


def _target_order(phi, rng):
    jitter = rng.random(phi.shape[0])
    return np.lexsort((jitter, -phi)).astype(np.int64)


def _row(base, arm, rule, n, res, cls, n_cls, extra=None):
    out = res["outcome"]
    ok = out == 0
    row = dict(base, arm=arm, rule=rule, n=n,
               success=float(ok.mean()),
               fail_access=float(((out == 1) | (out == 3)).mean()),
               fail_access_sender=float((out == 1).mean()),
               fail_access_receiver=float((out == 3).mean()),
               fail_transit=float((out == 2).mean()))
    for c, name in enumerate(("leafsrc", "leafdst", "router")):
        m = cls == c
        row[f"success_{name}"] = float(ok[m].mean()) if n_cls[c] else np.nan
    if extra:
        row.update(extra)
    return row


def _marked_stats(res, info):
    ch = info.get("channels")
    if ch is None or len(ch) == 0:
        return {}
    used = (res["use_end"] + res["use_transit"]) > 0
    return dict(new_channels=int(len(ch)),
                frac_new_used=float(used.mean()),
                frac_new_transit=float((res["use_transit"] > 0).mean()),
                partner_rev_msat_mean=float(res["revenue_msat"].mean()),
                partner_rev_msat_median=float(np.median(res["revenue_msat"])))


def _keep_channels(dump, cfg, key, info):
    """With cfg["dump_channels"], save the (initiator, partner) pairs of the channels an arm opened."""
    if cfg.get("dump_channels", False):
        dump[key] = np.stack([np.asarray(info["initiators"], dtype=np.int64),
                              np.asarray(info["partners"], dtype=np.int64)])


def run_replicate(pcn, scores, cond, seed, cfg, log=None):
    """Return a list of result rows (dicts)."""
    t0 = time.time()
    ss = np.random.SeedSequence([int(seed), int(cond["cid"])])
    # a 7th stream for the arms added on 29 Dec 2026 (hybrid, adaptive_random); SeedSequence children are
    # indexed, so the first six streams, and every arm that uses them, are unchanged
    r_skew, r_cal, r_eval, r_sel, r_arm, r_orc, r_hyb = [np.random.default_rng(s) for s in ss.spawn(7)]
    mp = dict(max_parts=int(cond.get("max_parts", 1)), min_part=int(cond.get("min_part", 10_000)))
    B = int(cfg["budget_sat"])

    bal0 = skew_balances(pcn, r_skew, prior=cond.get("prior", "profiles"))
    wk = dict(amount=cond.get("amount", "uniform"), a_min=cond.get("a_min", 1_000),
              a_max=cond["a_max"], endpoints=cond.get("endpoints", "uniform"))
    W_cal = make_workload(pcn, cond["n_tx"], r_cal, **wk)
    W_eval = make_workload(pcn, cond["n_tx"], r_eval, **wk)

    deg = pcn.degree
    src, dst = W_eval[0], W_eval[1]
    cls = np.where(deg[src] == 1, 0, np.where(deg[dst] == 1, 1, 2))
    n_cls = np.bincount(cls, minlength=3)
    base = dict(snapshot=cfg["snapshot_name"], cond=cond["name"], seed=int(seed),
                n_tx=cond["n_tx"], a_max=cond["a_max"], amount=wk["amount"],
                endpoints=wk["endpoints"], prior=cond.get("prior", "profiles"))
    rows = []
    dump = dict(src=src, dst=dst, amt=W_eval[2])   # per-payment arrays for later analysis

    # calibration: phi from the sender's own failed payments
    cal = evaluate(pcn, bal0, *W_cal, **mp)
    phi = np.bincount(W_cal[0][cal["outcome"] != 0], minlength=pcn.n).astype(np.int64)
    # where the node's own failed payments broke: beyond its own channel (transit)
    # or at its own channel; a Lightning sender learns this from the error message
    phi_transit = np.bincount(W_cal[0][cal["outcome"] == 2], minlength=pcn.n).astype(np.int64)

    res = evaluate(pcn, bal0, *W_eval, **mp)
    rows.append(_row(base, "base", "", 0, res, cls, n_cls))
    dump["out_base"] = res["outcome"]
    phi_oracle = np.bincount(src[res["outcome"] != 0], minlength=pcn.n).astype(np.int64)

    if cfg.get("references", True):        # Revive and Ideal (off only in add-on runs such as MS_C2.json)
        bal_rev, flow, flow_arcs = revive_lp(pcn, bal0, return_flow=True)
        res = evaluate(pcn, bal_rev, *W_eval, **mp)
        rows.append(_row(base, "revive", "", 0, res, cls, n_cls, dict(revive_volume=float(flow.sum()))))
        res = evaluate(pcn, ideal_5050(pcn, bal0), *W_eval, **mp)
        rows.append(_row(base, "ideal", "", 0, res, cls, n_cls))

    order = _target_order(phi, r_sel)
    # neighbour strength for the adaptive arm (public data only)
    cap_k = pcn.cap
    big_nb = np.empty(pcn.n, dtype=np.int64)
    for v in range(pcn.n):
        arcs_v = pcn.out_arcs[pcn.indptr[v]:pcn.indptr[v + 1]]
        big_nb[v] = pcn.head[arcs_v[np.argmax(cap_k[arcs_v >> 1])]] if arcs_v.size else v
    widest_u = scores["widest"][big_nb]
    leaves = np.nonzero(deg == 1)[0]
    q25_widest = np.quantile(scores["widest"][big_nb[leaves]], 0.25)
    dump["phi"] = phi
    dump["order"] = order[:max(list(cfg.get("n_grid", [])) + list(cfg.get("rules_n", [])) + [1])]
    # Proposition 5 test: widest-path value W(u -> t) on the initial balances for every
    # payment whose sender has exactly one channel (u = its only neighbour)
    leaf_pay = np.nonzero(deg[src] == 1)[0]
    W_u = np.full(src.shape[0], -1, dtype=np.int64)
    if leaf_pay.size and cfg.get("prop5_dump", True):   # off only in add-on runs such as MS_C2.json
        u_of = np.array([int(pcn.neighbours(int(v))[0]) for v in src[leaf_pay]], dtype=np.int64)
        for u in np.unique(u_of):
            wv = widest_from(pcn, bal0, int(u))
            sel = leaf_pay[u_of == u]
            W_u[sel] = wv[dst[sel]]
    dump["W_u"] = W_u
    order_oracle = _target_order(phi_oracle, r_orc)
    main_rule = cfg.get("main_rule", "eigenvector")
    pool_main = partner_pool(scores, main_rule, pcn.n)
    pool_rand = partner_pool(scores, "random", pcn.n)
    arms = cfg.get("arms", ARMS_CURVE)

    for n in cfg["n_grid"]:
        c = B // n
        targets = order[:n]
        if "lifeline" in arms or "lifeline_revive" in arms:
            g, b, info = lifeline(pcn, bal0, targets, pool_main, c, r_arm)
            if "lifeline" in arms:
                res = evaluate(g, b, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
                rows.append(_row(base, "lifeline", main_rule, n, res, cls, n_cls, _marked_stats(res, info)))
                dump[f"out_lifeline_{n}"] = res["outcome"]
                _keep_channels(dump, cfg, f"ch_lifeline_{n}", info)
            if "lifeline_revive" in arms and n in cfg.get("revive_n", cfg["n_grid"]):
                b2, flow, farcs = revive_lp(g, b, return_flow=True)
                on_new = np.isin(farcs >> 1, info["channels"])
                res = evaluate(g, b2, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
                extra = _marked_stats(res, info)
                extra.update(revive_volume=float(flow.sum()),
                             revive_frac_on_new=float(flow[on_new].sum() / max(flow.sum(), 1)),
                             frac_new_with_revive_flow=float(np.isin(info["channels"], farcs[flow > 0] >> 1).mean()))
                rows.append(_row(base, "lifeline_revive", main_rule, n, res, cls, n_cls, extra))
        if "c1_splice" in arms:
            g, b, info = splice_in(pcn, bal0, targets, c)
            res = evaluate(g, b, *W_eval, **mp)
            rows.append(_row(base, "c1_splice", "", n, res, cls, n_cls))
            dump[f"out_c1_{n}"] = res["outcome"]
        if "c2_random_pairs" in arms and not cfg.get("c2_in_loop_end", False):
            g, b, info = random_pairs(pcn, bal0, n, c, r_arm)
            res = evaluate(g, b, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
            rows.append(_row(base, "c2_random_pairs", "", n, res, cls, n_cls, _marked_stats(res, info)))
        if "c3_random_partner" in arms:
            g, b, info = lifeline(pcn, bal0, targets, pool_rand, c, r_arm)
            res = evaluate(g, b, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
            rows.append(_row(base, "c3_random_partner", "random", n, res, cls, n_cls, _marked_stats(res, info)))
            dump[f"out_c3_{n}"] = res["outcome"]
            _keep_channels(dump, cfg, f"ch_c3_{n}", info)
        if "adaptive" in arms:
            # Exploratory arm guided by Proposition 5, specified on 27 Dec 2026 after
            # the first E1 runs and tested on fresh seeds: a target whose (largest)
            # neighbour is in the bottom quartile of widest-path score, among the
            # neighbours of all single-channel nodes, gets a new channel (Lifeline);
            # every other target tops up its existing channel (C1). Uses only public
            # capacities. Same targets, n and capital as the other arms.
            new_mask = widest_u[targets] < q25_widest
            _, b1, _ = splice_in(pcn, bal0, targets[~new_mask], c)
            g, b, info = lifeline(pcn, b1, targets[new_mask], pool_main, c, r_arm)
            res = evaluate(g, b, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
            extra = _marked_stats(res, info)
            extra["adaptive_share_new"] = float(new_mask.mean())
            rows.append(_row(base, "adaptive", main_rule, n, res, cls, n_cls, extra))
            dump[f"out_adaptive_{n}"] = res["outcome"]
            _keep_channels(dump, cfg, f"ch_adaptive_{n}", info)
        if "adaptive_random" in arms or "hybrid" in arms:
            nm = widest_u[targets] < q25_widest
        if "adaptive_random" in arms:
            # Adaptive with random partners (added 29 Dec 2026, plan results/MS_v2_plan.md)
            _, b1, _ = splice_in(pcn, bal0, targets[~nm], c)
            g, b, info = lifeline(pcn, b1, targets[nm], pool_rand, c, r_hyb)
            res = evaluate(g, b, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
            extra = _marked_stats(res, info)
            extra["adaptive_share_new"] = float(nm.mean())
            rows.append(_row(base, "adaptive_random", "random", n, res, cls, n_cls, extra))
            dump[f"out_adaptive_random_{n}"] = res["outcome"]
            _keep_channels(dump, cfg, f"ch_adaptive_random_{n}", info)
        if "hybrid" in arms:
            # Hybrid (added 29 Dec 2026, plan results/MS_v2_plan.md): every target opens a channel to a random
            # partner; a target with a weak neighbour (Adaptive's rule) puts all of c into it, every other target
            # puts the share f of c into it and tops up its largest channel with the rest
            f = float(cfg.get("hybrid_share", 0.25))
            cs = int(round(f * c))
            _, b1, _ = splice_in(pcn, bal0, targets[~nm], c - cs)
            g1, b2, info1 = lifeline(pcn, b1, targets[nm], pool_rand, c, r_hyb)
            g, b, info2 = lifeline(g1, b2, targets[~nm], pool_rand, cs, r_hyb)
            info = dict(channels=np.concatenate([info1["channels"], info2["channels"]]),
                        partners=np.concatenate([info1["partners"], info2["partners"]]),
                        initiators=np.concatenate([info1["initiators"], info2["initiators"]]))
            res = evaluate(g, b, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
            extra = _marked_stats(res, info)
            extra["adaptive_share_new"] = float(nm.mean())
            rows.append(_row(base, "hybrid", "random", n, res, cls, n_cls, extra))
            dump[f"out_hybrid_{n}"] = res["outcome"]
            _keep_channels(dump, cfg, f"ch_hybrid_{n}", info)
        if "target_pairs" in arms and 2 * n <= pcn.n:
            # T2 (added 29 Dec 2026, plan results/MS_v2_plan.md, amendment 3): n channels between pairs of the
            # first 2n targets, so that both ends of every channel are nodes whose payments failed
            g, b, info = target_pairs(pcn, bal0, order, n, c, r_hyb)
            res = evaluate(g, b, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
            rows.append(_row(base, "target_pairs", "", n, res, cls, n_cls, _marked_stats(res, info)))
            dump[f"out_target_pairs_{n}"] = res["outcome"]
            _keep_channels(dump, cfg, f"ch_target_pairs_{n}", info)
        if "c2_random_pairs" in arms and cfg.get("c2_in_loop_end", False):
            g, b, info = random_pairs(pcn, bal0, n, c, r_hyb)
            res = evaluate(g, b, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
            rows.append(_row(base, "c2_random_pairs", "", n, res, cls, n_cls, _marked_stats(res, info)))
            dump[f"out_c2_{n}"] = res["outcome"]
            _keep_channels(dump, cfg, f"ch_c2_{n}", info)
        if "oracle" in arms:
            g, b, info = lifeline(pcn, bal0, order_oracle[:n], pool_main, c, r_arm)
            res = evaluate(g, b, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
            rows.append(_row(base, "oracle", main_rule, n, res, cls, n_cls, _marked_stats(res, info)))

    # partner-rule comparison at fixed n
    for n in cfg.get("rules_n", []):
        c = B // n
        for rule in cfg.get("rules", []):
            if rule == "triangle":
                g, b, info = lifeline_triangle(pcn, bal0, order[:n], scores["triangle_score"], c)
            else:
                pool = partner_pool(scores, rule, pcn.n)
                g, b, info = lifeline(pcn, bal0, order[:n], pool, c, r_arm)
            res = evaluate(g, b, *W_eval, **mp, marked_channels=info["channels"], partners=info["partners"])
            extra = _marked_stats(res, info)
            if len(info["partners"]):
                extra["partner_degree_median"] = float(np.median(pcn.degree[info["partners"]]))
                extra["partner_cyclegain_median"] = float(np.median(scores["cycle_gain"][info["partners"]]))
            extra["targets_without_channel"] = int(n - len(info["partners"]))
            rows.append(_row(base, "rule", rule, n, res, cls, n_cls, extra))
            dump[f"out_rule_{rule}_{n}"] = res["outcome"]

    if log:
        log(f"{cfg['snapshot_name']} {cond['name']} seed={seed} done in {time.time() - t0:.1f}s")
    return rows, dump
