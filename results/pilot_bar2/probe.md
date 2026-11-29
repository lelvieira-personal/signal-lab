# The timing probe (HANDOFF task 102 step 2, revision note 1)

Duration directional, planted IC 0, h 13, `IC_prior` x1, the 0070 defaults; through `run_pilot_cell`; one thread. Draw d's shuffle is `null_shuffle_rng(0, d)`; the twin's is `baseline_rng(seed)`. Planted data only; nothing in the results store. Design: `design.md`. Reference: `decisions/0075`.

- (a) Twin `duration-dir_ic0.00_h13_s5_baseline`: net IR -0.220737258667; task 99 (`A-20261115-105504`, post-97) -0.220737258667; gap 2.78e-17, tolerance 1e-09: **reproduced**.
- (b) Twin `duration-dir_ic0.00_h13_s0_baseline`: net IR +0.488827034701; the stopped probe of 2026-11-29 +0.488827034701; gap 1.02e-13: **reproduced**.
- Pre-97, for the record: task 94 (`A-20261114-030208`) seed 0 twin +0.489542857052; gap to (b) 7.16e-04 (task 97's forced leg, `decisions/0075`).

| run | seconds | in solves (s) | solves | net IR | excess over seed 0 twin | realised IC | lookahead | load 1-min |
|---|---|---|---|---|---|---|---|---|
| (a) twin, seed 5 | 248.1 | 239.1 | 822 | -0.2207372587 |  | -0.1361 | ok | 1.01 -> 5.12 |
| (b) twin, seed 0 | 246.9 | 240.4 | 822 | +0.4888270347 |  | +0.1126 | ok | 5.12 -> 5.87 |
| (c) draw 0, seed 0 | 253.5 | 247.0 | 822 | +0.4116028325 | -0.077224 | +0.1273 | ok | 5.87 -> 5.85 |
| (c) draw 1, seed 0 | 279.2 | 272.9 | 822 | +0.3728955975 | -0.115931 | +0.1138 | ok | 5.85 -> 4.98 |
| (c) draw 2, seed 0 | 252.9 | 246.4 | 822 | +0.3771334767 | -0.111694 | +0.1022 | ok | 4.98 -> 5.45 |
| (c) draw 3, seed 0 | 252.7 | 246.2 | 822 | +0.4794167552 | -0.009410 | +0.1102 | ok | 5.45 -> 6.91 |

Inputs prepared once in 115 s. Load before 1.01 0.51 0.25 1/455 12210; after 6.91 7.52 6.02 1/476 12836. Lookahead passed on every run: yes.

## Extrapolation

- Mean seconds a run (all 6 runs): 255.6; 97.3% of it inside `portfolio.rebalance.solve`.
- The full measurement: 15 IC 0 runs x 100 draws = 1500 runs: **106.5 h** at this pace (117.1 h at task 100's 281 s).
- With (iii)'s saving: none exists (each draw is a full path-dependent solve), so the same.

