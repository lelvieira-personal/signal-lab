# M7-2b timing: `run_experiment` against `run_pilot_cell` (HANDOFF task 111 step 3)

One cell, `region-xs_ic0.35_h13_s15`, in one process at one thread (`{'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'RAYON_NUM_THREADS': '1'}`). A diagnostic: nothing is fixed here. Exclusive wall seconds by category (a wrapped call's time less the wrapped calls inside it; `other` is what no wrapper covers). The inputs were built once, in 133.4 s, and handed to every run.

| category | `run_experiment_first` | `run_pilot_cell` | `run_experiment_second` |
|---|---|---|---|
| inputs | 0.0 (0) | 0.0 (0) | 0.0 (0) |
| rule_scores_and_build | 0.0 (3) | 0.0 (2) | 0.0 (3) |
| rule_solves | 181.9 (822) | 173.6 (822) | 185.8 (822) |
| engine | 1.9 (1) | 1.8 (1) | 1.9 (1) |
| exposure_map | 2.3 (6571) | 1.6 (4929) | 2.2 (6571) |
| reports_and_artifacts | 2.5 (3) | 2.6 (3) | 2.4 (3) |
| other | 0.1 (0) | 0.4 (0) | 0.2 (0) |
| **total** | **188.8** | **180.1** | **192.6** |
| gap to reference | 0 | 0 | 0 |

Seconds (calls). `run_experiment_first` ran before the pilot and `run_experiment_second` after it, so the universe's covariance cache is cold only in the first.

## cProfile of a further `run_experiment` run (189.7 s under the profiler; gap 0), top 25 by cumulative time

| function | calls | tottime | cumtime |
|---|---|---|---|
| `scripts/m7_gate.py:524(experiment_run)` | 1 | 0.0 | 189.7 |
| `src/signal_lab/harness/experiment.py:305(run_experiment)` | 1 | 0.0 | 189.7 |
| `src/signal_lab/harness/engine.py:229(run_walk_forward)` | 1 | 0.1 | 182.6 |
| `src/signal_lab/harness/engine.py:186(<lambda>)` | 822 | 0.0 | 176.7 |
| `src/signal_lab/portfolio/phase2.py:186(__call__)` | 822 | 0.1 | 176.7 |
| `src/signal_lab/portfolio/rebalance.py:221(step)` | 822 | 0.1 | 171.6 |
| `src/signal_lab/portfolio/long_only.py:793(solve)` | 822 | 0.0 | 170.3 |
| `src/signal_lab/portfolio/long_only.py:759(_run_or_minimum_te)` | 824 | 0.0 | 169.3 |
| `src/signal_lab/portfolio/long_only.py:621(_run)` | 824 | 0.1 | 169.2 |
| `src/signal_lab/portfolio/long_only.py:363(solve_cvxpy)` | 824 | 0.0 | 169.2 |
| `src/signal_lab/portfolio/long_only.py:330(_solve_with_chain)` | 824 | 0.0 | 167.4 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/reductions/solvers/defines.py:120(installed_solvers)` | 824 | 0.0 | 142.3 |
| `~:0(<built-in method fromkeys>)` | 825 | 0.0 | 142.3 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/reductions/solvers/defines.py:122(<genexpr>)` | 6592 | 0.1 | 142.3 |
| `<frozen importlib._bootstrap>:1240(_find_spec)` | 23072 | 0.3 | 140.8 |
| `<frozen importlib._bootstrap_external>:1524(find_spec)` | 23072 | 0.0 | 140.1 |
| `<frozen importlib._bootstrap_external>:1495(_get_spec)` | 23072 | 0.4 | 140.0 |
| `<frozen importlib._bootstrap_external>:1597(find_spec)` | 161504 | 1.7 | 139.5 |
| `<frozen importlib._bootstrap_external>:140(_path_stat)` | 161504 | 0.1 | 136.0 |
| `~:0(<built-in method posix.stat>)` | 161505 | 135.9 | 135.9 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/reductions/solvers/solver.py:114(is_installed)` | 28840 | 0.1 | 133.0 |
| `<frozen importlib._bootstrap>:1349(_find_and_load)` | 23896 | 0.2 | 132.7 |
| `<frozen importlib._bootstrap>:1304(_find_and_load_unlocked)` | 23896 | 0.1 | 131.8 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/problems/problem.py:591(solve)` | 824 | 0.0 | 25.0 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/problems/problem.py:956(_solve)` | 824 | 0.0 | 25.0 |

- Total 884.7 s. Load before: `0.73 0.94 0.89 1/433 33174`; after: `1.01 1.04 1.00 1/431 33530`.

## Where the extra seconds go

(written by hand from the table above; see the receipt of HANDOFF task 111)

In one process the two paths cost the same: 188.8 and 192.6 s through `run_experiment` against 180.1 s through `run_pilot_cell`, all three at gap 0. The 8 to 12 s between them is the `ExposureMap` as the engine's exposure rule (6,571 calls against 4,929, +0.6 s) and solve-to-solve variation inside `rule_solves` (+8 to 12 s over the same 822 solves), not a step `run_experiment` adds. So task 109's 50 to 80 extra seconds (145 to 173 s against task 107's 88 to 96 s) were between processes on different days, not in the code path: today the pilot path itself takes 180 s. Where the time goes in both is the profile: about 96% of a run is the solves, and of the solves' ~170 s only ~25 s is cvxpy's `Problem.solve`; ~142 s is `cvxpy.installed_solvers()`, which `portfolio.long_only._solve_with_chain` (l. 347) calls before every solve (824 calls, ~0.17 s each). It asks importlib whether each solver package is importable, and a package that is not installed is searched for afresh on every call across every `sys.path` entry: 161,504 `posix.stat` calls, 135.9 s, on a repository and venv reached through WSL's `/mnt/c` and `$HOME` filesystems, where a stat is slow and its cost varies with the host's file cache. That variation is the likely reason the same path ran at 88 to 96 s on 2026-12-03 and at 145 to 190 s since (a reading, not measured here). Fixable without moving a number: read `cp.installed_solvers()` once per process (a module-level cache in `long_only`), since the installed set cannot change during a run and the chain picks the same solver in the same order; expected saving about three quarters of a run. Not fixed here (task 111 step 3).
