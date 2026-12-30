"""Synthetic payment workloads.

Amounts are in SATOSHIS.  The previous code drew randint(1_000, 250_000) * 1000
millisatoshi, i.e. 1k-250k sat; the paper text called this "1M-250M sat".  The
conditions below reproduce the code's ranges in satoshis.
"""
import numpy as np


def make_workload(pcn, n_tx, rng, amount="uniform", a_min=1_000, a_max=250_000,
                  lognorm_median=20_000, lognorm_sigma=1.5, endpoints="uniform"):
    n = pcn.n
    if endpoints == "uniform":
        src = rng.integers(0, n, size=n_tx)
        dst = rng.integers(0, n - 1, size=n_tx)
        dst = dst + (dst >= src)                       # distinct endpoints
    elif endpoints == "degree":
        p = pcn.degree / pcn.degree.sum()
        src = rng.choice(n, size=n_tx, p=p)
        dst = rng.choice(n, size=n_tx, p=p)
        clash = src == dst
        while clash.any():
            dst[clash] = rng.choice(n, size=int(clash.sum()), p=p)
            clash = src == dst
    else:
        raise ValueError(endpoints)
    if amount == "uniform":
        amt = rng.integers(a_min, a_max + 1, size=n_tx)
    elif amount == "lognormal":
        amt = np.exp(np.log(lognorm_median) + lognorm_sigma * rng.standard_normal(n_tx))
        amt = np.clip(np.rint(amt), a_min, a_max)
    else:
        raise ValueError(amount)
    return src.astype(np.int64), dst.astype(np.int64), amt.astype(np.int64)
