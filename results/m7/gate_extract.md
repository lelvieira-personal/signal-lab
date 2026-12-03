# M7-1 gate: the extraction (HANDOFF task 107, decisions/0077 Q2 and Q5)

The four cells of `A-20261120-171852` (decisions/0074) through `audit.pilot.run_pilot_cell` on the run inputs moved into `harness.phase2_inputs`. Planted data only; nothing in the leaderboard store.

**Verdict: PASS** (tolerance 1e-09 on `net_ir`, lookahead on every cell).

| cell | net_ir | reference | gap | lookahead | seconds |
|---|---|---|---|---|---|
| `region-xs_ic0.35_h13_s15` | 0.186860923911 | 0.186860923911 | 0 | passed | 95.6 |
| `region-xs_ic0.35_h13_s15_baseline` | 0.001349746650 | 0.001349746650 | 7.48e-17 | passed | 93.0 |
| `region-xs_ic0.00_h13_s15` | -0.095492415160 | -0.095492415160 | 8.33e-17 | passed | 93.3 |
| `region-xs_ic0.00_h13_s15_baseline` | -0.130558076163 | -0.130558076163 | 0 | passed | 88.4 |

- Inputs built in 101.8 s; total 472.3 s.
- Load before: `0.18 0.30 0.85 1/457 2926`; after: `1.00 0.91 0.95 1/449 3123`.
- Thread settings: `{'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'RAYON_NUM_THREADS': '1'}`.
- `phase2_run_setup` resolves: `{"universe": "RowedUniverse", "costs": "CostModel", "spread_multiplier": 1.0, "solver": "auto", "shadow_form": "created", "shadow_coeff": 40.0, "vol_halflife": 26.0, "vol_overlay": "scalar", "per_rebalance_cap": null, "turnover_cap": null, "rebalance_day": "FRI", "cash_instrument": "LD20TRUU", "amortise_costs": true, "free_first_book": false}`.
