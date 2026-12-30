# Multi-snapshot study: analysis plan fixed before any of its runs

Written: 2026-12-28 00:08 IST. No run of configs/MS.json had started when this file was written.

## What was seen before this plan
- Sep 2020 snapshot: the E1 runs (seeds 1-10, three workload conditions), still in progress.
- The Proposition 5-guided arm ("adaptive") was designed by looking at seed 1 of the Sep 2020
  snapshot (which public neighbour property best predicts that the sender's neighbour is the
  bottleneck, W_u < amount): bottom quartile of the neighbour's widest-path score.
  It was then fixed in lifeline/experiment.py. 2020 is therefore in-sample for this arm.
- One timing run on 2023-05-16 (seed 1, n = 1500). Its numbers are not used; the study uses
  seeds 101-110, which no run has touched.

## Design (configs/MS.json, identical on every snapshot)
- Cleaning: channels with no announced policy in either direction are dropped (require_policy);
  parallel channels merged by summing capacity (as before).
- Workload tx5k_a250k; budget 6e8 sat; n in {500, 1000, 2000, 4000, 6400}; seeds 101-110.
- Arms, all with the same targets, n and capital: Lifeline (eigenvector partner), C1 (top-up of the
  target's largest channel), C3 (uniformly random partner), Adaptive (Proposition 5 rule:
  new channel if the target's largest neighbour is in the bottom quartile of widest-path score,
  otherwise top-up), Triangle (ProfitPilot-style: partner = best 2-hop non-adjacent node by
  0.5 betweenness + 0.5 closeness). Base, Revive, Ideal as references.

## Snapshots
- Out-of-sample for every arm: 2021-10-30 (lnconv repo), 2023-05-16 (TU Dresden MPP simulator
  repo), and, if the files arrive, 2022 (rebuilt from the Amboss gossip log), 2023-11-25,
  2024-11-25, 2025-11-25, 2026-11-15 (Bitcoin Data Labs daily tables; nearest ok day if missing).
- 2020-09-21: reported, but in-sample for Adaptive.

## Primary comparisons (each at each arm's own n*, the grid value maximizing the seed mean)
- P1 Lifeline - Triangle (ProfitPilot-style partner)
- P2 Adaptive - C1
- P3 Lifeline - C1
Unit: paired difference per (snapshot, seed). Pooled over the out-of-sample snapshots:
mean with t-CI over snapshot means (snapshots are the unit we generalize over) and a two-sided
Wilcoxon over all (snapshot, seed) pairs; Holm over P1-P3. Per-snapshot results are secondary.
A claim "X beats Y" is made only if the Holm-adjusted p < 0.05 and the CI over snapshot means
excludes 0. Otherwise the result is reported as no detectable difference.
