"""Convert snapshot sources to the LND `describegraph` JSON layout read by
lifeline.graph.load_snapshot.

    python scripts/prepare_snapshot.py bdl   <policies.parquet> <out.json>
    python scripts/prepare_snapshot.py bdlgh <channel_profile.parquet> <out.json>
    python scripts/prepare_snapshot.py cln   <listchannels.json> <out.json>
    python scripts/prepare_snapshot.py amboss <tgbl-ln_edgelist.csv> <out.json> <YYYY-MM-DD>

bdl: Bitcoin Data Labs daily gossip table (Kumar 2026, doi 10.5281/zenodo.24292148),
     file data/policies/year=YYYY/date=YYYYMMDD.parquet. Up to two rows per channel,
     one per direction; `node_pub` is the endpoint whose policy the row holds (the files
     of 2023-2026 code its direction as 1 for node1 and 2 for node2); capacity in
     satoshis, fees in msat and ppm.
"""
import json
import sys

import pandas as pd


def _pol(r):
    return {"fee_base_msat": str(int(r.fee_base_msat)), "fee_rate_milli_msat": str(int(r.fee_rate_ppm)),
            "time_lock_delta": int(r.time_lock_delta), "min_htlc": str(int(r.min_htlc_msat)),
            "max_htlc_msat": str(int(r.max_htlc_msat)), "disabled": bool(r.disabled),
            "last_update": int(r.last_update)}


def bdl(src, out):
    """Bitcoin Data Labs daily table: one row per channel direction. `node_pub` is the endpoint
    whose policy the row holds (the forwarding node of that direction), `peer_pub` the other end.
    node1 is the lexicographically smaller public key, as in LND's describegraph. The files of
    2023-2026 code the direction as 1 (node_pub = node1) and 2 (node_pub = node2); the endpoint is
    taken from the keys themselves, so the code used does not matter, and any row whose code
    disagrees with the key order is counted and reported."""
    P = pd.read_parquet(src)
    need = {"channel_id", "chan_point", "capacity", "direction", "node_pub", "peer_pub", "disabled",
            "fee_base_msat", "fee_rate_ppm", "time_lock_delta", "min_htlc_msat", "max_htlc_msat", "last_update"}
    miss = need - set(P.columns)
    if miss:
        raise SystemExit(f"missing columns: {sorted(miss)}")
    codes = sorted(P.direction.unique().tolist())
    first = codes[0]                      # 0 in the old layout, 1 in the 2023-2026 files
    edges = {}
    bad = 0
    code_mismatch = 0
    for r in P.itertuples(index=False):
        n1, n2 = (r.node_pub, r.peer_pub) if r.node_pub < r.peer_pub else (r.peer_pub, r.node_pub)
        side = "node1_policy" if r.node_pub == n1 else "node2_policy"
        if (side == "node1_policy") != (r.direction == first):
            code_mismatch += 1
        e = edges.get(r.channel_id)
        if e is None:
            e = edges[r.channel_id] = {"channel_id": str(r.channel_id), "chan_point": r.chan_point,
                                       "node1_pub": n1, "node2_pub": n2, "capacity": str(int(r.capacity)),
                                       "node1_policy": None, "node2_policy": None}
        elif (e["node1_pub"], e["node2_pub"]) != (n1, n2) or e[side] is not None:
            bad += 1
            continue
        e[side] = _pol(r)
    pubs = sorted({p for e in edges.values() for p in (e["node1_pub"], e["node2_pub"])})
    json.dump({"nodes": [{"pub_key": p} for p in pubs], "edges": list(edges.values()),
               "source": {"dataset": "Bitcoin Data Labs ln-gossip-daily", "file": str(src),
                          "policy_rows": int(len(P)), "direction_codes": codes,
                          "rows_whose_code_disagrees_with_key_order": code_mismatch,
                          "inconsistent_rows_skipped": bad}},
              open(out, "w"))
    print(f"{src}: {len(P)} policy rows -> {len(edges)} channels, {len(pubs)} nodes; direction codes {codes}, "
          f"{code_mismatch} rows whose code disagrees with the key order, {bad} inconsistent rows skipped")


def bdlgh(src, out):
    """Bitcoin Data Labs `lightning-data` repository (github.com/bitcoindatalabs/lightning-data),
    file data/channel_profile.parquet at the commit of the wanted day (one commit per day since
    2026-09-26, message "Update Lightning lake parquet tables YYYYMMDD"). One row per channel with
    node1_pub, node2_pub, capacity (sat), node1_policy and node2_policy as describegraph JSON strings,
    and in_latest_gossip. Only channels with in_latest_gossip = True are kept, so the result is the
    graph as gossiped on that day; policies are copied unchanged."""
    P = pd.read_parquet(src)
    need = {"channel_id", "node1_pub", "node2_pub", "capacity", "node1_policy", "node2_policy", "in_latest_gossip"}
    miss = need - set(P.columns)
    if miss:
        raise SystemExit(f"missing columns: {sorted(miss)}")
    keep = P[P.in_latest_gossip.astype(bool)]

    def pol(s):
        if s is None or (isinstance(s, float) and s != s) or s == "":
            return None
        return json.loads(s)
    edges = [{"channel_id": str(int(r.channel_id)), "node1_pub": r.node1_pub, "node2_pub": r.node2_pub,
              "capacity": str(int(r.capacity)), "node1_policy": pol(r.node1_policy), "node2_policy": pol(r.node2_policy)}
             for r in keep.itertuples(index=False)]
    pubs = sorted({p for e in edges for p in (e["node1_pub"], e["node2_pub"])})
    json.dump({"nodes": [{"pub_key": p} for p in pubs], "edges": edges,
               "source": {"dataset": "Bitcoin Data Labs lightning-data, data/channel_profile.parquet",
                          "file": str(src), "rows": int(len(P)), "rows_not_in_latest_gossip_dropped": int(len(P) - len(keep))}},
              open(out, "w"))
    print(f"{src}: {len(P)} rows, {len(P) - len(keep)} not in latest gossip dropped -> {len(edges)} channels, {len(pubs)} nodes")


def _msat(v):
    """Core Lightning writes msat amounts either as integers or as strings such as "1000msat"."""
    if isinstance(v, str):
        v = v[:-4] if v.endswith("msat") else v
    return int(v)


def cln(src, out):
    """Core Lightning `listchannels` JSON, e.g. the 2021 snapshots of
    github.com/s-tikhomirov/ln-probing-simulator (snapshots/listchannels-YYYY-MM-DD.json).
    One entry per channel direction: `source` is the endpoint whose policy the entry holds,
    `destination` the other end, `satoshis` the capacity, `base_fee_millisatoshi` and
    `fee_per_millionth` the fees, `active` false for a disabled direction. node1 is the
    lexicographically smaller key, as in LND's describegraph; non-public entries are dropped."""
    data = json.load(open(src))["channels"]
    edges = {}
    bad = private = 0
    for r in data:
        if not r.get("public", True):
            private += 1
            continue
        s, d = r["source"], r["destination"]
        n1, n2 = (s, d) if s < d else (d, s)
        side = "node1_policy" if s == n1 else "node2_policy"
        scid = r["short_channel_id"]
        e = edges.get(scid)
        if e is None:
            e = edges[scid] = {"channel_id": scid, "node1_pub": n1, "node2_pub": n2,
                               "capacity": str(int(r["satoshis"])), "node1_policy": None, "node2_policy": None}
        elif (e["node1_pub"], e["node2_pub"]) != (n1, n2) or e[side] is not None or e["capacity"] != str(int(r["satoshis"])):
            bad += 1
            continue
        e[side] = {"fee_base_msat": str(int(r["base_fee_millisatoshi"])), "fee_rate_milli_msat": str(int(r["fee_per_millionth"])),
                   "time_lock_delta": int(r["delay"]), "min_htlc": str(_msat(r["htlc_minimum_msat"])),
                   "max_htlc_msat": str(_msat(r["htlc_maximum_msat"])) if r.get("htlc_maximum_msat") is not None else None,
                   "disabled": not bool(r["active"]), "last_update": int(r["last_update"])}
    pubs = sorted({p for e in edges.values() for p in (e["node1_pub"], e["node2_pub"])})
    json.dump({"nodes": [{"pub_key": p} for p in pubs], "edges": list(edges.values()),
               "source": {"dataset": "Core Lightning listchannels", "file": str(src), "entries": len(data),
                          "private_entries_dropped": private, "inconsistent_entries_skipped": bad}},
              open(out, "w"))
    print(f"{src}: {len(data)} entries ({private} private dropped) -> {len(edges)} channels, {len(pubs)} nodes; "
          f"{bad} inconsistent entries skipped")


def amboss(src, out, day):
    """Amboss gossip event log (Antonelli et al., arXiv:2605.12759; huggingface.co/datasets/Amboss-Tech/ln-gossip,
    file tgbl-ln_edgelist.csv, CC BY 4.0), 2022-06-09 to 2024-10-14. One row per event (opening or closing; the
    first day carries the state of the network as openings) with the channel's capacity and both endpoints'
    policies. The graph of `day` (YYYY-MM-DD) holds every channel whose last event observed before the end of
    that day (gossip_ts, UTC) has channel_status OPEN; exact duplicate rows are dropped. Policies are those of
    that last event. Note: compared with complete graphs of 2023 this log lacks many large channels (see
    results/MS/SNAPSHOTS.md)."""
    E = pd.read_csv(src, low_memory=False).drop_duplicates()
    end = int(pd.Timestamp(day, tz="UTC").value // 1_000_000) + 86_400_000
    E = E[E.gossip_ts < end].sort_values("gossip_ts", kind="stable")
    last = E.groupby("chan_id").tail(1)
    op = last[last.channel_status == "OPEN"]
    edges = []
    for r in op.itertuples(index=False):
        s, d = r.src, r.dst
        n1, n2 = (s, d) if s < d else (d, s)

        def num(v):
            return None if v is None or v != v else int(v)        # NaN -> None

        def pol(p):
            if num(getattr(r, p + "_fee_base_msat")) is None or num(getattr(r, p + "_fee_rate_milli_msat")) is None:
                return None                                       # no announced policy for this direction
            return {"fee_base_msat": str(num(getattr(r, p + "_fee_base_msat"))),
                    "fee_rate_milli_msat": str(num(getattr(r, p + "_fee_rate_milli_msat"))),
                    "time_lock_delta": num(getattr(r, p + "_time_lock_delta")), "min_htlc": num(getattr(r, p + "_min_htlc")),
                    "max_htlc_msat": num(getattr(r, p + "_max_htlc_msat")),
                    "disabled": str(getattr(r, p + "_disabled")) == "True", "last_update": num(getattr(r, p + "_last_update"))}
        ps, pd_ = pol("src"), pol("dst")
        b, t, v = (int(x) for x in r.chan_id.split("x"))
        edges.append({"channel_id": str((b << 40) | (t << 16) | v), "chan_point": f"{r.transaction_id}:{int(r.transaction_vout)}",
                      "node1_pub": n1, "node2_pub": n2, "capacity": str(int(r.capacity)),
                      "node1_policy": ps if s == n1 else pd_, "node2_policy": pd_ if s == n1 else ps})
    pubs = sorted({p for e in edges for p in (e["node1_pub"], e["node2_pub"])})
    json.dump({"nodes": [{"pub_key": p} for p in pubs], "edges": edges,
               "source": {"dataset": "Amboss-Tech/ln-gossip tgbl-ln_edgelist.csv", "file": str(src), "day": day,
                          "events_up_to_day": int(len(E)), "channels_seen": int(len(last)), "open": int(len(op))}},
              open(out, "w"))
    print(f"{src} at {day}: {len(E)} events, {len(last)} channels seen, {len(op)} open -> {len(pubs)} nodes")


if __name__ == "__main__":
    kind = sys.argv[1]
    {"bdl": bdl, "bdlgh": bdlgh, "cln": cln, "amboss": amboss}[kind](*sys.argv[2:])
