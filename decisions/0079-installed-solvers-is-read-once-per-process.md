# 0079 -- `cp.installed_solvers()` is read once per process in `portfolio/long_only.py`, if no number moves

**Status:** DELEGATED RULING 2026-12-06 by Cowork (afternoon review), under `decisions/0069` items 3 and 4. Acts on HANDOFF task 111's timing diagnostic (`results/m7/timing.md`, commit `af61eb9`). It touches a number-making path (`src/signal_lab/portfolio/long_only.py`), so it is **Review pending:** HANDOFF task 113's step 1 (a fresh Opus session that did not make it) reviews it, and its reviewer line goes below. Nothing builds on it before that line.

**Delegated ruling, 2026-12-06, Cowork review**

*The question.* Task 111 profiled one phase-2 cell (`region-xs_ic0.35_h13_s15`, one process, one thread): of about 190 s, about 142 s is `cvxpy.installed_solvers()`, called by `_solve_with_chain` (`portfolio/long_only.py` l. 347) before each of the 824 solves; each call re-probes the uninstalled solver packages across `sys.path` (161,504 `stat` calls on the WSL filesystems). Only about 25 s is `Problem.solve`. How should the repeated probe go?

*Options.* (a) Read the list once per process: a module-level helper, `functools.lru_cache(maxsize=1)` around `frozenset(cp.installed_solvers())`, used in place of the call at l. 347; the chain, its order, the solver called and the error text (`"<name>: not installed"`) stay as they are. (b) Read it once at import of `long_only`: the same effect, but it imports cvxpy at import time, which the module now defers to the call. (c) Drop the check and let `problem.solve(solver=name)` raise for an absent solver: changes the error path and its text, so a refusal reads differently.

*Choice.* (a).

*Basis.* First principles: `installed_solvers()` is a function of the importable packages, which do not change inside one lab process (no lab code installs a package at run time); with the same set, the chain tries the same solvers in the same order, so every solve calls the same solver with the same problem and every number is bit-identical. (a) keeps cvxpy's deferred import and the error text, which (b) and (c) do not. `decisions/0048` and `0078` set the reference for a change near the solver: the goldens and the pilot's reference gap; this ruling uses that same test.

*Numbers it can move.* None. If any golden, any reference gap or any recorded number moves under it, the basis is false: the change is reverted, not re-recorded.

*What would reverse it.* A moved number (above); or a lab process that installs or removes a solver package while it runs (none does today).

*Not decided here.* The solver chain (`params/constraints.yaml` `solver` block, the owner's), any solver option, any thread setting (`0078`).
