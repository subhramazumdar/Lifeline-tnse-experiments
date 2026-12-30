"""Correctness checks: run with `python -m pytest tests -q` from the repo root."""
import networkx as nx
import numpy as np

from lifeline.arms import lifeline, random_pairs, splice_in
from lifeline.graph import PCN
from lifeline.rebalance import ideal_5050, revive_lp, skew_balances
from lifeline.routing import evaluate


def random_pcn(n=60, m=180, seed=1):
    rng = np.random.default_rng(seed)
    pairs = set()
    while len(pairs) < m:
        a, b = rng.integers(0, n, 2)
        if a != b:
            pairs.add((min(a, b), max(a, b)))
    pairs = sorted(pairs)
    cu = np.array([p[0] for p in pairs], dtype=np.int64)
    cv = np.array([p[1] for p in pairs], dtype=np.int64)
    cap = rng.integers(10_000, 200_000, size=m).astype(np.int64)
    base = rng.integers(0, 2000, size=2 * m).astype(np.int64)
    rate = rng.integers(0, 500, size=2 * m).astype(np.int64)
    return PCN([str(i) for i in range(n)], cu, cv, cap, base, rate)


def nx_route(pcn, bal, s, t, a):
    G = nx.DiGraph()
    for arc in range(2 * pcn.m):
        if bal[arc] >= a:
            w = pcn.base[arc] + a * 1000.0 * pcn.rate[arc] / 1e6
            G.add_edge(int(pcn.tail[arc]), int(pcn.head[arc]), weight=w)
    if s not in G or t not in G:
        return None
    try:
        return nx.dijkstra_path_length(G, s, t)
    except nx.NetworkXNoPath:
        return None


def test_routing_matches_networkx():
    pcn = random_pcn()
    rng = np.random.default_rng(0)
    bal = skew_balances(pcn, rng)
    for _ in range(200):
        s, t = rng.choice(pcn.n, 2, replace=False)
        a = int(rng.integers(1_000, 80_000))
        res = evaluate(pcn, bal, np.array([s]), np.array([t]), np.array([a]))
        ref = nx_route(pcn, bal, int(s), int(t), a)
        assert (res["outcome"][0] == 0) == (ref is not None)


def test_payment_conserves_capacity_and_moves_amount():
    pcn = random_pcn()
    rng = np.random.default_rng(1)
    bal = skew_balances(pcn, rng)
    src = rng.integers(0, pcn.n, 500)
    dst = (src + 1 + rng.integers(0, pcn.n - 1, 500)) % pcn.n
    amt = rng.integers(1_000, 30_000, 500)
    res = evaluate(pcn, bal, src, dst, amt)
    after = res["bal_after"]
    assert np.array_equal(after[0::2] + after[1::2], bal[0::2] + bal[1::2])
    assert (after >= 0).all()
    tot0 = np.bincount(pcn.tail, weights=bal, minlength=pcn.n)
    tot1 = np.bincount(pcn.tail, weights=after, minlength=pcn.n)
    ok = res["outcome"] == 0
    expect = tot0 - np.bincount(src[ok], weights=amt[ok], minlength=pcn.n) \
        + np.bincount(dst[ok], weights=amt[ok], minlength=pcn.n)
    assert np.allclose(tot1, expect)


def test_access_classification():
    pcn = random_pcn()
    bal = np.zeros(2 * pcn.m, dtype=np.int64)      # everyone depleted
    res = evaluate(pcn, bal, np.array([0]), np.array([1]), np.array([5]))
    assert res["outcome"][0] == 1


def test_revive_preserves_totals_and_capacity_and_helps_balance():
    pcn = random_pcn()
    bal = skew_balances(pcn, np.random.default_rng(2))
    new = revive_lp(pcn, bal)
    assert np.array_equal(new[0::2] + new[1::2], bal[0::2] + bal[1::2])
    t0 = np.bincount(pcn.tail, weights=bal, minlength=pcn.n)
    t1 = np.bincount(pcn.tail, weights=new, minlength=pcn.n)
    assert np.allclose(t0, t1)
    cap = bal[0::2] + bal[1::2]
    imb0 = np.abs(bal[0::2] - cap / 2).sum()
    imb1 = np.abs(new[0::2] - cap / 2).sum()
    assert imb1 < imb0
    # fully depleted channels must be eligible (bug in the previous code)
    assert (new >= 0).all()


def test_ideal_is_5050():
    pcn = random_pcn()
    bal = skew_balances(pcn, np.random.default_rng(3))
    new = ideal_5050(pcn, bal)
    assert np.all(np.abs(new[0::2] - new[1::2]) <= 1)


def test_arms_add_same_capital():
    pcn = random_pcn()
    rng = np.random.default_rng(4)
    bal = skew_balances(pcn, rng)
    targets = np.arange(10)
    c = 50_000
    g1, b1, _ = lifeline(pcn, bal, targets, np.arange(pcn.n), c, rng)
    g2, b2, _ = splice_in(pcn, bal, targets, c)
    g3, b3, _ = random_pairs(pcn, bal, 10, c, rng)
    for b in (b1, b2, b3):
        assert b.sum() - bal.sum() == 10 * c
    assert g2.m == pcn.m                          # C1 keeps topology
    assert g1.m == pcn.m + 10 and g3.m == pcn.m + 10
