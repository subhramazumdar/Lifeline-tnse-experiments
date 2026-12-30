# Pre-registered plan: one rule for success and resilience, split payments, and a Proposition 5 predictor

Written 29 Dec 2026, before any of the runs below. Code: `lifeline/experiment.py` (arms `hybrid`,
`adaptive_random`, a 7th random stream `r_hyb` for them, `dump_channels`), `lifeline/routing.py`
(`max_parts`, `min_part`). With `max_parts = 1` the routing reproduces the saved runs payment by payment
(checked on 2023-11-25, seed 101: Base and C1 at n = 2,000 identical in all 5,000 outcomes).

## 1. Hybrid rule on fresh seeds

**Why.** On seeds 101-110, Adaptive has the highest success but leaves its top-up targets with a single point of
failure (23.5% of single-channel targets stay connected when their only neighbor fails), while Lifeline keeps 100%
but trails Adaptive by about 1 pp. A top-up cannot give resilience, so the split rule alone cannot win both.

**Arms (new).**
- `adaptive_random`: Adaptive's split (bottom quartile of the largest neighbor's widest-path score gets a new
  channel, all other targets top up), with partners drawn uniformly at random instead of from the top-100
  eigenvector pool.
- `hybrid`: every target opens a channel to a uniformly random partner. Weak-neighbor targets (Adaptive's rule) put
  all of c into it. Every other target puts a share f of c into it and adds (1 - f) c to its largest channel.
  Capital per target is c = B / n, as for every arm.

**Choice of f (before the 2023-2026 runs).** On the 2020-09-21 design snapshot (not in the 2023-2026 panel),
seeds 101-110, n in {1,000, 2,000, 4,000}, f in {1/8, 1/4, 1/2}: take the largest f for which Hybrid's mean success
at its own best n is at least C1's at C1's own best n (C1 from the saved 2020 runs, same seeds). If no f
qualifies, take f = 1/8 and say so. The same run must reproduce the saved 2020 Base outcomes, which checks the
re-downloaded 2020 snapshot.

**Fresh-seed run.** Seeds 111-120 (never used before), the 12 snapshots of 2023-2026, condition tx5k_a250k,
B = 6 BTC, arms Base, C1, Lifeline, C3, Adaptive, Adaptive-random, Hybrid, n in {1,000, 2,000, 4,000}.
The grid is cut from five values to three to halve the compute: on seeds 101-110 no arm in any year had its best n
at 500 or 6,400. No Revive or Ideal runs. Every arm's new channels are saved in the dumps.

**Statistics.** As in the paper: year value = mean over the year's 3 snapshots per seed, each arm at its own best n
per year; pooled estimate = mean of the 4 year means with a t-interval over years; Wilcoxon signed-rank over the
40 (year, seed) pairs; Holm over the three primary comparisons.

**Primary comparisons and predictions.**
- H1 (success) Hybrid - C1 > 0. Prediction: positive, about half to all of Adaptive's +0.7 pp margin over C1.
- H2 (success) Hybrid - Adaptive. Prediction: between -0.5 and 0 pp (Hybrid gives up a little capital in the
  top-up of the strong-neighbor targets).
- H3 (resilience) single-channel targets still in the largest component when their only neighbor fails, n = 2,000:
  Hybrid >= 99% (every target with a partner found has a second channel), versus Adaptive about 24% and C1 0%.

**Secondary.** Adaptive-random - Adaptive (prediction: |difference| < 0.3 pp: the partner pool hardly matters);
replication of Lifeline - C1 and Adaptive - C1 on the fresh seeds; hub removal (top 10, 25, 50, 100, 200 by degree)
and random removal (5, 10, 20%) for every arm, as in Section VII-G; on-chain cost of each arm with the paper's
cost model (Hybrid pays one open per target plus one splice for each top-up target).

**What would count against the rule.** H1 not significant, or H2 below -0.5 pp, means Hybrid does not win both and
the paper reports the trade-off as it stands.

## 2. Split (multi-path) payments

**Routing.** A payment first tries one path for the full amount, as before. If none exists, it is split into
halves, recursively, up to 16 parts of at least 10,000 sat; parts are routed one after another on the balances
left by the earlier parts; if any part fails, all routed parts are rolled back. Access checks then ask whether the
endpoint's channels together hold the amount.

**Run.** One snapshot per year: 2023-11-25, 2024-11-25, 2025-11-25, 2026-11-15; seeds 101-105; exactly the
MS.json design (same arms, n grid, triangle rule, random draws) plus Hybrid with the chosen f; condition
tx5k_a250k_mpp16 (same cid, so the same balances, workloads, targets and partners as the single-path runs).

**Prediction.** With splitting, a target with a new channel can combine its old channel and the new one, so its
sending limit matches the top-up's (a + c/2) and it keeps two disjoint first hops. So Lifeline - C1 should rise at
every n, and the top-up's lead at small c (large n) should shrink or vanish. Base success rises; access failures
of multi-channel senders fall; single-channel senders gain nothing from splitting by themselves.

## 3. Proposition 5 as a network-level predictor (no new runs)

From the saved seeds 101-110 only: initial balances, the workload, the target order and widest paths on the
initial balances. For every payment that a single-channel target among the first n sends or receives, the
predictor applies Proposition 5's conditions in workload order, tracking only the target's own channels (old
channel, top-up, new channel) and keeping the rest of the network at its initial widest paths. The Lifeline
partner is averaged over the 100 pool partners. Payments of multi-channel targets are predicted to gain nothing.
Outputs: predicted versus observed Lifeline - C1 and Adaptive - C1 per year and n, the predicted versus observed
best n of each arm, and the share of the observed difference carried by single-channel targets' payments.
Prediction: the sign of Lifeline - C1 at each n and the best n per arm are predicted correctly in most years;
the predictor will miss transit effects, so magnitudes are expected to be off.

## Amendment (29 Dec 2026, after the 2020 choice of f, before any fresh-seed or split-payment run)

**Outcome of the choice of f** (results/MS_v2_select/selection.json). The rule was not met: on 2020, at its own best
n, Hybrid is below C1 at every share, by 0.56, 1.32 and 2.43 pp for f = 1/8, 1/4 and 1/2 (C1 55.32%, Adaptive 55.84%).
As the plan says, f = 1/8. The re-downloaded 2020 snapshot reproduces the saved Base outcomes of all 10 seeds.
The predictions for H1 and H2 above stay as written; given 2020 we now expect H1 to fail and H2 to fall below
-0.5 pp, and we run the test as planned.

**Added secondary comparison.** The simplest rule that protects every target is a new channel to a random partner
for every target, which is the control C3, already in the run. On seeds 101-110 (seen data) C3 - C1 at each arm's own
best n is +0.47, +0.82, +0.11 and -0.25 pp in 2023-2026 (pooled +0.29, 95% CI [-0.45, 1.02]) and -0.77 pp on 2020;
C3 - Adaptive is -0.41 [-0.99, 0.16]. On the fresh seeds we report C3 - C1 and C3 - Adaptive; prediction: neither
significant, C3 - C1 positive in 2023-2024 and not in 2026.

**Added summary.** A success-resilience frontier: for each arm at its own best n, pooled success over the four years
against the share of single-channel targets still connected when their neighbor fails, and when the 25 largest
hubs fail.

**Order of runs.** The split-payment run (part 2) first, then the fresh-seed run (part 1).

## Amendment 2 (29 Dec 2026, after the first split-payment snapshot, 2023-11-25)

On 2023-11-25 with split payments, the new-channel arms move ahead of the top-up at every n, and C3 (random
partner) gains most. Since a random partner is often itself short of access liquidity, part of that gain may come
from the capital alone rather than from targeting. We therefore add the random-pair control C2 under split payments
(configs/MS_C2_mpp.json: same four snapshots, seeds 101-105, balances and workloads), run before the fresh-seed
test. Its comparisons (Lifeline - C2, C3 - C2, C1 - C2 at each arm's own best n) are secondary and decided after
seeing one snapshot of the split-payment results.

## Amendment 3 (29 Dec 2026, after the split-payment runs on seeds 101-105, before any run below)

**What the split-payment runs showed** (analysis/mpp/mpp_comparisons.csv; one snapshot per year, seeds 101-105,
each arm at its own best n). The prediction of part 2 held: Lifeline - C1 is +1.10 pp [0.19, 2.02] (single path on
the same runs: -0.29 [-0.80, 0.22]) and Lifeline is ahead of C1 at every n on every snapshot. But random pairs gain
most: C2 - Base +12.20 pp, C2 - Lifeline +3.15 [0.70, 5.61], C3 - C2 +0.42 [-0.25, 1.08], with C2's best n at the
top of the grid (6,400) on all four snapshots. With splitting, capital helps whichever node it lands on, and a
Lifeline channel puts half its capital at a hub that needs none. These comparisons were not pre-specified.

**Added arm T2 (target pairs)**: n channels of capacity c, each between two of the first 2n targets, paired by a
random perfect matching, so that both ends of every channel are nodes whose payments failed (lifeline/arms.py,
target_pairs; run only where 2n is at most the number of nodes).

**Confirmation run (split payments, fresh seeds).** Seeds 111-115, one snapshot per year (2023-11-25, 2024-11-25,
2025-11-25, 2026-11-15), split payments as in part 2, arms Base, C1, Lifeline, C3, Adaptive, Hybrid (f = 1/8),
T2 and C2, n in {500, 1000, 2000, 4000, 6400}. Year value = the snapshot's mean over seeds; pooled = mean of the four
years with a t-interval over years; Wilcoxon over the 20 (year, seed) pairs; Holm over S1-S3.
- S1: Lifeline - C1 > 0 at each arm's own best n (replicates seeds 101-105).
- S2: C2 - Lifeline > 0 (replicates), with C2's best n at the top of the grid.
- S3: T2 - C2 > 0 at each arm's own best n: targeting pays when both ends of a channel are failing nodes. This is
  the hypothesis; we have no data on T2 yet.
- Secondary: Hybrid - C1 > 0 and |Hybrid - Adaptive| < 0.5 pp; T2 - C2 at each common n; resilience of T2's
  channels: at least 95% of single-channel targets stay connected when their neighbor fails, and fewer than with C3
  when the 25 largest hubs fail.

**Change to part 1 (compute).** The single-path fresh-seed run uses seeds 111-115 instead of 111-120 (the first
snapshot, 2023-05-16, had already started with all ten; only 111-115 enter the analysis). Hypotheses unchanged.
The split-payment confirmation run goes first.

## Amendment 4 (29 Dec 2026, before the single-path fresh-seed run started; compute)
The single-path fresh-seed test of part 1 runs on the same four snapshots as the split-payment confirmation
(2023-11-25, 2024-11-25, 2025-11-25, 2026-11-15; one per year) and seeds 111-115, instead of all 12 snapshots.
A year's value is then that snapshot's mean over seeds. Hypotheses H1-H3 and the analysis are otherwise unchanged.

## Amendment 5 (29 Dec 2026, 15:05 UTC: after the fresh-seed add-ons below, before the full-design add-ons were analysed)
**Purpose: complete the tables.** No new hypothesis; every comparison below is secondary.
(a) Fresh-seed add-ons, same four snapshots and seeds 111-115 (scripts/run_complete.sh; results already seen when
this was written): configs/MS_v2_addon.json, T2 and C2 with single paths (n in {1000, 2000, 4000}, C2 drawn from the
seventh random stream as in the split-payment confirmation); configs/MS_v3_addon.json, triangle closing and
Adaptive-random with split payments (n in {500, ..., 6400}). Base equals the main runs' on every snapshot and seed.
(b) Full-design add-ons, 12 snapshots, seeds 101-110, n in {500, ..., 6400}: configs/MS_HT.json (Hybrid with
f = 1/8, and T2; single paths) and configs/MS_HT_mpp.json (the same with split payments). Base is recomputed and
must equal the main runs'. T2 runs only where 2n is at most the number of nodes; in a year mean it enters only at the
n run on all three snapshots of that year (n up to 4,000; up to 2,000 in 2026, whose November snapshot has 7,542
nodes). The Hybrid rows of the earlier split-payment runs (results/MS_mpp, seeds 101-105 on four snapshots) are left
out. Only the single-path rows of one snapshot (2023-11-25) were looked at, for the pairing check, before this.
**Predictions for (b)**, from the fresh-seed results: with single paths, Hybrid - C1 is small and its interval over
years includes zero, and T2 - C2 > 0 at each arm's best n; with split payments, Hybrid - C1 > 0, and T2 - C2 is not
above zero at each arm's best n (C2 best at the top of the grid) but is above zero at each common n up to 2,000.
