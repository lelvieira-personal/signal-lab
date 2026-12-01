# The thread probe (HANDOFF task 105, decisions/0048, 0076)

Duration directional, planted IC 0, h 13, the 0070 defaults; through `run_pilot_cell` unchanged, in spawned one-thread workers (task 103's runner). The parent read `/proc/<pid>/task/*/{comm,stat}` and `/proc/loadavg` every 2 s; a run's CPU is `getrusage(RUSAGE_SELF)` (all threads of the worker) around it. Names, counts, seconds and net IRs only; planted data; nothing in the results store; no run file kept.

## Batch S, 1 worker(s)

| run | pid | seconds | CPU (s) | CPU/wall | net IR | reference | gap | lookahead |
|---|---|---|---|---|---|---|---|---|
| `dir_ic0.00_h13_s0_twin.json` | 5826 | 320.1 | 1330.3 | 4.156 | +0.488827034701 | +0.488827034701 (probe.json) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s5_twin.json` | 5826 | 260.1 | 1131.6 | 4.350 | -0.220737258667 | -0.220737258667 (probe.json) | 0.00e+00 | ok |

- Wall 682 s. Load 1-min before 1.75, peak 10.14, after 5.07. Lowest MemAvailable 28.5 GB.
- Threads of the workers in state R, mean over samples 5.54 (max 21); in D 0.22. Threads seen 36.

| worker pid | runs | CPU/wall, runs | CPU/wall, with inputs | run CPU (s) | run wall (s) | inputs CPU (s) | inputs wall (s) | threads before first run | max threads |
|---|---|---|---|---|---|---|---|---|---|
| 5826 | 2 | 4.243 | 3.707 | 2461.8 | 580.2 | 60.6 | 100.4 | 4 | 36 |

| thread name (grouped) | processes | threads a process (mean, max) | CPU (s) | share R | share D | known pool |
|---|---|---|---|---|---|---|
| `python3` | 1 | 34.0, 34 | 2396.6 | 19.2% | 0.0% |  |
| `python3 (main)` | 1 | 1.0, 1 | 125.3 | 18.8% | 22.4% |  |
| `jemalloc_bg_thd` | 1 | 1.0, 1 | 0.0 | 0.0% | 0.0% | jemalloc's background thread |

## Batch P, 8 worker(s)

| run | pid | seconds | CPU (s) | CPU/wall | net IR | reference | gap | lookahead |
|---|---|---|---|---|---|---|---|---|
| `dir_ic0.00_h13_s0_draw_d0.json` | 6131 | 138.1 | 253.5 | 1.836 | +0.411602832539 | +0.411602832539 (probe.json) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d1.json` | 6137 | 137.9 | 256.1 | 1.857 | +0.372895597488 | +0.372895597488 (probe.json) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d2.json` | 6134 | 142.0 | 277.8 | 1.957 | +0.377133476664 | +0.377133476664 (probe.json) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d3.json` | 6136 | 137.1 | 246.6 | 1.798 | +0.479416755155 | +0.479416755155 (probe.json) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d4.json` | 6135 | 135.7 | 238.6 | 1.759 | +0.490935699145 | +0.490935699145 (parallel_probe.json, 8w) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d5.json` | 6139 | 137.0 | 247.3 | 1.805 | +0.208692474722 | +0.208692474722 (parallel_probe.json, 8w) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d6.json` | 6138 | 135.7 | 241.2 | 1.778 | +0.457982638651 | +0.457982638651 (parallel_probe.json, 12w) | 0.00e+00 | ok |
| `dir_ic0.00_h13_s0_draw_d7.json` | 6140 | 139.2 | 259.0 | 1.860 | +0.411408974205 | +0.411408974205 (parallel_probe.json, 12w) | 0.00e+00 | ok |

- Wall 236 s. Load 1-min before 5.07, peak 70.71, after 35.03. Lowest MemAvailable 24.4 GB.
- Threads of the workers in state R, mean over samples 28.22 (max 156); in D 2.25. Threads seen 288.

| worker pid | runs | CPU/wall, runs | CPU/wall, with inputs | run CPU (s) | run wall (s) | inputs CPU (s) | inputs wall (s) | threads before first run | max threads |
|---|---|---|---|---|---|---|---|---|---|
| 6131 | 1 | 1.836 | 1.414 | 253.5 | 138.1 | 71.9 | 92.1 | 4 | 36 |
| 6134 | 1 | 1.957 | 1.494 | 277.8 | 142.0 | 71.9 | 92.1 | 4 | 36 |
| 6135 | 1 | 1.759 | 1.363 | 238.6 | 135.7 | 72.6 | 92.6 | 4 | 36 |
| 6136 | 1 | 1.798 | 1.388 | 246.6 | 137.1 | 72.4 | 92.6 | 4 | 36 |
| 6137 | 1 | 1.857 | 1.426 | 256.1 | 137.9 | 72.0 | 92.1 | 4 | 36 |
| 6138 | 1 | 1.778 | 1.373 | 241.2 | 135.7 | 72.8 | 93.0 | 4 | 36 |
| 6139 | 1 | 1.805 | 1.392 | 247.3 | 137.0 | 72.6 | 92.9 | 4 | 36 |
| 6140 | 1 | 1.860 | 1.427 | 259.0 | 139.2 | 72.5 | 93.0 | 4 | 36 |

| thread name (grouped) | processes | threads a process (mean, max) | CPU (s) | share R | share D | known pool |
|---|---|---|---|---|---|---|
| `python3` | 8 | 34.0, 34 | 1642.4 | 16.2% | 0.0% |  |
| `python3 (main)` | 8 | 1.0, 1 | 960.5 | 55.9% | 28.6% |  |
| `jemalloc_bg_thd` | 8 | 1.0, 1 | 0.0 | 0.0% | 0.0% | jemalloc's background thread |

## A worker's pool variables and `threadpool_info()`

```
{
 "OMP_NUM_THREADS": "1",
 "OPENBLAS_NUM_THREADS": "1",
 "MKL_NUM_THREADS": "1",
 "RAYON_NUM_THREADS": "unset",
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

- (i) More than one core a run (CPU/wall above 1.2)? **yes**; per-worker CPU/wall over its runs from 1.759 to 4.243.
- (ii) CPU seconds in main threads 1085.9; in every other thread 4039.1. Other threads with CPU: batch S `python3` 2396.6 s (up to 34 a process, R 19%); batch P `python3` 1642.4 s (up to 34 a process, R 16%).
- (iii) Mean threads of the workers in R: batch S 5.54, batch P 28.22; in D: batch S 0.22, batch P 2.25 (against the load in the batch lines above).
- (iv) A quiet serial run: 320.1 s, 260.1 s; task 102's serial 255.6 s; task 103's 8-worker mean 139.6 s.
