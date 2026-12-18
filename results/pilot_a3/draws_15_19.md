# Task 101 step 1: the block-shuffle draws for seeds 15 to 19

Duration directional, planted IC 0, h 13, `IC_prior` x1, the 0070 defaults; draws 0 to 99 of seeds 15 to 19 through the runner of `--part measure` (keys `_key(s, 'draw', d)`, `null_shuffle_rng(s, d)`, one-thread spawned workers, the 4 GB floor). Run files in `results/pilot_bar2/runs/`. Planted data only.

- Workers 16; wall 1750 s (0.49 h); draws run now 500, kept 0; mean run 50.7 s.
- Lookahead failures: 0. Stopped: no.
- Seed 0's twin (no file written): net IR +0.4888270347008978; `probe.json` +0.4888270347008978; gap 0.00e+00 (tolerance 1e-09): **reproduced**.

| t (s) | MemAvailable (GB) | load 1-min |
|---|---|---|
| 0 | 28.7 | 0.82 |
| 1750 | 28.9 | 12.8 |

