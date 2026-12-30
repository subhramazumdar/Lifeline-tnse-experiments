"""Partner-selection scores on the undirected channel graph (public gossip data)."""
import numpy as np
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import eigsh
from numba import njit


def adjacency(pcn):
    n = pcn.n
    a = sp.csr_matrix((np.ones(2 * pcn.m), (np.concatenate([pcn.cu, pcn.cv]),
                                             np.concatenate([pcn.cv, pcn.cu]))), shape=(n, n))
    a.data[:] = 1.0
    return a


def eigenvector(pcn):
    A = adjacency(pcn)
    vals, vecs = eigsh(A, k=1, which="LA")
    x = np.abs(vecs[:, 0])
    return x / np.linalg.norm(x)


@njit(cache=True)
def _brandes_sampled(indptr, nbr, sources):
    n = indptr.shape[0] - 1
    bc = np.zeros(n)
    sigma = np.zeros(n)
    dist = np.full(n, -1, dtype=np.int64)
    delta = np.zeros(n)
    order = np.empty(n, dtype=np.int64)
    queue = np.empty(n, dtype=np.int64)
    for s in sources:
        sigma[:] = 0.0
        dist[:] = -1
        delta[:] = 0.0
        sigma[s] = 1.0
        dist[s] = 0
        qh = 0
        qt = 0
        queue[qt] = s
        qt += 1
        cnt = 0
        while qh < qt:
            v = queue[qh]
            qh += 1
            order[cnt] = v
            cnt += 1
            for j in range(indptr[v], indptr[v + 1]):
                w = nbr[j]
                if dist[w] < 0:
                    dist[w] = dist[v] + 1
                    queue[qt] = w
                    qt += 1
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]
        for i in range(cnt - 1, -1, -1):
            w = order[i]
            for j in range(indptr[w], indptr[w + 1]):
                v = nbr[j]
                if dist[v] == dist[w] - 1:
                    delta[v] += sigma[v] / sigma[w] * (1.0 + delta[w])
            if w != s:
                bc[w] += delta[w]
    return bc


def betweenness(pcn, k=1000, seed=0):
    """Unweighted betweenness estimated from k sampled sources (Brandes)."""
    rng = np.random.default_rng(seed)
    k = min(k, pcn.n)
    sources = rng.choice(pcn.n, size=k, replace=False).astype(np.int64)
    nbr = pcn.head[pcn.out_arcs]
    return _brandes_sampled(pcn.indptr, nbr, sources) * (pcn.n / k)


def cycle_gain(pcn, candidates=300):
    """|R| of Proposition 5 for the top-`candidates` nodes by degree: the number of
    neighbours of h that stay in the largest component of G - h.  For any initiator
    in that component (almost all nodes) this equals |R|(v_s, h).  Other nodes get 0."""
    A = adjacency(pcn).tocsr()
    score = np.zeros(pcn.n)
    cand = np.argsort(-pcn.degree)[:candidates]
    for h in cand:
        keep = np.ones(pcn.n, dtype=bool)
        keep[h] = False
        sub = A[keep][:, keep]
        _, lab = connected_components(sub, directed=False)
        big = np.bincount(lab).argmax()
        lab_full = np.full(pcn.n, -1)
        lab_full[keep] = lab
        nb = pcn.neighbours(h)
        score[h] = float((lab_full[nb] == big).sum())
    return score


def all_scores(pcn, betweenness_k=1000, seed=0):
    return dict(eigenvector=eigenvector(pcn), degree=pcn.degree.astype(float),
                betweenness=betweenness(pcn, k=betweenness_k, seed=seed),
                cycle_gain=cycle_gain(pcn))


# ----------------------------------------------------------------------------
# Widest-path partner score (Proposition 5) and closeness (for triangle closing)
# ----------------------------------------------------------------------------
from scipy.sparse.csgraph import minimum_spanning_tree, shortest_path


@njit(cache=True)
def _tree_bottleneck_means(indptr, nbr, w, n):
    """For every source h, mean over all nodes t != h of the bottleneck (minimum
    edge weight) on the tree path h -> t; unreachable t count as 0."""
    out = np.zeros(n)
    best = np.empty(n)
    seen = np.full(n, -1, dtype=np.int64)
    queue = np.empty(n, dtype=np.int64)
    for h in range(n):
        qh = 0
        qt = 0
        queue[qt] = h
        qt += 1
        seen[h] = h
        best[h] = np.inf
        tot = 0.0
        while qh < qt:
            v = queue[qh]
            qh += 1
            for j in range(indptr[v], indptr[v + 1]):
                u = nbr[j]
                if seen[u] == h:
                    continue
                seen[u] = h
                b = best[v] if best[v] < w[j] else w[j]
                best[u] = b
                tot += b
                queue[qt] = u
                qt += 1
        out[h] = tot / (n - 1)
    return out


def widest_path(pcn):
    """Score of h = mean widest-path capacity from h to every other node, computed on
    public channel capacities. The widest path between two nodes runs along the
    maximum spanning tree, so one BFS per node on that tree suffices."""
    n = pcn.n
    # maximum spanning tree = minimum spanning tree of (max+1 - cap) on the same edges
    cap = pcn.cap.astype(np.float64)
    inv = (cap.max() + 1.0) - cap
    G = sp.csr_matrix((inv, (pcn.cu, pcn.cv)), shape=(n, n))
    T = minimum_spanning_tree(G).tocoo()
    wt = (cap.max() + 1.0) - T.data
    r = np.concatenate([T.row, T.col]).astype(np.int64)
    c = np.concatenate([T.col, T.row]).astype(np.int64)
    ww = np.concatenate([wt, wt])
    order = np.argsort(r, kind="stable")
    r, c, ww = r[order], c[order], ww[order]
    indptr = np.zeros(n + 1, dtype=np.int64)
    np.cumsum(np.bincount(r, minlength=n), out=indptr[1:])
    return _tree_bottleneck_means(indptr, c, ww, n)


def closeness(pcn, k=500, seed=0):
    """Harmonic closeness estimated from k sampled sources (unweighted hops)."""
    rng = np.random.default_rng(seed)
    k = min(k, pcn.n)
    pivots = rng.choice(pcn.n, size=k, replace=False)
    D = shortest_path(adjacency(pcn), directed=False, unweighted=True, indices=pivots)
    with np.errstate(divide="ignore"):
        inv = np.where(np.isfinite(D) & (D > 0), 1.0 / D, 0.0)
    return inv.sum(axis=0) / k


def all_scores_v2(pcn, betweenness_k=1000, seed=0):
    s = all_scores(pcn, betweenness_k=betweenness_k, seed=seed)
    s["widest"] = widest_path(pcn)
    s["closeness"] = closeness(pcn, seed=seed)
    b = s["betweenness"] / max(s["betweenness"].max(), 1e-12)
    cl = s["closeness"] / max(s["closeness"].max(), 1e-12)
    s["triangle_score"] = 0.5 * (b + cl)
    return s
