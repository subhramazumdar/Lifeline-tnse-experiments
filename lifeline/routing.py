"""Stateful source routing, compiled with numba.

Each payment (s, t, amount) is routed along the cheapest path (sum of forwarding
fees in msat, fee = base + amount * rate / 1e6, the same cost the previous code
used) over arcs whose balance is at least the amount.  Payments are not split.
A successful payment moves `amount` along every hop; payments are processed in
order, so balances evolve over the workload. With max_parts > 1 a payment that
finds no path is split on failure into at most max_parts parts (multi-path payment).

For every payment we record the outcome:
    0 = success
    1 = access shortfall at the sender: no outgoing arc with balance >= amount
    3 = access shortfall at the receiver: no incoming arc with balance >= amount
        (1 and 3 together are the access shortfalls of Definition 5)
    2 = transit shortfall: both endpoints have access liquidity but no path exists
For "marked" channels (the Lifeline channels) we also count how often they
carry a payment, split into endpoint use (the marked arc starts at the sender
or ends at the receiver) and transit use, and the routing fees (msat) that the
channel's partner earns on payments that use the channel.
"""
import numpy as np
from numba import njit


@njit(cache=True)
def _heap_push(hk, hv, size, key, val):
    i = size
    hk[i] = key
    hv[i] = val
    while i > 0:
        p = (i - 1) >> 1
        if hk[p] <= hk[i]:
            break
        hk[p], hk[i] = hk[i], hk[p]
        hv[p], hv[i] = hv[i], hv[p]
        i = p
    return size + 1


@njit(cache=True)
def _heap_pop(hk, hv, size):
    k0 = hk[0]
    v0 = hv[0]
    size -= 1
    if size > 0:
        hk[0] = hk[size]
        hv[0] = hv[size]
        i = 0
        while True:
            l = 2 * i + 1
            if l >= size:
                break
            r = l + 1
            c = l
            if r < size and hk[r] < hk[l]:
                c = r
            if hk[i] <= hk[c]:
                break
            hk[i], hk[c] = hk[c], hk[i]
            hv[i], hv[c] = hv[c], hv[i]
            i = c
    return k0, v0, size


@njit(cache=True)
def _dijkstra(indptr, out_arcs, head, base, rate, bal, s, t, x, dist, stamp, done, prev, hk, hv, tag):
    """Cheapest path from s to t over arcs with balance >= x; fills prev; returns True if t is reached."""
    size = 0
    dist[s] = 0.0
    stamp[s] = tag
    prev[s] = -1
    size = _heap_push(hk, hv, size, 0.0, s)
    while size > 0:
        d, u, size = _heap_pop(hk, hv, size)
        if done[u] == tag:
            continue
        if d > dist[u]:
            continue
        done[u] = tag
        if u == t:
            return True
        for j in range(indptr[u], indptr[u + 1]):
            a = out_arcs[j]
            if bal[a] < x:
                continue
            w = head[a]
            if done[w] == tag:
                continue
            nd = d + base[a] + x * 1000.0 * rate[a] / 1e6
            if stamp[w] != tag or nd < dist[w]:
                stamp[w] = tag
                dist[w] = nd
                prev[w] = a
                size = _heap_push(hk, hv, size, nd, w)
    return False


@njit(cache=True)
def run_payments(indptr, out_arcs, head, base, rate, bal,
                 src, dst, amt, mark, partner,
                 outcome, hops, use_end, use_transit, revenue, max_parts, min_part):
    """Route payments in order, updating `bal` in place.

    mark[k]   : index of channel k in the marked list, or -1
    partner[i]: partner node of marked channel i (fee revenue is credited to it)
    max_parts : 1 = single-path payments (the main runs). Otherwise a payment that finds no path is split in
                two halves, recursively, until every part is routed, the payment has max_parts parts, or a part
                would fall below min_part; parts are routed one after another on the balances left by the
                earlier parts, and if any part fails, every routed part is rolled back (atomic payment).
    """
    n = indptr.shape[0] - 1
    dist = np.empty(n, dtype=np.float64)
    stamp = np.full(n, -1, dtype=np.int64)       # dist valid for this search
    done = np.full(n, -1, dtype=np.int64)        # finalized for this search
    prev = np.empty(n, dtype=np.int64)
    cap_heap = head.shape[0] + n + 1
    hk = np.empty(cap_heap, dtype=np.float64)
    hv = np.empty(cap_heap, dtype=np.int64)
    mp = max(1, max_parts)
    app_arcs = np.empty(mp * n, dtype=np.int64)   # arcs of the routed parts, part after part
    app_len = np.empty(mp, dtype=np.int64)
    app_amt = np.empty(mp, dtype=np.int64)
    stack = np.empty(2 * mp + 2, dtype=np.int64)
    tag = -1

    for p in range(src.shape[0]):
        s = src[p]
        t = dst[p]
        a_amt = amt[p]
        # ---- access check (also a fast exit): one arc must carry the amount, or with splitting all arcs together
        ok_s = False
        tot = 0
        for j in range(indptr[s], indptr[s + 1]):
            b = bal[out_arcs[j]]
            tot += b
            if b >= a_amt:
                ok_s = True
                break
        if mp > 1 and tot >= a_amt:
            ok_s = True
        ok_t = False
        tot = 0
        for j in range(indptr[t], indptr[t + 1]):
            b = bal[out_arcs[j] ^ 1]              # arc into t
            tot += b
            if b >= a_amt:
                ok_t = True
                break
        if mp > 1 and tot >= a_amt:
            ok_t = True
        if not ok_s:                 # sender lacks outbound liquidity
            outcome[p] = 1
            hops[p] = 0
            continue
        if not ok_t:                 # receiver lacks inbound liquidity
            outcome[p] = 3
            hops[p] = 0
            continue
        # ---- route the payment, splitting it on failure if allowed
        stack[0] = a_amt
        nst = 1
        nparts = 1
        napp = 0
        pos = 0
        ok = True
        while nst > 0:
            nst -= 1
            x = stack[nst]
            tag += 1
            if _dijkstra(indptr, out_arcs, head, base, rate, bal, s, t, x, dist, stamp, done, prev, hk, hv, tag):
                L = 0
                v = t
                while v != s:
                    a = prev[v]
                    app_arcs[pos + L] = a
                    L += 1
                    v = head[a ^ 1]
                for i in range(L):
                    a = app_arcs[pos + i]
                    bal[a] -= x
                    bal[a ^ 1] += x
                app_len[napp] = L
                app_amt[napp] = x
                napp += 1
                pos += L
            elif nparts < mp and x >= 2 * min_part:
                x1 = x // 2
                stack[nst] = x - x1
                stack[nst + 1] = x1
                nst += 2
                nparts += 1
            else:
                ok = False
                break
        if not ok:
            pos = 0
            for k in range(napp):                 # roll back the parts already routed
                for i in range(app_len[k]):
                    a = app_arcs[pos + i]
                    bal[a] += app_amt[k]
                    bal[a ^ 1] -= app_amt[k]
                pos += app_len[k]
            outcome[p] = 2
            hops[p] = 0
            continue
        outcome[p] = 0
        Lmax = 0
        for k in range(napp):
            if app_len[k] > Lmax:
                Lmax = app_len[k]
        hops[p] = Lmax
        # ---- marked-channel accounting (each path is stored from t back to s)
        pos = 0
        for k in range(napp):
            L = app_len[k]
            x = app_amt[k]
            for i in range(L):
                a = app_arcs[pos + i]
                km = mark[a >> 1]
                if km < 0:
                    continue
                tl = head[a ^ 1]
                hd = head[a]
                if tl == s or hd == t:
                    use_end[km] += 1
                else:
                    use_transit[km] += 1
                h = partner[km]
                if h != s:
                    for i2 in range(L):
                        a2 = app_arcs[pos + i2]
                        if head[a2 ^ 1] == h:   # partner forwards on arc a2
                            revenue[km] += base[a2] + x * 1000.0 * rate[a2] / 1e6
                            break
            pos += L


def evaluate(pcn, bal, src, dst, amt, marked_channels=None, partners=None, max_parts=1, min_part=10_000):
    """Run a workload on a copy of `bal`. Returns dict of per-payment arrays and
    per-marked-channel counters; `bal_after` is the final balance vector.
    max_parts > 1 lets a payment that finds no path split on failure (see run_payments)."""
    b = bal.copy()
    p = src.shape[0]
    outcome = np.empty(p, dtype=np.int8)
    hops = np.empty(p, dtype=np.int32)
    mark = np.full(pcn.m, -1, dtype=np.int64)
    if marked_channels is None or len(marked_channels) == 0:
        nm = 1
        partner = np.zeros(1, dtype=np.int64)
    else:
        nm = len(marked_channels)
        mark[np.asarray(marked_channels, dtype=np.int64)] = np.arange(nm)
        partner = np.asarray(partners, dtype=np.int64)
    use_end = np.zeros(nm, dtype=np.int64)
    use_transit = np.zeros(nm, dtype=np.int64)
    revenue = np.zeros(nm, dtype=np.float64)
    run_payments(pcn.indptr, pcn.out_arcs, pcn.head, pcn.base, pcn.rate, b,
                 src, dst, amt, mark, partner, outcome, hops, use_end, use_transit, revenue,
                 int(max_parts), int(min_part))
    return dict(outcome=outcome, hops=hops, use_end=use_end, use_transit=use_transit,
                revenue_msat=revenue, bal_after=b)


@njit(cache=True)
def _widest(indptr, out_arcs, head, bal, s):
    """Max-bottleneck (widest path) values from s to every node over positive
    balances; W[s] = huge, unreachable = 0."""
    n = indptr.shape[0] - 1
    W = np.zeros(n, dtype=np.int64)
    done = np.zeros(n, dtype=np.bool_)
    hk = np.empty(out_arcs.shape[0] + n + 1, dtype=np.float64)
    hv = np.empty(out_arcs.shape[0] + n + 1, dtype=np.int64)
    W[s] = 1 << 60
    size = _heap_push(hk, hv, 0, -float(W[s]), s)
    while size > 0:
        k, u, size = _heap_pop(hk, hv, size)
        if done[u]:
            continue
        done[u] = True
        wu = W[u]
        for j in range(indptr[u], indptr[u + 1]):
            a = out_arcs[j]
            b = bal[a]
            if b <= 0:
                continue
            w = head[a]
            if done[w]:
                continue
            cand = wu if wu < b else b
            if cand > W[w]:
                W[w] = cand
                size = _heap_push(hk, hv, size, -float(cand), w)
    return W


def widest_from(pcn, bal, s):
    return _widest(pcn.indptr, pcn.out_arcs, pcn.head, bal, int(s))
