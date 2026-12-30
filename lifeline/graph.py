"""Payment channel network representation.

A PCN is stored as undirected channels k = 0..M-1 between nodes cu[k] < cv[k],
expanded into directed arcs 2k (cu -> cv) and 2k+1 (cv -> cu).  The reverse of
arc a is a ^ 1.  Balances are kept outside the topology, in an int64 array
`bal` of length 2M (satoshis): bal[2k] is what cu[k] can send to cv[k].

Parallel channels between the same pair of nodes are MERGED by default: the
merged channel's capacity is the sum of the parallel capacities, and each
direction takes the fee policy of the largest parallel channel.  (The previous
code used networkx.DiGraph.add_edge, which silently kept only the last
parallel channel.)  merge="last" reproduces that legacy behaviour.
"""
from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass, field

import numpy as np

DEFAULT_BASE_MSAT = 1000  # same default the previous code used for missing policies
DEFAULT_RATE_PPM = 1


def _policy(p):
    if not p:
        return DEFAULT_BASE_MSAT, DEFAULT_RATE_PPM
    return int(p.get("fee_base_msat", DEFAULT_BASE_MSAT)), int(p.get("fee_rate_milli_msat", DEFAULT_RATE_PPM))


@dataclass
class PCN:
    pubkeys: list
    cu: np.ndarray          # int64[M]
    cv: np.ndarray          # int64[M]
    cap: np.ndarray         # int64[M] channel capacity (sat)
    base: np.ndarray        # int64[2M] base fee (msat) of each arc's forwarding node
    rate: np.ndarray        # int64[2M] proportional fee (ppm)
    info: dict = field(default_factory=dict)

    def __post_init__(self):
        self.n = len(self.pubkeys)
        self.m = len(self.cu)
        self._build_csr()

    # ------------------------------------------------------------------ CSR
    def _build_csr(self):
        m = self.m
        tail = np.empty(2 * m, dtype=np.int64)
        head = np.empty(2 * m, dtype=np.int64)
        tail[0::2], head[0::2] = self.cu, self.cv
        tail[1::2], head[1::2] = self.cv, self.cu
        order = np.argsort(tail, kind="stable").astype(np.int64)
        counts = np.bincount(tail, minlength=self.n)
        indptr = np.zeros(self.n + 1, dtype=np.int64)
        np.cumsum(counts, out=indptr[1:])
        self.tail, self.head = tail, head
        self.indptr, self.out_arcs = indptr, order
        self.degree = counts.astype(np.int64)  # number of (merged) channels = distinct neighbours

    # ------------------------------------------------------------ queries
    def neighbours(self, v):
        arcs = self.out_arcs[self.indptr[v]:self.indptr[v + 1]]
        return self.head[arcs]

    def adjacency_set(self):
        a = np.minimum(self.cu, self.cv)
        b = np.maximum(self.cu, self.cv)
        return set(zip(a.tolist(), b.tolist()))

    # ------------------------------------------------------- augmentation
    def with_channels(self, u, v, cap, base_msat=DEFAULT_BASE_MSAT, rate_ppm=DEFAULT_RATE_PPM):
        """Return a new PCN with extra channels (u[i], v[i], cap[i]) appended.
        New channel k_new = m + i, arcs 2*k_new and 2*k_new+1."""
        u = np.asarray(u, dtype=np.int64)
        v = np.asarray(v, dtype=np.int64)
        cap = np.asarray(cap, dtype=np.int64)
        k = len(u)
        base = np.empty(2 * k, dtype=np.int64)
        rate = np.empty(2 * k, dtype=np.int64)
        base[:] = base_msat
        rate[:] = rate_ppm
        return PCN(self.pubkeys,
                   np.concatenate([self.cu, u]), np.concatenate([self.cv, v]),
                   np.concatenate([self.cap, cap]),
                   np.concatenate([self.base, base]), np.concatenate([self.rate, rate]),
                   dict(self.info))


def load_snapshot(path, merge="sum", require_policy=False):
    """Load an LND `describegraph` JSON (optionally inside a .zip).

    require_policy=True drops channels for which neither endpoint has announced a
    routing policy (no channel_update seen). LND does not route over such channels,
    and snapshot sources built from channel_update messages (e.g. the Bitcoin Data
    Labs daily tables) do not contain them, so this is the common cleaning rule
    for the multi-snapshot study."""
    if str(path).endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            name = [n for n in z.namelist() if n.endswith(".json")][0]
            data = json.load(io.TextIOWrapper(z.open(name), encoding="utf-8", errors="replace"))
    else:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            data = json.load(f)

    idx = {}
    pubkeys = []

    def nid(pk):
        i = idx.get(pk)
        if i is None:
            i = idx[pk] = len(pubkeys)
            pubkeys.append(pk)
        return i

    merged = {}   # (a, b) with a < b -> [cap_sum, maxcap, base_ab, rate_ab, base_ba, rate_ba]
    raw = 0
    raw_cap = 0
    for e in data["edges"]:
        p1, p2 = e["node1_pub"], e["node2_pub"]
        if p1 == p2:
            continue
        cap = int(e["capacity"])
        if cap <= 0:
            continue
        if require_policy and not e.get("node1_policy") and not e.get("node2_policy"):
            continue
        raw += 1
        raw_cap += cap
        a, b = nid(p1), nid(p2)
        b1, r1 = _policy(e.get("node1_policy"))   # policy of node1 = fee for node1 -> node2
        b2, r2 = _policy(e.get("node2_policy"))
        if a > b:
            a, b = b, a
            b1, r1, b2, r2 = b2, r2, b1, r1
        key = (a, b)
        cur = merged.get(key)
        if cur is None:
            merged[key] = [cap, cap, b1, r1, b2, r2]
        elif merge == "sum":
            cur[0] += cap
            if cap > cur[1]:
                cur[1:] = [cap, b1, r1, b2, r2]
        elif merge == "last":
            merged[key] = [cap, cap, b1, r1, b2, r2]
        else:
            raise ValueError(merge)

    keys = list(merged.keys())
    vals = np.array([merged[k] for k in keys], dtype=np.int64)
    cu = np.array([k[0] for k in keys], dtype=np.int64)
    cv = np.array([k[1] for k in keys], dtype=np.int64)
    base = np.empty(2 * len(keys), dtype=np.int64)
    rate = np.empty(2 * len(keys), dtype=np.int64)
    base[0::2], rate[0::2] = vals[:, 2], vals[:, 3]
    base[1::2], rate[1::2] = vals[:, 4], vals[:, 5]
    info = dict(source=str(path), raw_channels=raw, raw_capacity_sat=raw_cap,
                merged_channels=len(keys), merge=merge, require_policy=require_policy)
    return PCN(pubkeys, cu, cv, vals[:, 0].copy(), base, rate, info)


def snapshot_stats(pcn: PCN):
    return dict(nodes=pcn.n, channels=pcn.m,
                raw_channels=pcn.info.get("raw_channels"),
                capacity_btc=float(pcn.cap.sum()) / 1e8,
                degree1_nodes=int((pcn.degree == 1).sum()),
                degree1_share=float((pcn.degree == 1).mean()))
