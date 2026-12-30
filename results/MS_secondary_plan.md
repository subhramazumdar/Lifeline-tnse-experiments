# Secondary runs: written before they started (2026-12-28 09:22 IST)

These were specified after the main multi-snapshot results (results/MS) had been seen.

1. Partner rules (configs/MS_rules.json), snapshots 2021-10-30 and 2023-05-16, n = 2000
   (chosen because it was Lifeline's best n on all three MS snapshots). Seven rules; the
   paired difference of each rule to eigenvector is reported.
2. Robustness (configs/MS_robust.json), 2023-05-16: log-normal amounts, degree-weighted
   endpoints, uniform balance prior. Lifeline - C1 and Lifeline - Triangle at each n.
3. Budget (configs/MS_B2.json, MS_B12.json), 2023-05-16. Prediction from Proposition 5,
   stated now: Lifeline - C1 > 0 where c = B/n >= 600k sat (c/2 above the 250k largest
   payment) and < 0 where c <= 300k sat, for every budget. The crossover in n should
   therefore scale with B (about n = 400 for 2 BTC, about 2,400 for 12 BTC).
