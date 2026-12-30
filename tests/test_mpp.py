"""Split (multi-path) payments: run with `python -m pytest tests -q` from the repo root."""
import numpy as np

from lifeline.graph import PCN
from lifeline.routing import evaluate
from test_core import random_pcn


def two_path_pcn():
    """s=0 reaches t=3 over two disjoint paths 0-1-3 and 0-2-3, each able to carry 60k towards t."""
    cu = np.array([0, 1, 0, 2], dtype=np.int64)
    cv = np.array([1, 3, 2, 3], dtype=np.int64)
    cap = np.full(4, 100_000, dtype=np.int64)
    base = np.zeros(8, dtype=np.int64)
    rate = np.zeros(8, dtype=np.int64)
    pcn = PCN([str(i) for i in range(4)], cu, cv, cap, base, rate)
    bal = np.empty(8, dtype=np.int64)
    bal[0::2] = 60_000          # arc 2k: cu -> cv
    bal[1::2] = 40_000
    return pcn, bal


def test_split_succeeds_where_single_path_fails():
    pcn, bal = two_path_pcn()
    one = np.array([0]), np.array([3]), np.array([100_000])
    r1 = evaluate(pcn, bal, *one)
    r2 = evaluate(pcn, bal, *one, max_parts=16, min_part=10_000)
    assert r1["outcome"][0] != 0
    assert r2["outcome"][0] == 0
    moved = bal - r2["bal_after"]
    assert moved[0::2].sum() == 2 * 100_000      # 100k leaves s and 100k enters t, over two hops each
    assert (r2["bal_after"] >= 0).all()
    assert (r2["bal_after"][0::2] + r2["bal_after"][1::2] == pcn.cap).all()


def test_failed_split_is_rolled_back():
    pcn, bal = two_path_pcn()
    bal[4], bal[5] = 30_000, 70_000      # path 0-2-3 can now carry only 30k: the sender holds 90k in all
    r = evaluate(pcn, bal, np.array([0]), np.array([3]), np.array([85_000]), max_parts=16, min_part=10_000)
    assert r["outcome"][0] == 2
    assert np.array_equal(r["bal_after"], bal)


def test_single_part_equals_default_and_split_never_loses_capacity():
    pcn = random_pcn(seed=3)
    rng = np.random.default_rng(5)
    bal = np.empty(2 * pcn.m, dtype=np.int64)
    share = rng.random(pcn.m)
    bal[0::2] = (pcn.cap * share).astype(np.int64)
    bal[1::2] = pcn.cap - bal[0::2]
    src = rng.integers(0, pcn.n, 400)
    dst = (src + 1 + rng.integers(0, pcn.n - 1, 400)) % pcn.n
    amt = rng.integers(1_000, 150_000, 400)
    a = evaluate(pcn, bal, src, dst, amt)
    b = evaluate(pcn, bal, src, dst, amt, max_parts=1)
    assert np.array_equal(a["outcome"], b["outcome"]) and np.array_equal(a["bal_after"], b["bal_after"])
    c = evaluate(pcn, bal, src, dst, amt, max_parts=16, min_part=1_000)
    assert (c["bal_after"][0::2] + c["bal_after"][1::2] == pcn.cap).all()
    assert (c["bal_after"] >= 0).all()


def test_target_pairs_matches_each_target_once():
    from lifeline.arms import target_pairs
    pcn = random_pcn(n=80, m=160, seed=4)
    bal = np.zeros(2 * pcn.m, dtype=np.int64)
    order = np.random.default_rng(1).permutation(pcn.n)
    g, b, info = target_pairs(pcn, bal, order, 30, 100_000, np.random.default_rng(2))
    ends = np.concatenate([info["initiators"], info["partners"]])
    assert len(np.unique(ends)) == len(ends)                 # each target in at most one new channel
    assert set(ends.tolist()) <= set(order[:60].tolist())     # only the first 2n targets
    assert len(info["initiators"]) >= 28                      # few pairs dropped
    adj = pcn.adjacency_set()
    assert all((min(u, v), max(u, v)) not in adj for u, v in zip(info["initiators"], info["partners"]))
