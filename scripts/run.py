"""Run one experiment configuration.

    python scripts/run.py --config configs/E1.json --snapshot <describegraph.json> \
        --workers 2 --out results/E1

Each (condition, seed) task writes rows_<cond>_s<seed>.csv and dump_<cond>_s<seed>.npz
into --out. Re-running the same command skips finished tasks, so an interrupted
run resumes where it stopped. Partner scores are computed once and saved as
scores.npz next to the results.
"""
import argparse
import csv
import json
import os
import sys
import time
from multiprocessing import get_context

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from lifeline.centrality import all_scores_v2           # noqa: E402
from lifeline.experiment import run_replicate           # noqa: E402
from lifeline.graph import load_snapshot, snapshot_stats  # noqa: E402

G = {}


def _task(args):
    cond, seed = args
    out = G["out"]
    tag = f"{cond['name']}_s{seed}"
    t0 = time.time()
    rows, dump = run_replicate(G["pcn"], G["scores"], cond, seed, G["cfg"])
    tmp = os.path.join(out, f".rows_{tag}.csv")
    keys = sorted({k for r in rows for k in r})
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    np.savez_compressed(os.path.join(out, f"dump_{tag}.npz"), **dump)
    os.replace(tmp, os.path.join(out, f"rows_{tag}.csv"))   # csv last = task complete
    return tag, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = json.load(open(a.config))
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    pcn = load_snapshot(a.snapshot, merge="sum", require_policy=bool(cfg.get("require_policy", False)))
    st = snapshot_stats(pcn)
    cfg["snapshot_name"] = os.path.basename(a.snapshot)
    sc_path = os.path.join(a.out, "scores.npz")
    if os.path.exists(sc_path):
        scores = dict(np.load(sc_path))
    else:
        scores = all_scores_v2(pcn)
        np.savez_compressed(sc_path, **scores)
    json.dump(dict(config=cfg, snapshot=st, snapshot_path=a.snapshot),
              open(os.path.join(a.out, "run_info.json"), "w"), indent=1)
    print(f"snapshot {st}  prep {time.time() - t0:.1f}s", flush=True)
    G.update(pcn=pcn, scores=scores, cfg=cfg, out=a.out)
    tasks = [(c, s) for c in cfg["conditions"] for s in cfg["seeds"]
             if not os.path.exists(os.path.join(a.out, f"rows_{c['name']}_s{s}.csv"))]
    print(f"{len(tasks)} tasks to run", flush=True)
    if a.workers <= 1:
        for t in tasks:
            tag, dt = _task(t)
            print(f"done {tag} {dt:.1f}s", flush=True)
    else:
        with get_context("fork").Pool(a.workers) as pool:
            for tag, dt in pool.imap_unordered(_task, tasks):
                print(f"done {tag} {dt:.1f}s", flush=True)
    print(f"all done in {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
