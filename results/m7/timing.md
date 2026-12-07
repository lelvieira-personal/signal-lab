# M7-2b timing: `run_experiment` against `run_pilot_cell` (HANDOFF task 111 step 3)

One cell, `region-xs_ic0.35_h13_s15`, in one process at one thread (`{'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'RAYON_NUM_THREADS': '1'}`). A diagnostic: nothing is fixed here. Exclusive wall seconds by category (a wrapped call's time less the wrapped calls inside it; `other` is what no wrapper covers). The inputs were built once, in 135.6 s, and handed to every run.

| category | `run_experiment_first` | `run_pilot_cell` | `run_experiment_second` |
|---|---|---|---|
| inputs | 0.0 (0) | 0.0 (0) | 0.0 (0) |
| rule_scores_and_build | 0.0 (3) | 0.0 (2) | 0.0 (3) |
| rule_solves | 21.4 (822) | 18.4 (822) | 18.3 (822) |
| engine | 1.9 (1) | 1.8 (1) | 1.9 (1) |
| exposure_map | 2.2 (6571) | 1.6 (4929) | 2.2 (6571) |
| reports_and_artifacts | 2.5 (3) | 2.7 (3) | 2.7 (3) |
| other | 0.3 (0) | 0.4 (0) | 0.2 (0) |
| **total** | **28.3** | **24.8** | **25.3** |
| gap to reference | 0 | 0 | 0 |

Seconds (calls). `run_experiment_first` ran before the pilot and `run_experiment_second` after it, so the universe's covariance cache is cold only in the first.

## cProfile of a further `run_experiment` run (44.5 s under the profiler; gap 0), top 25 by cumulative time

| function | calls | tottime | cumtime |
|---|---|---|---|
| `scripts/m7_gate.py:524(experiment_run)` | 1 | 0.0 | 44.5 |
| `src/signal_lab/harness/experiment.py:305(run_experiment)` | 1 | 0.0 | 44.5 |
| `src/signal_lab/harness/engine.py:229(run_walk_forward)` | 1 | 0.1 | 37.5 |
| `src/signal_lab/harness/engine.py:186(<lambda>)` | 822 | 0.0 | 31.7 |
| `src/signal_lab/portfolio/phase2.py:186(__call__)` | 822 | 0.1 | 31.7 |
| `src/signal_lab/portfolio/rebalance.py:221(step)` | 822 | 0.0 | 26.8 |
| `src/signal_lab/portfolio/long_only.py:810(solve)` | 822 | 0.0 | 25.5 |
| `src/signal_lab/portfolio/long_only.py:776(_run_or_minimum_te)` | 824 | 0.0 | 24.5 |
| `src/signal_lab/portfolio/long_only.py:638(_run)` | 824 | 0.1 | 24.5 |
| `src/signal_lab/portfolio/long_only.py:380(solve_cvxpy)` | 824 | 0.0 | 24.4 |
| `src/signal_lab/portfolio/long_only.py:347(_solve_with_chain)` | 824 | 0.0 | 22.8 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/problems/problem.py:591(solve)` | 824 | 0.0 | 22.8 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/problems/problem.py:956(_solve)` | 824 | 0.0 | 22.8 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/problems/problem.py:703(get_problem_data)` | 824 | 0.0 | 13.0 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/reductions/chain.py:75(apply)` | 824 | 0.0 | 12.1 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/reductions/solvers/solving_chain.py:518(solve_via_data)` | 824 | 0.0 | 9.4 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/reductions/solvers/conic_solvers/clarabel_conif.py:193(solve_via_data)` | 824 | 0.0 | 9.4 |
| `~:0(<method 'solve' of 'builtins.DefaultSolver' objects>)` | 824 | 8.0 | 8.0 |
| `src/signal_lab/portfolio/phase2.py:255(reports)` | 1 | 0.0 | 6.7 |
| `src/signal_lab/portfolio/reports.py:141(run_reports)` | 1 | 0.0 | 6.6 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/reductions/dcp2cone/cone_matrix_stuffing.py:368(apply)` | 824 | 0.0 | 5.2 |
| `src/signal_lab/portfolio/phase2.py:166(alpha_at)` | 821 | 0.0 | 3.3 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/utilities/performance_utils.py:74(_compute_once)` | 1299030 | 0.8 | 3.2 |
| `/home/lelvieira/.venvs/signal-lab/lib/python3.12/site-packages/cvxpy/reductions/solvers/conic_solvers/conic_solver.py:366(apply)` | 824 | 0.0 | 3.1 |
| `src/signal_lab/characteristics/exposures.py:252(at)` | 4107 | 0.0 | 3.1 |

- Total 258.6 s. Load before: `1.15 1.13 0.72 1/454 45576`; after: `1.04 1.10 0.82 1/429 45667`.

## Where the extra seconds go

(written by hand from the table above; see the receipt of HANDOFF task 111)
