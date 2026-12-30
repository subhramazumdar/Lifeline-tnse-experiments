# Resilience analysis: plan and predictions (written 29 Dec 2026, before the analysis was run)

Requested after the main results, so every comparison here is secondary.

## Question
Does adding channels with Lifeline make the Lightning graph, and above all its single-channel targets,
less vulnerable to node failures than the same capital spent as a top-up (C1), random pairs (C2),
random partners (C3), triangle closing or the Adaptive rule?

## Design (graph connectivity only; no payments)
- Snapshots and seeds: the 12 snapshots of 2023-2026 in results/MS, seeds 101-110; year values are the mean
  over the year's three snapshots per seed, pooled values the mean of the four year means with a t-interval
  over years, as in the main analysis.
- Channels: for each seed, the exact channels each arm added in the payment runs, rebuilt by replaying the
  runner's random draws in the runner's order (configs/MS.json, and configs/MS_C2.json for C2). C1 adds no
  channel, so its graph is the unmodified one. Replication is checked on one seed per snapshot by re-routing
  the evaluation workload with the rebuilt Lifeline channels at n = 2,000 and comparing every payment's
  outcome with the saved one.
- Main n: 2,000 (Lifeline's best n in three of the four years); all n of the grid are computed.
- Failure models, following Rohrer et al. (EuroS&PW 2019) and ProfitPilot (TNSM 2024):
  1. Own-neighbor failure: for every target that has a single channel, its only neighbor goes offline.
     Metric: share of these targets still in the largest connected component (LCC).
  2. Targeted attack: the k highest-degree nodes of the unmodified graph are removed, k in {10, 25, 50, 100, 200}.
     Metrics: share of the surviving targets in the LCC, and share of all surviving nodes in the LCC.
  3. Random failure: a uniformly random 5%, 10% or 20% of the nodes is removed (the same nodes for every
     arm within a seed). Same metrics.

## Predictions
- P-R1 (own-neighbor failure): C1 keeps no single-channel target connected, by construction. Lifeline, C3
  and triangle closing keep most of them connected; Adaptive only the 16-25% that get a new channel.
- P-R2 (targeted attack): Lifeline's partners are among the 100 nodes with the highest eigenvector
  centrality, which overlap the highest-degree nodes, so as k grows Lifeline's targets lose their new
  channel. Random partners (C3) keep more targets connected than Lifeline at k >= 50; triangle closing,
  which concentrates on a few hubs, keeps the fewest of the arms that add channels.
- P-R3 (random failure): Lifeline keeps at least as many targets connected as C3, because its hub
  partners rarely fail and are well connected.
- Network-wide LCC: every arm that adds channels changes the share of all nodes in the LCC by little,
  because the new channels touch at most 2n of about 10,000 nodes.

The paper reports whichever way these come out.
