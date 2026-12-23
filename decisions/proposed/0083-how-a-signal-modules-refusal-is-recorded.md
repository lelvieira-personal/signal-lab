# 0083 -- The pre-M8 wiring, part 2: how a signal module's refusal is recorded

**Status:** (d) 1 to 3 RULED by Cowork, 2026-12-22 (delegated ruling at the end; review pending, HANDOFF task 126); (d) 4 RULED by the owner, 2026-12-22 16:30 ET (last paragraph; OWNER-QUEUE L49 closed), not yet built. As written: PROPOSED by Claude Code (HANDOFF task 124). Delegated build choices are marked **Build choice** with their basis (`decisions/0069` item 3). What section (c) finds reserved to the owner (`0069` item 2, last line, and "every veto ... and the multiple-testing gate") is collected in section (d) 4 and goes to the owner with M8. Nothing here is applied.

Written 2026-12-21 by Claude Code (opus, nightly, HANDOFF task 124). **No code, no test, no run.** No vendor file, snapshot or secrets file was opened; nothing under `data/` was read.

Read for it: `decisions/0077` (all; above all the delegated rulings of 2026-12-18, 2026-12-19 and 2026-12-20 and their reviewer lines), `0069` items 1 and 2, `0034`; `SUBSTRATE.md` §5.6, §7, §9, §10, §12; `src/signal_lab/harness/experiment.py`, `harness/signal_inputs.py`, `harness/phase2_inputs.py` (its `raise`s), `harness/hypotheses.py` (`DataCheck`, `write_data_request`, `triage`), `harness/engine.py` (`to_run_context`), `harness/run_context.py`; `signals/__init__.py`, `signals/growth.py`, `signals/trend.py`; `loaders/jpmaqs.py` (`find_pull`, `filter_panel`, `qdf_to_vintage_frame`, `build_macro_panel`, `load_macro_with_counts`), `loaders/base.py` (`VintagePanel`), `loaders/holdout.py`; `scripts/nightly_cycle.py`; `results/store.py` (`record_run`, `list_runs`, `summary`); `scripts/digest.py`; `render/views.py`; `vetoes/registry.py` (`apply_vetoes`), `vetoes/rules.py` (`veto_coverage`, `veto_multiple_testing`, `_missing`); `stats/multiple_testing.py` (`gate`, `verdict_for`); `tests/test_experiment.py::test_every_blocked_status_is_distinct_and_specific`.

**Convention.** Line numbers are at `aba5049`. *Known* means the code says it; *unverified* means nobody has run it, and such a line is never a basis for a choice.

---

## The finding that frames the rest

The task's "Why" lists four conditions a module could raise on with honest real inputs: too few values for the burn-in, a stale component, every input excluded by the grade-3 rule, a holdout date. **In the code as it stands, the first three do not raise.** They are handled inside the module as missing values, as `decisions/0077` Q1 rules ("A component with no knowable value at `t` is NaN"):

- growth's 52-value minimum: `growth.py` l. 131 to 135, `live = (count >= MIN_COMPONENT_HISTORY) & ...`, the component is NaN where not live;
- the 100-day rule: `growth.py` l. 65 to 66 and l. 76 to 77 return `(nan, [], "stale")`, counted in `notes["dates_lost_by_series"]` (l. 100, 110, 175);
- grade 3: the loader drops grade >= 3 rows before the panel is built (`jpmaqs.py` l. 336 to 338), so `as_of` finds no row and the component is NaN with reason `absent` or `stale`;
- trend's 52-week requirement: `trend.py` l. 55 and l. 61 to 62 give NaN until 52 weekly returns exist.

Only the fourth (a holdout date) raises, and it is not a data condition (table, rows 3 and 4). So "should some refusals be recorded" splits into two different questions:

1. **Exceptions** (the table below): what the cycle does with them. Almost all are coding, wiring or integrity faults.
2. **Thin data** (NaN on many dates or groups): today that is not a refusal at all. The run completes, and whether it should count is the `coverage` veto's job (SUBSTRATE §10). That veto cannot do it yet, because no code fills its input (section (b), fact F4).

---

## (a) Every way a registered module or its input build can refuse today

Path: `scripts/nightly_cycle.py` l. 186 `run_experiment` -> `experiment.py` l. 343 `_phase2_build` -> l. 193 `resolve_signal_module` -> l. 206 `resolve_phase2_inputs` -> l. 220 `resolve_signal_inputs` -> l. 221 `spec.build` -> l. 222 to 227 checks -> l. 241 `Phase2Rule` -> l. 356 engine -> l. 384 reports. "Data" means it can happen on honest real inputs with correct code. "Fault" means it needs a coding error, a wiring mismatch, or a changed or broken file.

| # | Where (file, line) | Exception | Message (abridged) | Data or fault | Recorded today? |
|---|---|---|---|---|---|
| 1 | `growth.py` l. 94 to 95 | `ValueError` | `{SIGNAL}: no macro panel was handed in` | Fault. Since task 119 `build_signal_inputs` always builds `macro` for growth (`signal_inputs.py` l. 159 to 163). | No: loud stop |
| 2 | `trend.py` l. 70 to 71 | `ValueError` | `no weekly price levels were handed in` | Fault, as row 1 (`signal_inputs.py` l. 164 to 165) | No: loud stop |
| 3 | `trend.py` l. 72 to 74 | `ValueError` | `the weekly levels do not hold [...]` | Fault in practice. The universe panel lacks an index the module hard-codes. Triage checks `data_required` against the *snapshot* (`nightly_cycle.py` l. 121), but the run reads the *params-built universe* (`experiment.py` l. 206, 0077 reviewer of 2026-12-20). A gap between the two is a configuration mismatch, not missing data the owner can request. | No: loud stop |
| 4 | `growth.py` l. 97, `trend.py` l. 76; `experiment.py` l. 215, l. 224; `signal_inputs.py` l. 146, l. 149, l. 161 | `HoldoutViolation` (subclass of `Exception`, not `ValueError`: `holdout.py` l. 24) | `...: N date(s) on or after HOLDOUT_START ... no bypass` | Fault. Dates come from the universe, whose panel is the development window. The macro panel's knowledge dates are cut by the loader first (`jpmaqs.py` l. 324, l. 344). Reaching a module with a holdout date means a cut upstream failed. | No: loud stop |
| 5 | `experiment.py` l. 198 to 199 | `ValueError` | `expected_expression 'both' is two tests` | Fault (registration). The hypothesis file is wrong. | No: loud stop |
| 6 | `experiment.py` l. 200 to 204 | `ValueError` | `direction must be one of ...` | Fault (registration) | No: loud stop |
| 7 | `experiment.py` l. 222 to 223 | `ValueError` | `the module ... must return SignalScores` | Fault (module) | No: loud stop |
| 8 | `experiment.py` l. 180 to 182 (`_sigma_for`) | `OptimiserMissing` (`ExperimentBlocked`) | `sigma for the duration and region axes only` | A missing link, as designed | Yes: `blocked:no_optimiser` |
| 9 | `experiment.py` l. 116 to 127 | `SignalModuleMissing` (`ExperimentBlocked`) | `no signal module implements ...` / `waits on the owner` | A missing link, as designed | Yes: `blocked:no_signal_module` |
| 10 | `experiment.py` l. 146 (`ExposureMap.from_params`) | `ExposureMatrixMissing` (`ExperimentBlocked`) | `characteristic map` | A missing link, or an engine date with no store week within six days (0077 reviewer of 2026-12-03 (ii)) | Yes: `blocked:no_exposure_matrix` |
| 11 | `signal_inputs.py` l. 189 to 203 | `SignalInputsMismatch` (`ValueError`) | `the handed signal inputs do not match ...` | Fault (caller). Only handed inputs are checked; the cycle hands none. | No: loud stop |
| 12 | `phase2_inputs.py` l. 256, l. 269 | `ValueError` | the handed `Phase2Inputs` identity differs | Fault (caller), as row 11 | No: loud stop |
| 13 | `phase2_inputs.py` l. 117, l. 167 | `ValueError` | overlay form; benchmark equity column absent | Fault (params or universe build) | No: loud stop |
| 14 | `jpmaqs.py` l. 150, l. 165 (`find_pull`) | `RawPullMissing` | `no raw JPMaQS pull under ...; run make jpmaqs-pull` | **Data**: the lab does not hold the pull. Before M8 triage blocks first, so a synthetic snapshot never reaches it. On a real snapshot that lists the macro ids, it is reachable only if the raw pull was moved after the snapshot was built. | No: loud stop |
| 15 | `jpmaqs.py` l. 461 to 464 | `RuntimeError` | `does not match the sha256 in its pull manifest ... Refusing to load it` | Fault (integrity: the raw file changed) | No: loud stop |
| 16 | `jpmaqs.py` l. 186 (`filter_panel`) | `ValueError` | `N requested ticker(s) absent from the frame` | Vendor-side: the pull lacks a ticker its own manifest requested. An honest pull can do this, but the condition is the pull's defect, not the signal's, and the owner must see it. | No: loud stop |
| 17 | `jpmaqs.py` l. 228, l. 236, l. 250 | `ValueError` | missing metric column; non-finite `eop_lag`; valued row without `grading` | Vendor-side defect that SUBSTRATE §5.6 says to refuse ("a pull missing any of the three is refused") | No: loud stop |
| 18 | `jpmaqs.py` l. 244 | `NegativeLagCheckpoint` | `eop_lag below -92 days (decisions/0047 section 3); nothing is built` | Data, but a checkpoint the owner set (`0047`): it asks for a ruling, not for a recorded status | No: loud stop |
| 19 | `jpmaqs.py` l. 318 | `LoaderNotImplemented` | `grade_3 ... not implemented` | Fault (params) | No: loud stop |
| 20 | `base.py` l. 213 to 221 (`VintagePanel.__post_init__`) | `ValueError` | missing columns; knowledge before period end | Fault (loader) | No: loud stop |
| 21 | `phase2_inputs.py` l. 281 (`factor_covariance`, called by `rule.reports`, `experiment.py` l. 384) | `ValueError` | `no factor history at <date>` | Possibly data (an early date with no factor history), **unverified**. It fires after the engine has run. | No: loud stop, after the run's work is done |

Conditions that do **not** raise (the module returns NaN and counts it in `notes`): growth's burn-in, staleness, a short `D3M3ML3` window (`growth.py` l. 82 to 83, reason `short`), grade exclusion; trend's 52-week burn-in and a level older than six days (`trend.py` l. 85 to 87, `notes["dates_without_a_level_within_6_days"]`).

**Unverified:** what `Phase2Rule` and the engine do with a scores frame that is NaN in every cell. By `views.standardise` (`portfolio/views.py` l. 55 to 56), a missing score gives `z = 0.0`, so every view is zero and the run should complete with a book shaped by costs and the tracking-error penalty alone. Nobody has run it. Part 2 tests it (section (e), test T3).

---

## (b) Options

### What the code does now (the baseline every option changes)

- **F1. The cycle catches `ExperimentBlocked` only** (`nightly_cycle.py` l. 185 to 201). For that it writes one `runs` row: `status = exc.status`, `killed_by = status` without the `blocked:` prefix, no metrics, no verdicts (`store.record_run`, `store.py` l. 97 to 143). It also writes one `hypothesis_transitions` row (`pending -> pending`, the message cut to 200 characters). **Any other exception propagates out of `main`.** Rows already written that cycle stay (append-only). The rest of the ready loop does not run, and **the `blocked:data` rows of that cycle (l. 224 to 236, written after the loop) are lost too.**
- **F2. `blocked:data` has one meaning today**, from SUBSTRATE §7 and `decisions/0034`: a `data_required` series is absent from the snapshot. Triage decides it (`hypotheses.py` l. 621 to 622, l. 868 to 881) and writes a request to `data/requests/<id>.yaml` (`write_data_request`, l. 632 to 666). The cycle records it with `killed_by = "coverage"` (`nightly_cycle.py` l. 229), not `"data"`.
- **F3. How the digest and the leaderboard show these rows.** The digest counts `killed_by` not null as "Killed" and lists those rows under "What died and why" (`digest.py` l. 52, l. 62 to 75). Every `blocked:*` row is therefore listed as "died", and a `blocked:data` row shows "Stopped by coverage". A completed run that a veto killed has `killed_by` null (the cycle never sets it, `nightly_cycle.py` l. 203 to 211; the failure lives only in `verdicts`), so the digest's "Killed" count leaves it out. The leaderboard's `first_failed_veto` shows `killed_by` first (`render/views.py` l. 118 to 126), so a `blocked:data` row reads as a `coverage` failure there too. **A blocked hypothesis and a coverage-vetoed run already share a label.** This exists before any option here.
- **F4. The `coverage` veto has no input on a registered run.** It reads `RunContext.signal_availability` (`rules.py` l. 197 to 200). `to_run_context` does not set it (`engine.py` l. 446 to 457), and `run_experiment` does not either (`experiment.py` l. 369 to 381). So on every registered run today, `coverage` fails as a missing input (`_missing`, `params/vetoes.yaml evaluation.on_missing_input: fail`), whatever the module returned. The same is true of `multiple_testing`: it reads `romano_wolf` (`rules.py` l. 411 to 413), and no cycle code sets it.
- **F5. No code assembles the search's tests.** `stats.multiple_testing.gate` takes the statistic vector `t` and its shuffles `T0` from its caller, and `m = n_tests = t.shape[0]` (l. 481). Its only callers are `scripts/pilot_bar2.py` l. 177 (one statistic) and `measurement/fidelity.py` l. 185. So today no store status is counted or left out of `m`: **which runs count as tests is not yet written anywhere in code.** SUBSTRATE §9 says what it must be: "the joint distribution of all test statistics in a search ... one permutation shared by every hypothesis in each draw". `decisions/0045` sets g = 1 below 8 statistics.

### Option (i): keep the loud stop for every exception

- **Store:** unchanged (F1). No row for a refused hypothesis. Earlier rows of the cycle stay.
- **Digest:** `scripts/digest.py` reads the store, so it shows nothing for the refused hypothesis. The cycle exits non-zero with a traceback, which is what the caller's log and the morning review see.
- **Gate:** no row means no statistic, but the cycle did not complete, so no search runs that cycle. Nothing is silently dropped from `m`: the search waits until the fault is fixed.
- **Changes:** none to meaning. The one defect is F1's loss of the cycle's `blocked:data` rows, a recording-order bug that part 2 can fix without changing any status (section (e), step 2).

### Option (ii): a typed refusal for data conditions under a new status

A subclass, e.g. `SignalDataRefused(ExperimentBlocked)` with `status = "blocked:signal_data"`. Modules raise it for data conditions only; every other exception stays loud.

- **Store:** one `runs` row per refusal, `status = "blocked:signal_data"`, `killed_by = "signal_data"`, no metrics or verdicts, and a transition row with the message (F1's existing branch, unchanged code in the cycle).
- **Digest:** listed under "What died and why" as `signal_data` (F3). `test_every_blocked_status_is_distinct_and_specific` grows to four statuses.
- **Gate:** a blocked row has no statistic. Whatever later assembles `t` (F5) leaves it out of `m` unless it is told otherwise. Fewer tests in `m` lowers the stepdown's critical value for the rest, and below 8 switches g from 2 to 1 (`0045`). **A hypothesis could leave the search because its data are thin, and the remaining hypotheses would be gated against a smaller family.**
- **What it needs first:** a list of which conditions are "data". By (a), the only candidates are rows 14, 16, 18 and perhaps 21, and none is raised by a module. The module-level conditions are NaN, not exceptions. To use (ii), the modules would have to *start* raising on thin data, for example "no group live on any date". That is a new threshold on availability, which is the `coverage` veto's job (SUBSTRATE §10: "signal available for >= 80% of the estimation universe on >= 90% of dates").

### Option (iii): record data conditions as the existing `blocked:data`

- **Store:** as (ii), with `status = "blocked:data"`. Unless the code adds otherwise, no request is written, because only triage writes requests (`hypotheses.py` l. 632).
- **Digest:** indistinguishable from a series absent from the snapshot. With F3, both read "Stopped by coverage".
- **Gate:** as (ii): out of `m` unless told otherwise.
- **What it changes:** `blocked:data`'s meaning stops being "a series absent from the snapshot; a request is waiting on the owner" (§7, `0034`). It would also mean "the series is held, but the signal could not be computed". `0034`'s whole point is that `blocked:data` must not hide an error behind "patience". A held series that yields no score is exactly what it warns about: the owner would read "waiting for data" where nothing is waiting.

### Option (iv): no refusal for data; a thin run completes and the `coverage` veto judges it (added here)

Data conditions stay what the Q1 contract makes them: NaN plus counts. Every exception stays loud, as (i). The run completes and gets every verdict. `coverage` reads a `signal_availability` frame built from the module's scores (F4's gap closed), so a run whose signal is too thin fails `coverage` by its params threshold, recorded in `verdicts` like any other veto.

- **Store:** a `completed` row with metrics, all nine verdicts and artifacts. `coverage` passes or fails on a measurement rather than on a missing input.
- **Digest:** the run appears as completed. Its `coverage` failure shows in the verdicts, and on the leaderboard through `first_failed_veto`'s verdict order. The digest's "Killed" count misses it, which is F3's existing gap for every vetoed run.
- **Gate:** the run has a statistic (`net_ir_excess`) and its own verdicts. Whether a run vetoed by `coverage` still counts in `m` is the gate's question. It exists for every vetoed run whatever option is chosen here (F5).
- **What it needs:** (1) the loud-stop fixes of (i); (2) `RunContext.signal_availability` filled in `run_experiment` from `SignalScores`. Defining that frame for a grouped signal (the module scores *groups*; `coverage` reads *estimation-universe series*, `rules.py` l. 202 to 207) is a choice about what a `coverage` verdict means (section (c)).

---

## (c) Does the choice bear on what a verdict means once the search is open?

The test the task sets: does the option change which runs count as tests, which hypotheses can be killed or parked, or what a `blocked:` row tells the owner?

- **(i): No.** It records nothing new and changes no status, so no `blocked:` row changes meaning. A loud stop halts the cycle rather than dropping a hypothesis, so no run leaves the count without the review seeing it. The recording-order fix in part 2 only stops `blocked:data` rows being lost; it does not change what they say. **Delegated: Cowork rules it.**
- **(ii): Yes**, on two counts. It adds a status that removes a hypothesis from a cycle's tests, so it bears on the multiple-testing gate (reserved, `0069` item 2). It also needs a module-side availability threshold that would duplicate or pre-empt the `coverage` veto's threshold (reserved: "every veto and its threshold").
- **(iii): Yes.** It changes what `blocked:data` tells the owner (SUBSTRATE §7 and `0034`'s distinction), and it has the same gate effect as (ii).
- **(iv): Partly.** The loud-stop half is (i) and is delegated. The `coverage` half is reserved. Wiring a veto's input is not changing the threshold, but *how a grouped signal's availability maps onto the estimation universe* decides what a `coverage` pass or fail means for every registered hypothesis. It is also the first time `coverage` would read anything on a registered run (F4). **That half goes to the owner with M8** (`0069` item 2, "every veto ... and anything this record does not clearly delegate that would change what a verdict means once the search is open").

---

## (d) Recommendation

1. **Build choice (delegated): option (i) now, with part 2's recording-order fix and tests (section (e)).** Every exception that reaches the cycle stays a loud stop. No new `blocked:` status. `blocked:data` keeps its single §7 meaning. A data condition inside a module stays NaN plus `notes` counts, never an exception, as `0077` Q1 already rules.
   *Basis:* (a) shows that of 21 refusal paths, the module-level data conditions the task names do not raise, and every path that does raise is a fault, a missing link (already recorded), or a vendor or checkpoint condition (rows 14 to 18) that SUBSTRATE §5.6 and `0047` say to refuse and show to the owner. `0077` ruling (a) of 2026-12-18 holds on first principles: "a loud stop cannot be mistaken for a result, while a catch-all would record a coding error as a data gap". `0034` names the cost of the opposite error: an error filed as "waiting".
   *Numbers it can move:* none. No synthetic run changes (every real hypothesis triages `blocked:data` on `synthetic-v1`, task 116's receipt), and no golden or store row. The fix adds no status and moves no row's content.
   *What reverses it:* (1) an M8 dry run on real data that hits a row of table (a) marked "Fault" with honest inputs: the row was misclassified, and a typed refusal for that one condition is reconsidered; (2) the owner preferring that a thin hypothesis be parked out of the search rather than vetoed (then (ii), with his ruling on the gate); (3) row 21 turning out to fire on honest data at early dates (then it is a build bug in `reports`: the report skips a date with no factor history rather than raising; that is a delegated fix, not a status).
2. **Build choice (delegated): `HoldoutViolation` is never caught by the cycle, under any option.** *Basis:* SUBSTRATE §2 ("the loader refuses these dates; do not work around it") and §3. A recorded holdout refusal would be an append-only row whose existence says the holdout was touched. *Reversed only by* the owner's unlock (`0069` item 2).
3. **Build choice (delegated): the `SignalScores.notes` counts of a completed run are kept**, as a `notes` artifact. Counts only, as the contract says (`signals/__init__.py` l. 79), so the owner can see *why* a signal was thin without a new status. *Basis:* `0077` Q3 (frames into artifacts) and SUBSTRATE §11 (artifacts are regenerable; no column is added). *Numbers it can move:* none.
4. **For the owner, with M8 (not ruled here: `0069` item 2):**
   - **4a. The `coverage` veto's input on a registered run (option (iv)'s second half).** Today it fails on a missing input for every registered run (F4), so no registered run can pass all nine vetoes. *Options:* (a) a series is "available" at `t` when the group score of the view region carrying it is not NaN: the score's groups mapped to estimation-universe instruments by their `region` label, which is the map `_region_alpha` already uses; (b) availability measured on the module's input series (`notes` and `observation_usage`) rather than on its output; (c) a coverage measured over groups, not instruments, which changes the denominator SUBSTRATE §10 names. *Recommendation:* (a). It measures what the solver receives (a view or none) on the population SUBSTRATE §10 names, and it is computable from what the run holds. *What it moves:* every registered run's `coverage` verdict, from "missing input" to a measured fraction.
   - **4b. Whether a hypothesis that was blocked, or vetoed before `multiple_testing`, counts in the search's `m`.** This is the gate, not a recording question, and F5 shows nobody has written it yet. *Recommendation:* every hypothesis registered and released for the search counts in `m` whether or not it completed. A hypothesis that cannot produce a statistic holds the search for that family, rather than leaving the family. *Basis:* SUBSTRATE §3 ("the best observed IR is a maximum over draws") and §9: dropping a member after looking at whether its data sufficed is selection on an outcome of the data, and below 8 it changes g (`0045`).
   - **4c. F3: a `blocked:data` row's `killed_by = "coverage"`.** It makes "this series is not held" read as "this run failed the coverage veto" in the digest and the leaderboard. *Recommendation:* `killed_by = "data"` (the status without its prefix, as F1's branch does for every other `blocked:` status). It is named here rather than ruled because it changes what a row tells the owner once the search is open; it is a one-line change in the cycle. If the owner calls it clerical, Cowork may rule it.

**Where this leaves the 2026-12-18 and 2026-12-19 rulings of `0077`:** both stand. (1) answers the 2026-12-18 ruling's open line ("how a module's refusal is recorded is decided with the pre-M8 wiring"): a refusal is not recorded; it stops the cycle. Its "if that choice bears on ..." clause is met only by items 4a to 4c, which go to the owner.

---

## (e) Part 2's build task, for Cowork to transcribe

> ### 1NN. The pre-M8 wiring, part 3: a module's refusal stays a loud stop and loses no other row; a completed run keeps its module's counts (`decisions/proposed/0083` (d) 1 to 3, once ruled); synthetic tests only; then push
>
> **Lane:** `scripts/nightly_cycle.py`, `src/signal_lab/harness/experiment.py`, `tests/test_scripts.py`, `tests/test_experiment.py`, `tests/test_signals_contract.py`, and this file's receipt. **No edit to `vetoes/`, `params/`, `SUBSTRATE.md`, `signals/growth.py` or `signals/trend.py`. No new `blocked:` status. No change to `killed_by` values (that is `0083` (d) 4c, the owner's). No `signal_availability` (that is (d) 4a, the owner's). No real-data run; every snapshot built with source `synthetic`.**
>
> **0. Check.** `git status --short` shows at most ` M HANDOFF.md`, ` M OWNER-QUEUE.md` and files under `decisions/`. `decisions/0083-*` exists (moved out of `proposed/` with Cowork's ruling on (d) 1 to 3). Anything else: stop.
>
> **1. Read** `decisions/0083` (all), `0077` rulings of 2026-12-18 to 2026-12-20; `scripts/nightly_cycle.py` l. 179 to 239; `experiment.py` l. 185 to 397; `tests/test_scripts.py` (the `nightly_cycle` tests).
>
> **2. Build.**
> - `nightly_cycle.py`: record the `blocked:data` rows of triage **before** the ready loop (today l. 224 to 236, after it), so a loud stop in the loop cannot lose them. Their content is unchanged (same `status`, `killed_by`, fields). Nothing else in the cycle changes: `except ExperimentBlocked` stays the only catch.
> - `experiment.py`: `run_experiment` adds `notes` to `result.artifacts` as a one-column frame of the module's `SignalScores.notes`, flattened to `key -> count` (counts only; a nested dict flattened with `.` in its key). No metric is added.
>
> **3. Tests** (synthetic inputs; a planted module through `modules=`, as `tests/test_signals_contract.py` does):
> - T1 **a coding error is never recorded as a data condition:** a planted module that raises `ValueError("bug")` (and one raising `KeyError`) through `nightly_cycle.main` on a synthetic snapshot: `main` raises the same exception; the store holds no row for that hypothesis and no `hypothesis_transitions` row naming it; no row of any `blocked:*` status was written for it.
> - T2 `HoldoutViolation` raised by a planted module propagates out of `main`, and no row is written for that hypothesis.
> - T3 a planted module returning a scores frame NaN in every cell: `run_experiment` completes (status `completed`), every view is zero, and the `notes` artifact holds the module's counts. If it does not complete, **stop** and report what raised (`0083` (a), the unverified line).
> - T4 the recording order: a cycle with one `blocked:data` hypothesis and one ready hypothesis whose planted module raises: after `main` raises, the `blocked:data` row is in the store.
> - T5 `test_every_blocked_status_is_distinct_and_specific` unchanged and passing (still three statuses).
> - T6 a planted module whose scores are NaN on its first 52 dates (a burn-in): completed, no exception, `notes` artifact present.
>
> **4. Gate:** `scripts/unattended.sh check-scoped` rc 0. One commit citing this task, then `git push origin main` (report the range).
>
> **Stop conditions:** step 0 differs; T3 does not complete; any existing test changes expectation other than by the recording order (report which and why; a test that asserted the old order is a test fix under `0062` item 8 only if its meaning is unchanged); a task-named command is denied; the push is rejected.
>
> **Not in this task:** `signal_availability`; `killed_by` of `blocked:data`; any change to the gate or to `m`; a new status; the M8 guard of `0077` 2026-12-20 (it stays).
>
> Expected: 30 to 60 minutes, Sonnet; `check-scoped` reaches the slow tests of `test_scripts.py` and `test_experiment.py`.

**Choices this record made that the task text did not settle:** (1) it adds option (iv) beside the three the task required, because the code shows the named conditions are NaN, not exceptions; (2) it treats rows 14 to 18 (vendor or checkpoint conditions) as loud stops rather than data statuses, on SUBSTRATE §5.6 and `0047`; (3) it names F3 (`killed_by = "coverage"` on `blocked:data` rows) and F4 (no `signal_availability`, no `romano_wolf` on registered runs) as existing gaps, and does not fix them; (4) part 2's `notes` artifact is flattened counts, not a metric, so nothing enters the leaderboard's columns.

---

**Delegated ruling, 2026-12-22, Cowork review (morning slot; `decisions/0069` items 3 and 4).** *Question:* section (d) items 1 to 3, which section (c) finds delegated. *Options:* (i) to (iv) of section (b). *Choice:* (d) 1, 2 and 3 as written. Option (i): every exception that reaches the cycle stays a loud stop; no new `blocked:` status; `blocked:data` keeps its SUBSTRATE §7 and `0034` meaning; a data condition inside a module stays NaN plus `notes` counts. `HoldoutViolation` is never caught. A completed run keeps its module's `notes` counts as an artifact. Part 2 builds the recording-order fix of (e) (triage's `blocked:data` rows written before the ready loop) and the `notes` artifact, nothing else. *Basis:* the table of (a) as read at `aba5049` (none of the four module-level data conditions raises; every path that raises is a fault, a recorded missing link, a vendor or checkpoint refusal, or the holdout), `0077` ruling (a) of 2026-12-18 ("a loud stop cannot be mistaken for a result"), `0034` (an error must not be filed as waiting), SUBSTRATE §2, §3 and §11. I checked (c) against `0069` item 2: (i) adds no status, moves no hypothesis in or out of a search's `m`, and changes no veto, threshold or input to a veto, so nothing reserved is decided. *Numbers it can move:* none in a metric, golden or verdict. The store's row order within one cycle changes (the `blocked:data` rows are appended before the ready loop's rows instead of after), so the `run_id` order of rows in a cycle that has both changes; their content does not. A test that pins the old order is a test fix under `0062` item 8 only if its meaning is unchanged. *What reverses it:* the three conditions of (d) 1, or the owner's ruling on (d) 4 choosing (ii) or (iii).
*Not ruled here, and the owner's (`0069` item 2), with M8: (d) 4a (the `coverage` veto's input on a registered run, F4), 4b (whether a blocked or early-vetoed hypothesis counts in the search's `m`, F5), 4c (`killed_by` of a `blocked:data` row, F3). Put to him as OWNER-QUEUE L49 on 2026-12-22.*
**Review pending** (`0069` item 4: the build touches `scripts/nightly_cycle.py` and `src/signal_lab/harness/experiment.py`, a number-making path, and Cowork made this ruling). The review is step 1 of HANDOFF task 126, released `model=opus`; its reviewer line goes here, under this ruling. Nothing else chains on this ruling until that line agrees.
Reviewer (Claude Code, opus, HANDOFF task 126, 2026-12-22): agree -- rows 3 (`trend.py` l. 72 to 74), 4 (`HoldoutViolation(Exception)`, `holdout.py` l. 24; `experiment.py` l. 215, 224), 14 (`RawPullMissing(FileNotFoundError)`, not an `ExperimentBlocked`), 21 (`phase2_inputs.py` l. 281 via `rule.reports`, `experiment.py` l. 384) and F1 (`nightly_cycle.py` l. 187 catches `ExperimentBlocked` only; the `blocked:data` loop at l. 224 runs after the ready loop) hold against the code at `4874b6e`; option (i) adds no status, moves nothing in or out of `m` and touches no veto or veto input, so nothing in `0069` item 2 is decided, and "numbers it can move: none" is right apart from the within-cycle row order the ruling already names (the `notes` artifact is a new artifact, not a metric).

**Owner ruling, 2026-12-22 16:30 ET (chat, linked session): "4a eligible set, 4b freeze the list, 4c data."** Recorded by Claude (chat). The options are the ones Claude put to him in chat that day; where they differ from section (d) 4's recommendations, this paragraph governs.
- **4a, eligible set.** The `coverage` veto's 80% is measured over the estimation-universe series the hypothesis can act on (those that form a group on its target axis and inside its scope), fixed at registration. Both thresholds (80% of series, 90% of dates) are unchanged. Section (d) 4a (a) as written is not taken: by a count from `data/universe/investable_universe.csv` (tiers backbone and second) and `label_map.csv`, not from a run, 46 of 89 estimation series have `region_view = yes` (65 of 89 by the `region` label in the six view regions), so every region signal would fail by construction. **Needs before build:** the SUBSTRATE section 10 wording and any `vetoes/` change come to the owner as a patch (owner-only paths). How an eligible set is defined for the `cash`, `conviction` and `covariance` axes is not settled here.
- **4b, freeze the list.** The list of tests is fixed before any statistic is seen. A hypothesis already known to be blocked (data or missing module) is left off it. Every run that produced a statistic stays in `m`, vetoed or not. A failure after statistics are visible holds the search. **Still open:** how a left-off hypothesis is counted when it enters a later search.
- **4c, data.** A `blocked:data` row has `killed_by = "data"`.
