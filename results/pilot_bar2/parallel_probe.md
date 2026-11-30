# The parallel probe (HANDOFF task 103 step 3, decisions/0076)

Duration directional, planted IC 0, h 13, `IC_prior` x1, the 0070 defaults; through `run_pilot_cell` unchanged, each run in its own spawned one-thread worker; lookahead on every run. Reference: task 102's serial values (`probe.json`); a draw a batch adds is compared with the earlier batch that ran it. Planted data only; nothing in the results store; no run file kept.

## 8 workers

| run | seconds | in solves (s) | net IR | reference | gap | lookahead | pid |
|---|---|---|---|---|---|---|---|
| `dir_ic0.00_h13_s5_twin.json` | 138.4 | 126.7 | -0.220737258667 | -0.220737258667 (probe.json (serial)) | 0.00e+00 | ok | 18578 |
| `dir_ic0.00_h13_s0_twin.json` | 139.0 | 127.3 | +0.488827034701 | +0.488827034701 (probe.json (serial)) | 0.00e+00 | ok | 18582 |
| `dir_ic0.00_h13_s0_draw_d0.json` | 140.7 | 129.3 | +0.411602832539 | +0.411602832539 (probe.json (serial)) | 0.00e+00 | ok | 18577 |
| `dir_ic0.00_h13_s0_draw_d1.json` | 140.3 | 129.0 | +0.372895597488 | +0.372895597488 (probe.json (serial)) | 0.00e+00 | ok | 18574 |
| `dir_ic0.00_h13_s0_draw_d2.json` | 141.3 | 130.1 | +0.377133476664 | +0.377133476664 (probe.json (serial)) | 0.00e+00 | ok | 18579 |
| `dir_ic0.00_h13_s0_draw_d3.json` | 140.2 | 128.8 | +0.479416755155 | +0.479416755155 (probe.json (serial)) | 0.00e+00 | ok | 18580 |
| `dir_ic0.00_h13_s0_draw_d4.json` | 138.0 | 126.6 | +0.490935699145 |  | new | ok | 18581 |
| `dir_ic0.00_h13_s0_draw_d5.json` | 138.9 | 127.4 | +0.208692474722 |  | new | ok | 18583 |

- Wall 234 s (inputs at most 91 s a worker, then one run each); mean run 139.6 s under contention, against the serial 255.6 s.
- Steady throughput 206.3 runs an hour; gain over serial 14.65x; workers seen 8.
- Peak RSS a worker 616 MB; lowest MemAvailable 25.4 GB; load before 0.32 0.26 0.18 1/468 18571, after 38.85 21.77 8.61 1/494 18937.
- Worst gap 0.00e+00 (tolerance 1e-09): **reproduced**; lookahead on every run: yes.
- Extrapolated wall of the 1510 runs: inputs + ceil(1510/8) x the mean run = **7.4 h**.

## 12 workers

| run | seconds | in solves (s) | net IR | reference | gap | lookahead | pid |
|---|---|---|---|---|---|---|---|
| `dir_ic0.00_h13_s5_twin.json` | 152.0 | 139.3 | -0.220737258667 | -0.220737258667 (probe.json (serial)) | 0.00e+00 | ok | 18960 |
| `dir_ic0.00_h13_s0_twin.json` | 152.2 | 139.5 | +0.488827034701 | +0.488827034701 (probe.json (serial)) | 0.00e+00 | ok | 18962 |
| `dir_ic0.00_h13_s0_draw_d0.json` | 152.5 | 139.7 | +0.411602832539 | +0.411602832539 (probe.json (serial)) | 0.00e+00 | ok | 18958 |
| `dir_ic0.00_h13_s0_draw_d1.json` | 154.5 | 142.4 | +0.372895597488 | +0.372895597488 (probe.json (serial)) | 0.00e+00 | ok | 18955 |
| `dir_ic0.00_h13_s0_draw_d2.json` | 154.9 | 143.1 | +0.377133476664 | +0.377133476664 (probe.json (serial)) | 0.00e+00 | ok | 18959 |
| `dir_ic0.00_h13_s0_draw_d3.json` | 152.3 | 139.7 | +0.479416755155 | +0.479416755155 (probe.json (serial)) | 0.00e+00 | ok | 18966 |
| `dir_ic0.00_h13_s0_draw_d4.json` | 150.9 | 138.2 | +0.490935699145 | +0.490935699145 (earlier batch) | 0.00e+00 | ok | 18963 |
| `dir_ic0.00_h13_s0_draw_d5.json` | 152.0 | 139.3 | +0.208692474722 | +0.208692474722 (earlier batch) | 0.00e+00 | ok | 18964 |
| `dir_ic0.00_h13_s0_draw_d6.json` | 151.7 | 139.0 | +0.457982638651 |  | new | ok | 18968 |
| `dir_ic0.00_h13_s0_draw_d7.json` | 152.2 | 139.9 | +0.411408974205 |  | new | ok | 18961 |
| `dir_ic0.00_h13_s0_draw_d8.json` | 152.1 | 139.4 | +0.429750873452 |  | new | ok | 18967 |
| `dir_ic0.00_h13_s0_draw_d9.json` | 149.3 | 136.5 | +0.468890474761 |  | new | ok | 18965 |

- Wall 268 s (inputs at most 112 s a worker, then one run each); mean run 152.2 s under contention, against the serial 255.6 s.
- Steady throughput 283.8 runs an hour; gain over serial 20.15x; workers seen 12.
- Peak RSS a worker 615 MB; lowest MemAvailable 23.5 GB; load before 30.39 20.74 8.48 1/494 18952, after 35.15 31.14 15.54 1/493 19481.
- Worst gap 0.00e+00 (tolerance 1e-09): **reproduced**; lookahead on every run: yes.
- Extrapolated wall of the 1510 runs: inputs + ceil(1510/12) x the mean run = **5.4 h**.

## Recommendation for task 105

- Workers: **8**; the smallest N probed whose extrapolated wall is at most 12 h (7.4 h).
