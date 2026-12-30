# Lightning Network snapshots used in the multi-snapshot study

All snapshots are loaded with `lifeline.graph.load_snapshot(path, merge="sum", require_policy=True)`:
self-loops and zero-capacity channels dropped, channels with no announced policy in either
direction dropped, parallel channels between the same pair merged by summing capacity.

| Snapshot | Source | File | sha256 of the JSON | Format |
|---|---|---|---|---|
| 2020-09-21 | github.com/ayeletmz/Lightning-Network-Congestion-Attacks (Mizrahi & Zohar, arXiv:2002.06564), commit 9dca562f | LN_2020.09.21-08.00.01.json | 585323e963e86020f1483c66149b1158d7ed93e1cb5c9d87c1a4c818e57827ed | LND describegraph |
| 2021-10-30 | github.com/dergoegge/lnconv-paper-sim, commit 3c193a85 | lngraph-30102021.json.zst (sha256 bc58e501…) | 9ad15a376245ef15d297c41ad1e30eae9ff6d0deedad63c921266cc270f0ff93 | LND describegraph |
| 2023-05-16 | github.com/tud-dud/lightning-mpp-simulator (tud-dud organization), commit bfdaa9ed | snapshots/2023-05-16.tar.gz (sha256 f6239338…) → 2023-05-16/gossip.json | 1ba36dab7b25633c7965cb2b0ffa669469bff94e8312d8f5f51a51ecb2ba9b99 | LND describegraph |

Added 28 Dec 2026, out-of-sample as the analysis plan specifies (Bitcoin Data Labs daily tables,
"Lightning Network Daily Gossip Snapshots (describegraph), 2023-2026", huggingface.co/datasets/BitcoindataLabs/ln-gossip-daily,
concept DOI 10.5281/zenodo.24292147, CC BY 4.0). Files data/policies/year=YYYY/date=YYYYMMDD.parquet, downloaded by the
user and converted with `scripts/prepare_snapshot.py bdl`; sha256 of each parquet and JSON in `results/MS/bdl_checksums.txt`.

| Snapshot | File | Nodes / channels after cleaning | Single-channel share |
|---|---|---|---|
| 2023-11-25 | year=2023/date=20231125.parquet | 8,442 / 40,527 | 37.3% |
| 2024-11-25 | year=2024/date=20241125.parquet | 11,713 / 42,794 | 49.7% |
| 2025-11-25 | year=2025/date=20251125.parquet | 11,809 / 39,422 | 58.6% |
| 2026-11-15 | year=2026/date=20261115.parquet | 7,542 / 24,438 | 55.5% |
| 2023-08-10 | year=2023/date=20230810.parquet | 8,705 / 39,860 | 36.9% |
| 2024-01-02 | year=2024/date=20240102.parquet | 8,520 / 39,232 | 38.7% |
| 2024-03-16 | year=2024/date=20240316.parquet | 8,137 / 35,691 | 39.9% |
| 2025-01-16 | year=2025/date=20250116.parquet | 11,379 / 41,200 | 49.9% |
| 2025-05-25 | year=2025/date=20250525.parquet | 10,770 / 38,187 | 50.5% |
| 2026-01-15 | year=2026/date=20260115.parquet | 11,667 / 38,693 | 58.9% |
| 2026-05-25 | year=2026/date=20260525.parquet | 11,652 / 38,257 | 59.9% |

The last seven rows were added for the year-level analysis (three snapshots per year). Also downloaded, but not run: 2024-01-03, 2024-03-15, 2025-05-27, 2023-08-08 and 2025-08-28 (each a near-duplicate of a day that
was run, or not needed).

The files code the direction as 1 (node_pub is node1, the smaller key) and 2 (node_pub is node2); the converter takes
the endpoint from the keys, and no row disagreed with the key order. The daily tables come from one observing LND
node that was replaced during 2023-2026 (dataset card); their 2023 and 2026 graphs hold fewer nodes than 2024 and 2025.

Superseded: an earlier run on the 15 Nov 2026 channel table of github.com/bitcoindatalabs/lightning-data (commit
f15d79d5) is kept in `results/MS_superseded/`. That table equals the 2026 daily table except in 13 of 24,438 channels.

Added 28 Dec 2026 for the year-level analysis: Core Lightning `listchannels` snapshots of 2021 from
github.com/s-tikhomirov/ln-probing-simulator (Tikhomirov et al., arXiv:2004.00333), commit 3a47ff4c, folder snapshots/,
converted with `scripts/prepare_snapshot.py cln` (one entry per channel direction; capacity from `satoshis`).

| Snapshot | File | sha256 of the file | Channels / nodes in the file |
|---|---|---|---|
| 2021-05-23 | listchannels-2021-05-23.json | 1af828f5e0aff1f9991e8de9e4fd77126fb33b08adc76b86e2e543a0589c4f13 | 41,190 / 9,587 |
| 2021-09-09 | listchannels-2021-09-09.json | b042d316060480406716a54aede329bb4848b93e3d466d235880d06b406df149 | 65,907 / 13,749 (converted, not run) |
| 2021-12-09 | listchannels-2021-12-09.json | 762f82540ad34bc0f4416a2b00c6840e2968f8b8714bb25f07413120af901f57 | 78,179 / 17,222 |

2022 from the Amboss gossip event log (Antonelli et al., arXiv:2605.12759; huggingface.co/datasets/Amboss-Tech/ln-gossip,
file tgbl-ln_edgelist.csv, 293,034,952 bytes, sha256 8e17d4dc5e4215249d83caffa2a6442ca82fdc2e5ba749fd57cd1d9c4b643b2b,
CC BY 4.0), converted with `scripts/prepare_snapshot.py amboss <csv> <out.json> <day>`.
Checked against complete graphs before use (28 Dec 2026): the converted Amboss graph of 16 May 2023
(LN_amboss_2023-05-16.json, 53,343 open channels, 2,109 BTC) holds 69.3% of the 68,315 channels and 37.6% of the 5,295 BTC
of the tud-dud describegraph dump of that day (39.8% counting its own extra channels), and 28.8% of the dump's channels
of at least 0.17 BTC; capacities agree on every common channel. On 25 Nov 2023 the log holds 2,013 BTC against 4,688 BTC
in the Bitcoin Data Labs table. max_htlc as a stand-in
for capacity was rejected: it is within 2% of capacity for 98.5% of channels on 16 May 2023 but captures only 44% and
40% of total capacity on the Core Lightning graphs of 23 May and 9 Dec 2021.

Rule fixed before the validation run (28 Dec 2026): the Amboss graph of 16 May 2023 is run with configs/MS.json and
compared with the complete 16 May 2023 graph. The 2022 Amboss graphs are used only if, on that comparison, P1
(Lifeline - Triangle), P3 (Lifeline - C1) and Lifeline - C1 at every n have the same sign on both graphs and differ by
at most 1 pp. Otherwise 2022 is left out of the year panels and reported as unavailable.

Result (28 Dec 2026, results/MS_validation/): the rule fails. Full graph vs Amboss graph of 16 May 2023, mean over seeds (pp):
P1 +0.16 vs +0.97; P3 -1.06 vs +0.35; Lifeline - C1 at n = 500, 1000, 2000, 4000, 6400: +0.14/+0.73, +0.21/+1.17,
-1.06/+0.35, -2.04/-0.99, -2.71/-1.59; Base success 48.48 vs 48.18. P3 and Lifeline - C1 at n = 2000 change sign.
The 2022 Amboss graphs were therefore not run, and 2022 is not among the year panels.
Later the same day, at the user's request for at least one 2022 instance, the Amboss graph of 25 Nov 2022 was run
(results/MS_validation/amboss-2022-11-25) and reported separately, beside the Amboss and complete graphs of 16 May 2023
(scripts/compare_2022.py -> analysis/years/amboss_2022_comparison.csv). It is not part of any pooled result.

Year-level results: `scripts/build_years.py` averages the snapshots of each year into results/MS_years/<YYYY>/.
The paper uses 2023-2026; 2020-09-21 (the snapshot on which the Adaptive rule was designed) and the three 2021
snapshots are left out (EXCLUDE in scripts/run_year_analysis.sh) but kept here.

Snapshot sizes after cleaning are written by each run to `results/MS/<snapshot>/run_info.json`.
