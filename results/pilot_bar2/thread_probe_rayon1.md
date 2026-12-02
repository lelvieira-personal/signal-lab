# The thread probe (HANDOFF task 105, decisions/0048, 0076)

Duration directional, planted IC 0, h 13, the 0070 defaults; through `run_pilot_cell` unchanged, in spawned one-thread workers (task 103's runner). The parent read `/proc/<pid>/task/*/{comm,stat}` and `/proc/loadavg` every 2 s; a run's CPU is `getrusage(RUSAGE_SELF)` (all threads of the worker) around it. Names, counts, seconds and net IRs only; planted data; nothing in the results store; no run file kept.

## Batch S, 1 worker(s)

| run | pid | seconds | CPU (s) | CPU/wall | net IR | reference | gap | lookahead |
|---|---|---|---|---|---|---|---|---|
| `dir_ic0.00_h13_s0_twin.json` | 9477 | 85.6 | 31.4 | 0.367 | +0.488827034701 | +0.488827034701 (probe.json) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s5_twin.json` | 9477 | 83.9 | 28.9 | 0.345 | -0.220737258667 | -0.220737258667 (probe.json) | 0.00e+00 | ok |

- Wall 274 s. Load 1-min before 0.26, peak 1.14, after 1.07. Lowest MemAvailable 28.5 GB.
- Threads of the workers in state R, mean over samples 0.54 (max 1); in D 0.45. Threads seen 5.

| worker pid | runs | CPU/wall, runs | CPU/wall, with inputs | run CPU (s) | run wall (s) | inputs CPU (s) | inputs wall (s) | threads before first run | max threads |
|---|---|---|---|---|---|---|---|---|---|
| 9477 | 2 | 0.356 | 0.442 | 60.3 | 169.5 | 60.1 | 103.3 | 4 | 5 |

| thread name (grouped) | processes | threads a process (mean, max) | CPU (s) | share R | share D | known pool |
|---|---|---|---|---|---|---|
| `python3 (main)` | 1 | 1.0, 1 | 121.7 | 54.7% | 45.3% |  |
| `python3` | 1 | 3.0, 3 | 0.1 | 0.0% | 0.0% |  |
| `jemalloc_bg_thd` | 1 | 1.0, 1 | 0.0 | 0.0% | 0.0% | jemalloc's background thread |

## Batch P, 16 worker(s)

| run | pid | seconds | CPU (s) | CPU/wall | net IR | reference | gap | lookahead |
|---|---|---|---|---|---|---|---|---|
| `dir_ic0.00_h13_s0_draw_d0.json` | 9587 | 158.2 | 41.5 | 0.263 | +0.411602832539 | +0.411602832539 (probe.json) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d1.json` | 9584 | 157.4 | 41.0 | 0.260 | +0.372895597488 | +0.372895597488 (probe.json) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d2.json` | 9586 | 158.2 | 41.8 | 0.264 | +0.377133476664 | +0.377133476664 (probe.json) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d3.json` | 9589 | 157.6 | 41.2 | 0.261 | +0.479416755155 | +0.479416755155 (probe.json) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d4.json` | 9583 | 158.2 | 41.5 | 0.262 | +0.490935699145 | +0.490935699145 (parallel_probe.json, 8w) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d5.json` | 9579 | 157.8 | 41.3 | 0.262 | +0.208692474722 | +0.208692474722 (parallel_probe.json, 8w) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d6.json` | 9582 | 158.3 | 41.4 | 0.262 | +0.457982638651 | +0.457982638651 (parallel_probe.json, 12w) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d7.json` | 9578 | 158.3 | 41.6 | 0.263 | +0.411408974205 | +0.411408974205 (parallel_probe.json, 12w) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d8.json` | 9591 | 158.7 | 41.7 | 0.263 | +0.429750873452 | unchecked; an earlier value +0.429750873452 (parallel_probe.json, 12w), not a reference | (0.00e+00) | ok |
| `dir_ic0.00_h13_s0_draw_d9.json` | 9585 | 157.4 | 40.9 | 0.260 | +0.468890474761 | unchecked; an earlier value +0.468890474761 (parallel_probe.json, 12w), not a reference | (0.00e+00) | ok |
| `dir_ic0.00_h13_s0_draw_d10.json` | 9581 | 158.2 | 41.6 | 0.263 | +0.487330711508 | unchecked (no reference) | n/a | ok |
| `dir_ic0.00_h13_s0_draw_d11.json` | 9577 | 158.2 | 41.7 | 0.263 | +0.419102513609 | unchecked (no reference) | n/a | ok |
| `dir_ic0.00_h13_s0_draw_d12.json` | 9580 | 158.0 | 41.5 | 0.263 | +0.378572520848 | unchecked (no reference) | n/a | ok |
| `dir_ic0.00_h13_s0_draw_d13.json` | 9590 | 158.5 | 41.7 | 0.263 | +0.391466769495 | unchecked (no reference) | n/a | ok |
| `dir_ic0.00_h13_s0_draw_d14.json` | 9574 | 157.9 | 41.7 | 0.264 | +0.455113299951 | unchecked (no reference) | n/a | ok |
| `dir_ic0.00_h13_s0_draw_d15.json` | 9588 | 157.3 | 40.6 | 0.258 | +0.437565664734 | unchecked (no reference) | n/a | ok |

- Wall 301 s. Load 1-min before 1.07, peak 16.64, after 16.52. Lowest MemAvailable 20.0 GB.
- Threads of the workers in state R, mean over samples 8.37 (max 16); in D 7.31. Threads seen 80.

| worker pid | runs | CPU/wall, runs | CPU/wall, with inputs | run CPU (s) | run wall (s) | inputs CPU (s) | inputs wall (s) | threads before first run | max threads |
|---|---|---|---|---|---|---|---|---|---|
| 9574 | 1 | 0.264 | 0.526 | 41.7 | 157.9 | 114.7 | 139.7 | 4 | 5 |
| 9577 | 1 | 0.263 | 0.526 | 41.7 | 158.2 | 114.8 | 139.4 | 4 | 5 |
| 9578 | 1 | 0.263 | 0.524 | 41.6 | 158.3 | 114.1 | 138.8 | 4 | 5 |
| 9579 | 1 | 0.262 | 0.523 | 41.3 | 157.8 | 113.8 | 138.6 | 4 | 5 |
| 9580 | 1 | 0.263 | 0.526 | 41.5 | 158.0 | 114.8 | 139.4 | 4 | 5 |
| 9581 | 1 | 0.263 | 0.525 | 41.6 | 158.2 | 114.6 | 139.2 | 4 | 5 |
| 9582 | 1 | 0.262 | 0.523 | 41.4 | 158.3 | 114.0 | 138.6 | 4 | 5 |
| 9583 | 1 | 0.262 | 0.523 | 41.5 | 158.2 | 113.4 | 138.0 | 4 | 5 |
| 9584 | 1 | 0.260 | 0.522 | 41.0 | 157.4 | 113.1 | 137.7 | 4 | 5 |
| 9585 | 1 | 0.260 | 0.523 | 40.9 | 157.4 | 114.1 | 138.8 | 4 | 5 |
| 9586 | 1 | 0.264 | 0.523 | 41.8 | 158.2 | 112.9 | 137.8 | 4 | 5 |
| 9587 | 1 | 0.263 | 0.522 | 41.5 | 158.2 | 112.6 | 137.4 | 4 | 5 |
| 9588 | 1 | 0.258 | 0.524 | 40.6 | 157.3 | 115.2 | 139.8 | 4 | 5 |
| 9589 | 1 | 0.261 | 0.523 | 41.2 | 157.6 | 113.2 | 137.9 | 4 | 5 |
| 9590 | 1 | 0.263 | 0.525 | 41.7 | 158.5 | 114.8 | 139.6 | 4 | 5 |
| 9591 | 1 | 0.263 | 0.524 | 41.7 | 158.7 | 114.2 | 138.8 | 4 | 5 |

| thread name (grouped) | processes | threads a process (mean, max) | CPU (s) | share R | share D | known pool |
|---|---|---|---|---|---|---|
| `python3 (main)` | 16 | 1.0, 1 | 2499.9 | 53.0% | 46.2% |  |
| `python3` | 16 | 3.0, 3 | 1.8 | 0.0% | 0.0% |  |
| `jemalloc_bg_thd` | 16 | 1.0, 1 | 0.0 | 0.0% | 0.0% | jemalloc's background thread |

## A worker's pool variables and `threadpool_info()`

```
{
 "OMP_NUM_THREADS": "1",
 "OPENBLAS_NUM_THREADS": "1",
 "MKL_NUM_THREADS": "1",
 "RAYON_NUM_THREADS": "1",
 "POLARS_MAX_THREADS": "unset",
 "NUMEXPR_NUM_THREADS": "unset",
 "NUMBA_NUM_THREADS": "unset",
 "VECLIB_MAXIMUM_THREADS": "unset"
}
[
 {
  "user_api": "blas",
  "internal_api": "openblas",
  "num_threads": 1,
  "prefix": "libscipy_openblas",
  "filepath": "numpy.libs/libscipy_openblas64_-f48b354e.so",
  "version": "0.3.34.106.0",
  "threading_layer": "pthreads",
  "architecture": "Haswell"
 },
 {
  "user_api": "blas",
  "internal_api": "openblas",
  "num_threads": 1,
  "prefix": "libscipy_openblas",
  "filepath": "scipy.libs/libscipy_openblas-5f890258.so",
  "version": "0.3.31.dev",
  "threading_layer": "pthreads",
  "architecture": "Haswell"
 },
 {
  "user_api": "blas",
  "internal_api": "openblas",
  "num_threads": 1,
  "prefix": "libopenblas",
  "filepath": "scs.libs/libopenblas-r0-11edc3fa.3.15.so",
  "version": "0.3.15",
  "threading_layer": "disabled",
  "architecture": "Prescott"
 }
]
```

Shared objects mapped in that worker whose bytes hold a pool marker (`OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`, `RAYON_NUM_THREADS`, `POLARS_MAX_THREADS`, `NUMEXPR_NUM_THREADS`, `NUMBA_NUM_THREADS`, `VECLIB_MAXIMUM_THREADS`, `rayon-core`, `faer`):

- `clarabel/clarabel.abi3.so`: `RAYON_NUM_THREADS`, `rayon-core`, `faer`
- `numpy.libs/libscipy_openblas64_-f48b354e.so`: `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`
- `pyarrow/lib.cpython-312-x86_64-linux-gnu.so`: `OMP_NUM_THREADS`
- `pyarrow/libarrow.so.2500`: `OMP_NUM_THREADS`
- `scipy.libs/libscipy_openblas-5f890258.so`: `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`
- `scipy/fft/_duccfft/pyduccfft.cpython-312-x86_64-linux-gnu.so`: `OMP_NUM_THREADS`
- `scs.libs/libopenblas-r0-11edc3fa.3.15.so`: `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`

## Answers (measurements only)

- (i) More than one core a run (CPU/wall above 1.2)? **no**; per-worker CPU/wall over its runs from 0.258 to 0.356.
- (ii) CPU seconds in main threads 2621.6; in every other thread 1.8. Other threads with CPU: batch S `python3` 0.1 s (up to 3 a process, R 0%); batch P `python3` 1.8 s (up to 3 a process, R 0%).
- (iii) Mean threads of the workers in R: batch S 0.54, batch P 8.37; in D: batch S 0.45, batch P 7.31 (against the load in the batch lines above).
- (iv) A quiet serial run: 85.6 s, 83.9 s; task 102's serial 255.6 s; task 103's 8-worker mean 139.6 s.
