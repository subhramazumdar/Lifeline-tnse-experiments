"""Interventions compared in the paper.  Every function returns (pcn, bal, info).

All capital-adding arms receive the same channel count n and per-channel
capital c = B // n, split 50/50 between the two sides.
"""
import numpy as np


def select_targets(phi, n, rng):
    """Top-n nodes by failure count phi, ties broken uniformly at random."""
    jitter = rng.random(phi.shape[0])
    order = np.lexsort((jitter, -phi))        # primary: phi desc, secondary: random
    return order[:n].astype(np.int64)


def _new_channel_bal(bal, c):
    half = c // 2
    add = np.empty(2 * len(c), dtype=np.int64)
    add[0::2] = half
    add[1::2] = c - half
    return np.concatenate([bal, add])


def lifeline(pcn, bal, targets, pool, c, rng):
    """Each target opens one dual-funded channel of capacity c to a partner drawn
    uniformly from `pool`, excluding itself and its current neighbours."""
    pool = np.asarray(pool, dtype=np.int64)
    existing = pcn.adjacency_set()
    us, vs = [], []
    for v in targets:
        for _ in range(50):
            h = int(pool[rng.integers(0, pool.shape[0])])
            if h == v:
                continue
            key = (min(v, h), max(v, h))
            if key in existing:
                continue
            existing.add(key)
            us.append(int(v))
            vs.append(h)
            break
    caps = np.full(len(us), c, dtype=np.int64)
    new = pcn.with_channels(us, vs, caps)
    newbal = _new_channel_bal(bal, caps)
    chans = np.arange(pcn.m, pcn.m + len(us), dtype=np.int64)
    return new, newbal, dict(channels=chans, partners=np.array(vs, dtype=np.int64),
                             initiators=np.array(us, dtype=np.int64))


def splice_in(pcn, bal, targets, c):
    """C1, capital only: each target adds c to its largest existing channel,
    c/2 on each side.  Topology is unchanged."""
    newbal = bal.copy()
    cap = bal[0::2] + bal[1::2]
    half = c // 2
    for v in targets:
        arcs = pcn.out_arcs[pcn.indptr[v]:pcn.indptr[v + 1]]
        k = arcs >> 1
        best = arcs[np.argmax(cap[k])]
        newbal[best] += half              # v's side
        newbal[best ^ 1] += c - half      # counterparty's side
    return pcn, newbal, dict(channels=np.zeros(0, dtype=np.int64))


def random_pairs(pcn, bal, n, c, rng):
    """C2: n channels of capacity c between uniformly random non-adjacent pairs."""
    existing = pcn.adjacency_set()
    us, vs = [], []
    while len(us) < n:
        u = int(rng.integers(0, pcn.n))
        v = int(rng.integers(0, pcn.n))
        if u == v:
            continue
        key = (min(u, v), max(u, v))
        if key in existing:
            continue
        existing.add(key)
        us.append(u)
        vs.append(v)
    caps = np.full(n, c, dtype=np.int64)
    new = pcn.with_channels(us, vs, caps)
    chans = np.arange(pcn.m, pcn.m + n, dtype=np.int64)
    return new, _new_channel_bal(bal, caps), dict(channels=chans, partners=np.array(vs, dtype=np.int64),
                                                  initiators=np.array(us, dtype=np.int64))


def partner_pool(scores, rule, n_nodes, top=100):
    if rule == "random":
        return np.arange(n_nodes, dtype=np.int64)
    return np.argsort(-scores[rule])[:top].astype(np.int64)


def lifeline_triangle(pcn, bal, targets, score, c):
    """Triangle-closing partner rule adapted from ProfitPilot (Camilo et al., TNSM
    2024): each target connects to the node two hops away (a neighbour of one of
    its current neighbours, not already adjacent) with the largest
    score = 0.5 * (normalized betweenness + normalized closeness).  ProfitPilot
    re-evaluates the joining node's own centrality for every candidate; ranking
    candidates by their own centrality is the adaptation that scales to the full
    snapshot.  Targets with no two-hop candidate get no channel."""
    existing = pcn.adjacency_set()
    us, vs = [], []
    skipped = 0
    for v in targets:
        v = int(v)
        nb = pcn.neighbours(v)
        nbset = set(nb.tolist())
        best, best_s = -1, -1.0
        for u in nb:
            for h in pcn.neighbours(int(u)):
                h = int(h)
                if h == v or h in nbset:
                    continue
                if score[h] > best_s:
                    key = (min(v, h), max(v, h))
                    if key in existing:
                        continue
                    best, best_s = h, score[h]
        if best < 0:
            skipped += 1
            continue
        existing.add((min(v, best), max(v, best)))
        us.append(v)
        vs.append(best)
    caps = np.full(len(us), c, dtype=np.int64)
    new = pcn.with_channels(us, vs, caps)
    chans = np.arange(pcn.m, pcn.m + len(us), dtype=np.int64)
    return new, _new_channel_bal(bal, caps), dict(channels=chans, partners=np.array(vs, dtype=np.int64),
                                                  initiators=np.array(us, dtype=np.int64), skipped=skipped)


def target_pairs(pcn, bal, pool, n, c, rng):
    """T2 (pairs of targets): n channels of capacity c, each between two nodes of `pool` (the first 2n targets),
    paired by a uniformly random perfect matching of the pool; a pair that already shares a channel swaps its
    second node with another pair's, and is dropped if 20 swaps do not separate it. Requires len(pool) >= 2n."""
    pool = np.asarray(pool, dtype=np.int64)[:2 * n]
    perm = rng.permutation(pool)
    a, b = perm[0::2].copy(), perm[1::2].copy()
    existing = pcn.adjacency_set()
    keep = np.ones(len(a), dtype=bool)
    for i in range(len(a)):
        for _ in range(20):
            if (min(a[i], b[i]), max(a[i], b[i])) not in existing:
                break
            j = int(rng.integers(0, len(a)))
            if j == i:
                continue
            if (min(a[j], b[i]), max(a[j], b[i])) in existing:
                continue
            b[i], b[j] = b[j], b[i]
        else:
            keep[i] = (min(a[i], b[i]), max(a[i], b[i])) not in existing
    # a swap can make an earlier pair adjacent again: drop any pair that still shares a channel
    for i in range(len(a)):
        if (min(a[i], b[i]), max(a[i], b[i])) in existing:
            keep[i] = False
    us, vs = a[keep], b[keep]
    caps = np.full(len(us), c, dtype=np.int64)
    new = pcn.with_channels(us, vs, caps)
    newbal = _new_channel_bal(bal, caps)
    chans = np.arange(pcn.m, pcn.m + len(us), dtype=np.int64)
    return new, newbal, dict(channels=chans, partners=vs.astype(np.int64), initiators=us.astype(np.int64))
