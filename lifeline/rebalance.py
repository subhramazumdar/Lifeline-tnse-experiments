"""Balance initialization and capacity-preserving rebalancing.

revive_lp  -- Revive-style cyclic rebalancing [Khalil & Gervais, CCS'17]: every
              node wants its channels back at 50/50.  An arc whose balance exceeds
              half the capacity may send up to the excess.  We maximize the total
              circulated amount subject to flow conservation at every node, so every
              node's total balance and every channel's capacity are unchanged and
              the flow decomposes into directed cycles of length >= 3.
              The LP is a network-flow LP (totally unimodular), so HiGHS returns an
              integral vertex; we round it.
              Fixes vs. the previous actual_revive.py: (i) the per-arc bound is the
              excess itself (the previous bound min(deficit, balance) made fully
              depleted channels unrebalanceable); (ii) the LP is sparse and solved
              on the whole graph at once (the previous dense matrix forced the graph
              into node chunks, which cut cycles).
ideal_5050 -- every channel reset to 50/50: no protocol can do this; it bounds how
              much balance alone matters.
"""
import numpy as np
import scipy.sparse as sp
from scipy.optimize import linprog

SKEW_SPLITS = np.array([[0.5, 0.5], [0.75, 0.25], [0.25, 0.75], [1.0, 0.0], [0.0, 1.0]])


def skew_balances(pcn, rng, splits=SKEW_SPLITS, prior="profiles"):
    """Per channel, draw a split.  prior="profiles": uniformly from `splits`
    (the set used by the previous code); prior="uniform": b_uv ~ U[0, cap]."""
    cap = pcn.cap
    bal = np.empty(2 * pcn.m, dtype=np.int64)
    if prior == "profiles":
        idx = rng.integers(0, len(splits), size=pcn.m)
        b_uv = np.floor(cap * splits[idx, 0]).astype(np.int64)
    elif prior == "uniform":
        b_uv = np.floor(cap * rng.random(pcn.m)).astype(np.int64)
    else:
        raise ValueError(prior)
    bal[0::2] = b_uv
    bal[1::2] = cap - b_uv
    return bal


def ideal_5050(pcn, bal):
    cap = bal[0::2] + bal[1::2]
    out = np.empty_like(bal)
    out[0::2] = cap // 2
    out[1::2] = cap - cap // 2
    return out


def revive_lp(pcn, bal, return_flow=False):
    cap = bal[0::2] + bal[1::2]
    half = cap // 2
    exc_fwd = bal[0::2] - half            # >0: arc 2k has excess
    exc_bwd = bal[1::2] - (cap - half)    # >0: arc 2k+1 has excess
    ks_f = np.nonzero(exc_fwd > 0)[0]
    ks_b = np.nonzero(exc_bwd > 0)[0]
    arcs = np.concatenate([2 * ks_f, 2 * ks_b + 1]).astype(np.int64)
    ub = np.concatenate([exc_fwd[ks_f], exc_bwd[ks_b]]).astype(np.float64)
    new = bal.copy()
    if arcs.size == 0:
        return (new, np.zeros(0), arcs) if return_flow else new
    tail = pcn.tail[arcs]
    head = pcn.head[arcs]
    nv = arcs.size
    cols = np.arange(nv)
    A = sp.csr_matrix((np.concatenate([np.ones(nv), -np.ones(nv)]),
                       (np.concatenate([tail, head]), np.concatenate([cols, cols]))),
                      shape=(pcn.n, nv))
    res = linprog(-np.ones(nv), A_eq=A, b_eq=np.zeros(pcn.n),
                  bounds=np.column_stack([np.zeros(nv), ub]), method="highs")
    if not res.success:
        raise RuntimeError("Revive LP failed: " + res.message)
    x = np.rint(res.x).astype(np.int64)
    x = np.minimum(np.maximum(x, 0), ub.astype(np.int64))
    np.subtract.at(new, arcs, x)
    np.add.at(new, arcs ^ 1, x)
    # rounding of an integral vertex should keep conservation exact; verify
    node_tot_before = np.bincount(pcn.tail, weights=bal, minlength=pcn.n)
    node_tot_after = np.bincount(pcn.tail, weights=new, minlength=pcn.n)
    if not np.allclose(node_tot_before, node_tot_after):
        raise RuntimeError("Revive LP rounding broke conservation")
    return (new, x, arcs) if return_flow else new
