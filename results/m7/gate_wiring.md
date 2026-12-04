# M7-2 gate: the wiring (HANDOFF task 109, decisions/0077 Q1 to Q3 and Q5)

The four cells of `A-20261120-171852` (decisions/0074) through `run_experiment`, the planted module registered through `modules=` (never `REGISTRY`) under the stand-in `H-TEST-0000` (region, cross-sectional, 13 weeks, positive). Planted data only; nothing in the leaderboard store.

**Verdict: PASS** (tolerance 1e-09 on net IR; `veto_lookahead` on every cell with the module's observation rows present; the three artifacts and two metrics present; `REGISTRY` still empty).

| cell | net IR | reference | gap | lookahead | module rows | artifacts | metrics | transfer | equity TV share | seconds |
|---|---|---|---|---|---|---|---|---|---|---|
| `region-xs_ic0.35_h13_s15` | 0.186860923911 | 0.186860923911 | 0 | passed | 5862 | True | True | 0.1947 | 0.2266 | 172.5 |
| `region-xs_ic0.35_h13_s15_baseline` | 0.001349746650 | 0.001349746650 | 7.48e-17 | passed | 5862 | True | True | 0.2047 | 0.2073 | 144.8 |
| `region-xs_ic0.00_h13_s15` | -0.095492415160 | -0.095492415160 | 8.33e-17 | passed | 5862 | True | True | 0.2563 | 0.1901 | 171.6 |
| `region-xs_ic0.00_h13_s15_baseline` | -0.130558076163 | -0.130558076163 | 0 | passed | 5862 | True | True | 0.2790 | 0.2410 | 155.8 |

- Inputs built in 129.8 s; total 774.5 s.
- Load before: `0.34 0.22 0.14 1/452 15059`; after: `1.01 0.98 0.68 1/427 15347`.
- Thread settings: `{'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'RAYON_NUM_THREADS': '1'}`.
