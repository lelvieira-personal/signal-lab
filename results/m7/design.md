# M7 -- the build tasks, for Cowork to transcribe (`decisions/0077`, HANDOFF task 104)

Three tasks, in order, one check each. Each follows `decisions/0077`; its step 1 in the first task is the `0069` item 4 review of that record. No task runs a registered hypothesis on real data: the first real-data audit is M8, the owner's. The reference throughout is `results/audit/A-20261120-171852/cells.csv` (the acceptance run, `decisions/0074`), cells `region-xs_ic0.35_h13_s15`, `region-xs_ic0.35_h13_s15_baseline`, `region-xs_ic0.00_h13_s15`, `region-xs_ic0.00_h13_s15_baseline` ("the four cells"). Runtimes are guesses, on 255 to 282 s a run at one thread (tasks 99, 100).

---

### M7-1. Review `decisions/0077`; extract the phase-2 run inputs from the pilot into `harness/phase2_inputs.py`; reproduce the four cells; then push

Lane 2: `src/signal_lab/harness/phase2_inputs.py` (new), `src/signal_lab/audit/pilot.py` (imports only), `scripts/m7_gate.py` (new), `build.mk` (a `m7-gate` target), `tests/test_phase2_inputs.py` (new), a report under `results/m7/`. Nothing under `params/`, `vetoes/` or `SUBSTRATE.md`; no hypothesis runs; nothing in the leaderboard store. Model: Opus (step 1 is a `0069` item 4 review).

**0. Check.** Task 104's receipt is in `## Done`; `git status --short` shows ` M HANDOFF.md` at most; `decisions/0077-*.md` and `results/m7/design.md` are committed. Anything else: stop.

**1. Review `decisions/0077`** (a fresh session that did not write it): read Q1 to Q5 against the code they cite (`audit/pilot.py`, `harness/experiment.py`, `harness/engine.py`, `portfolio/phase2.py`, `portfolio/alpha.py`, `loaders/base.py`) and `0069` item 2. Write the reviewer's line under the record's status (agrees, or disagrees with the point and the reason) and commit the record alone (`records: decisions/0077 reviewer line (HANDOFF task M7-1)`). A disagreement one round does not settle: stop; it goes to the owner with both positions.

**2. Build.** Move out of `audit/pilot.py`, unchanged in behaviour: `RowedUniverse`, `overlay_scalars`, `factor_covariance`, and the part of `build_inputs` that builds the rowed sets, the overlay, the duration and region factors and their `sigma` (as `Phase2Inputs`, the fields `PilotInputs` has now). `audit/pilot.py` imports them (`PilotInputs` may stay a name for `Phase2Inputs`). Add a builder `phase2_run_setup(params)` that returns the universe (`bloomberg_universe` wrapped in `RowedUniverse`), the cost model (`audit_cost_model`, multiplier 1), the resolved shadow form, coefficient, overlay, rebalance day and cash instrument, exactly as `run_pilot_cell` resolves them for a default cell. `scripts/m7_gate.py --part extract` runs the four cells through `run_pilot_cell` on the moved code. No other behaviour changes.

**3. Gate.** `make m7-gate ARGS="--part extract"`. Expected: rc 0; each of the four cells' `net_ir` equal to its row in the reference to 1e-9; `lookahead_passed` true on all four; `results/m7/gate_extract.md` and `.json` (the four values, their gaps, the seconds, the load before and after).

**4. Tests, check, commit, receipt, push.** New tests: the moved functions return the same frames as before on the synthetic universe (`audit.universe.synthetic_universe`); `phase2_run_setup` resolves the same settings as `run_pilot_cell` for a default cell. No existing test or golden edited. `make lint` clean; `scripts/unattended.sh check-scoped` rc 0. Commit citing `HANDOFF task M7-1, decisions/0077, decisions/0059`; receipt; `git push origin main`.

**Stop conditions:** step 0 differs; the review disagrees and one round does not settle it; a cell differs from its reference by more than 1e-9; a lookahead failure; an existing test or golden moves; the check fails twice on the same cause; a task-named command is denied; the push is rejected.

**Not in this task:** the module contract, `build_weight_rule`, any signal module; any change to the rule, the engine or the costs; params; M8.

Expected (a guess): review 20 minutes; build 30 to 45 minutes; the gate about 20 minutes (4 runs plus inputs about 2 minutes); check-scoped 5 to 10 minutes: 1.5 to 2 hours, $5 to $10 on Opus.

---

### M7-2. The module contract and the wiring: `signals/__init__.py`, `build_weight_rule` and `run_experiment` for a phase-2 hypothesis, the usage rows and the E artifacts; a planted test module through `run_experiment` reproduces the four cells; then push

Lane 2: `src/signal_lab/signals/__init__.py`, `src/signal_lab/harness/experiment.py`, `src/signal_lab/harness/phase2_inputs.py`, `scripts/m7_gate.py` (`--part wiring`), `tests/test_signals_contract.py` (new), `tests/test_experiment.py` (only the assertion that `SIGNAL_MODULES` is empty and the test that `build_weight_rule` raises `OptimiserMissing`, which the 2026-11-05 addendum item 3 of `decisions/0059` kept until M7), a report under `results/m7/`. Nothing under `params/`, `vetoes/` or `SUBSTRATE.md`; no registered hypothesis runs. Model: Sonnet.

**0. Check.** M7-1's receipt in `## Done` with no stop; the reviewer's line in `decisions/0077` agrees; `git status --short` shows ` M HANDOFF.md` at most. Anything else: stop.

**1. Build** as `decisions/0077` Q1 to Q3 rule:
- `signals/__init__.py`: `SignalInputs`, `SignalScores`, `SignalSpec` (the function, the axis's groups, a `pending_owner` text or None), `REGISTRY` (empty: no real module in this task). `harness.experiment.SIGNAL_MODULES` is `REGISTRY`; `resolve_signal_module` raises `SignalModuleMissing` for a missing name and for a spec with `pending_owner` set, quoting the text.
- `build_weight_rule(hypothesis, snapshot, params, inputs=None, modules=None)`: resolves the module (or `modules`' entry, for tests and the gate), refuses `expected_expression: both` with the two-tests message, calls the module on the universe's rebalance dates, enforces the holdout on the returned index, applies the direction sign once, reindexes `sigma` to the scores' columns, and returns a `Phase2Rule` on the `0070` defaults with `hypothesis_id`, `scope`, `group_by` and `horizon_range()`. `OptimiserMissing` is no longer raised by it.
- `run_experiment`: for a phase-2 hypothesis, the engine on the universe's `engine_panel()` clipped to the last score date and `benchmark_weekly`, the `ExposureMap` as exposure rule, `rebalance_day` and the cash instrument as the pilot passes them; refuses a caller `panel` whose `snapshot_id` is not the universe's; `RunContext.parameter_usage` and `observation_usage` as Q3; the artifacts `active_exposure`, `tracking_variance`, `transfer_by_view` and the metrics `transfer`, `equity_tracking_variance_share` as Q3.
- `scripts/m7_gate.py --part wiring`: a planted module (in the script, registered through `modules=`, never in `REGISTRY`) that returns `plant_axis_signal`'s score for a cell as its `scores`, run through `run_experiment` with a stand-in hypothesis object (`H-TEST-0000`, region, cross-sectional, `horizon_weeks: 13`, positive) on the four cells. Nothing is written to the leaderboard store.

**2. Gate.** `make m7-gate ARGS="--part wiring"`. Expected: rc 0; each of the four cells' net IR through `run_experiment` equal to its reference to 1e-9; `lookahead` passes on all four with the module's observation rows present; the three artifacts and two metrics present; `results/m7/gate_wiring.md` and `.json`.

**3. Tests, check, commit, receipt, push.** New tests (`decisions/0077` Q5, on synthetic panels): a module that returns a date on or after `HOLDOUT_START` is refused; the rule, not the module, standardises (a scores frame and the same frame times a positive constant give the same views, so a module's own scaling cannot reach the alpha); the direction sign (a `negative` hypothesis reverses the alpha); `pending_owner` raises `SignalModuleMissing` with its text; `both` is refused; `veto_lookahead` passes on an honest planted run and fails on one observation row with `knowledge_date` after `used_on_date`; the artifacts and metrics are present; a caller panel of another snapshot is refused. `make lint` clean; `scripts/unattended.sh check-scoped` rc 0. Commit citing `HANDOFF task M7-2, decisions/0077, decisions/0059`; receipt; `git push origin main`.

**Stop conditions:** step 0 differs; a cell differs by more than 1e-9; a lookahead failure on an honest run; a test outside the two named in `tests/test_experiment.py` or a golden moves; the check fails twice on the same cause; a task-named command is denied; the push is rejected.

**Not in this task:** any real signal module; any registered hypothesis's run; params; the search gate; M8.

Expected (a guess): build 45 to 75 minutes; the gate about 20 minutes; check-scoped 5 to 10 minutes: 1.5 to 2 hours, $3 to $6 on Sonnet.

---

### M7-3. The modules for H-2026-0009 (trend) and H-2026-0001 (growth surprise), behind `pending_owner`; synthetic tests only; then push

Lane 2: `src/signal_lab/signals/trend.py`, `src/signal_lab/signals/growth.py`, `src/signal_lab/signals/__init__.py` (two registry entries), `tests/test_signals_trend.py`, `tests/test_signals_growth.py`. Nothing under `params/`, `vetoes/`, `SUBSTRATE.md` or `hypotheses/`; no run on real data; nothing in the store. Model: Sonnet.

**0. Check.** M7-2's receipt in `## Done` with no stop; `git status --short` shows ` M HANDOFF.md` at most. If the owner has ruled any of `decisions/0077` "For the owner" items 1, 2 or 4, the ruling is recorded under that record: build to it, and set `pending_owner` to None for a hypothesis whose items are all ruled. Anything else: stop.

**1. Build** as `decisions/0077` Q1 and Q4 rule:
- `trend.multi_horizon_price_trend_1_3_12m`: per index of the file (SPXT, MXEUG, NDDUUK, NDDUJN, M1EF), the trailing 4, 13 and 52-week total returns from the weekly levels to `t`, combined by For the owner item 2 (default (b): each divided by its trailing volatility times `sqrt(lookback)`, then the mean; the volatility window is the 52 weeks to `t` and is reported as `parameter_usage` rows `trendvol_H-2026-0009`); NaN before 52 weeks; Developed Europe the equal-weighted mean of MXEUG and NDDUUK (item 1, default (a)); groups US, Developed Europe, Japan, EM. `LUACTRUU` is not read. `pending_owner`: "decisions/0077 For the owner items 1 and 2".
- `growth.growth_surprise_vs_trend_3m`: per country, `INTRGDP_..._D3M3ML3` from `macro.as_of(t)`; for the US also `MBCSCORE_SA` and the unemployment gap in the `D3M3ML3` form, the gap with a negative sign, combined by item 4 default (a) (each component's expanding, knowledge-dated standardisation, reported as `parameter_usage` rows `component_H-2026-0001`; equal weight); the 100-day staleness rule; Developed Europe the equal-weighted mean of EUR and GBP; groups US, Developed Europe, Japan. `pending_owner`: "decisions/0077 For the owner items 1 and 4".
- Both return `observation_usage` from what they read (`macro.usage_log` for JPMaQS; the price observations with their dates as knowledge dates).

**2. Tests** (synthetic panels only, `decisions/0077` Q5): scores equal hand-computed values to 1e-12; the truncation test on ten dates; a revision dated after `t` does not reach `t`'s score (growth); a stale component gives NaN at 101 days and a value at 99 (growth); the holdout refusal; the Developed Europe mean with one series missing; the `parameter_usage` rows' `fitted_through` never after `used_on_date`; `resolve_signal_module` raises `SignalModuleMissing` with the `pending_owner` text for both. `make lint` clean; `scripts/unattended.sh check-scoped` rc 0.

**3. Commit, receipt, push.** Commit citing `HANDOFF task M7-3, decisions/0077`; receipt (what each module reads, the defaults it carries, the `pending_owner` texts); `git push origin main`.

**Stop conditions:** step 0 differs; a test needs real data; an existing test or golden moves; the check fails twice on the same cause; a task-named command is denied; the push is rejected.

**Not in this task:** H-2026-0006 and H-2026-0011 (they wait on the owner: `decisions/0077` items 3 and 6); any edit to a hypothesis file; any real-data run; clearing a `pending_owner` without a recorded ruling; M8.

Expected (a guess): 60 to 90 minutes, $3 to $6 on Sonnet.
