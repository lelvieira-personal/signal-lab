# 0082 -- The FRED point-in-time loader (M4), part 1: its specification

**Status:** section (e) RULED by the owner, 2026-12-21 17:11 ET, as recommended (last paragraph); the metadata check of (f) ran 2026-12-22; item 4 RULED the same day: H-2026-0008 is parked and part 2 (task 127) is held (last paragraph). As written: PROPOSED by Claude Code (HANDOFF task 122). Delegated build choices are marked **Build choice** with their basis (`decisions/0069` item 3); the items reserved to the owner (`0069` item 2) are collected in section (e), each with a recommendation. Nothing here is applied.

Written 2026-12-21 by Claude Code (opus, nightly, HANDOFF task 122). **No code. No call to FRED or ALFRED. No pull.** No vendor file, snapshot or secrets file was opened to write it. Of `data/universe/fred_coverage.csv` only the dates, statuses and counts of the four rows below were read.

Read for it: `SUBSTRATE.md` §2, §5.4, §5.6, §6; `src/signal_lab/loaders/fred.py`, `base.py` (`VintagePanel`), `jpmaqs.py`, `holdout.py`; `scripts/fetch_fred_baa10y.py`; `src/signal_lab/harness/signal_inputs.py`; `params/data.yaml` and `params/data_sources.yaml` (the `fred` blocks; `data.windows`); `data/universe/fred_coverage.csv`; `hypotheses/pending/H-2026-0008.yaml`; `decisions/0032`, `0034`, `0047`, `0058`, `0069`; the mirror of `claude/state-of-play.md` (its ALFRED note); `OWNER-QUEUE.md` (the one ALFRED mention).

**Convention in this record.** *Known (source)* means a file in the repo says it. *Unverified* means nobody in the repo has checked it, or it was checked once and not since; such a line is never a basis for a choice, only a thing the metadata check of section (f) settles. No vintage date or release lag is stated from memory as a fact.

---

## (a) The four series

`H-2026-0008` (`move_vix_composite_change_1m`, direction negative, target `cash`, directional, horizon 4 to 8 weeks) needs `MOVE` (Bloomberg, `decisions/0032` §2), `VIXCLS`, `NFCI`, `ANFCI` and `STLFSI4`. Only the last four come from FRED, and FRED is the only hypothesis source that needs a point-in-time loader beyond JPMaQS.

The development window is 2001-01-05 to 2019-12-27 (`params/data.yaml`), **991 Friday rebalance weeks** (counted from those two dates; part 2 recounts in code).

| series | what the repo says | first and last observation, n (`fred_coverage.csv`, the current vintage) | revised? | first ALFRED vintage |
|---|---|---|---|---|
| `VIXCLS` | VIX, daily (`fred_coverage.csv`) | 1990-01-02 to 2026-09-03, 9266 | **Unverified.** A market close; `decisions/0058` item 4 holds "daily market yields ... are not revised in that sense" as Cowork's understanding, not verified, for `BAA10Y`, and nothing in the repo says it of VIX | **Unknown** |
| `NFCI` | Chicago Fed NFCI, weekly | 1971-01-08 to 2026-08-28, 2904 | **Known to be revised in principle** (`loaders/fred.py` docstring: FRED series are revised in place). How much of its history each release revises: **unverified** | **2011-05-25**, per `claude/state-of-play.md` ("checked 2026-10-07"); **not re-checked since** |
| `ANFCI` | Chicago Fed adjusted NFCI, weekly | 1971-01-08 to 2026-08-28, 2904 | as `NFCI` | **2011-05-25**, same note, same caveat |
| `STLFSI4` | St Louis Fed stress index, weekly | 1993-12-31 to 2026-08-28, 1705 | as `NFCI`. The state-of-play note says `STLFSI4` "is a recent version of its index (Cowork's recollection is late 2022; not verified)" | **Unknown.** If it is on or after 2020-01-01, see (b) |

Two consequences that need no vendor fact:

1. **`fred_coverage.csv`'s dates are of the current vintage.** A first observation of 1971 says nothing about when that number was first known. The loader cannot take either column as a knowledge date.
2. **A weekly index's observation date is not its release date.** Whether `NFCI`'s observation date is the week's Friday, and how many days later it is released, is **unverified**; under option (b)(i) the loader never needs it, because ALFRED's `realtime_start` is the knowledge date itself.

## (b) The knowledge date

From a series' first vintage onward the knowledge date is ALFRED's `realtime_start` (section (c)). The question is the weeks **before** it. Three options, as the task gives them.

**(i) Start the series at its first vintage.** Rows exist only with a true `realtime_start`. Nothing before it is in the panel.
- *What a run could see that it could not have known:* nothing. Every row carries the date it was published.
- *Cost:* for `NFCI` and `ANFCI`, if the first vintage is 2011-05-25 (unverified), the first usable Friday is 2011-05-27: **542 of 991 development weeks** without them (2001-01-05 to 2011-05-20), 449 left. For `STLFSI4` and `VIXCLS`: **unknown**. If `STLFSI4`'s first vintage is on or after 2020-01-01, **all 991 weeks**: its first vintage is itself holdout-period knowledge, so the lock refuses it whole (`decisions/0047` item 4 binds the lock on the knowledge date; see (e) 2).
- A run of `H-2026-0008` with every input present starts at the latest first vintage of the four.

**(ii) Use the first vintage's back history, with a stated release lag.** Take the first vintage's whole history and date each observation `period_end + lag`.
- *What a run could see that it could not have known:* every pre-vintage number is the value **as estimated at the first vintage**, not as it stood when published. For an index re-estimated over its whole history at each release (unverified for these three), a 2003 value seen through a 2011 vintage carries eight years of later data: revision look-ahead the `lookahead` veto cannot see, because the constructed knowledge date looks legitimate. It is the same defect as the grade-3 JPMaQS histories (OWNER-QUEUE, the grade-3 item: "a history rebuilt from a single later vintage with assumed release dates", Cowork's recollection, unverified), which the lab excludes (`data.jpmaqs.grade_3: exclude`).
- The lag would be a number with no measurement behind it in the repo.
- If a first vintage falls on or after 2020-01-01, its back history is holdout-period knowledge and the lock refuses it: (ii) is then not available at all without an owner ruling on the holdout.
- *Cost:* 0 weeks, where the first vintage is before 2020.

**(iii) Leave the input missing** before its first vintage, the series kept in the panel and the window unchanged.
- *What a run could see that it could not have known:* nothing.
- *Cost:* 0 weeks of the window, but on the gap weeks the composite has fewer inputs than registered. 542 weeks (54.7%) with two of five inputs absent is below the `coverage` veto's 90% of dates, and a composite formed from whichever inputs exist is a different signal on those weeks.

**Recommendation: (i), for the loader and for the run.** The loader serves only rows with a true `realtime_start`, so (i) and (iii) produce the **same panel**; they differ only in what a run of `H-2026-0008` does with it. (ii) is the one that manufactures look-ahead and is refused by the loader.

- **Build choice (delegated, `0069` item 3): the loader never constructs a knowledge date.** It serves ALFRED's `realtime_start` and nothing else; no lag parameter exists. Basis: SUBSTRATE §5.6's rule that a panel must not "look point-in-time and not be"; `decisions/0014`; the grade-3 exclusion as the lab's standing treatment of single-vintage histories; and §2's "do not work around" the loader. Numbers it can move: none yet (no module reads `fred`, `signal_inputs.py`). What would reverse it: an owner ruling for (ii) under (e) 3.
- **Not delegated:** how `H-2026-0008` runs on that panel, (i) against (iii), and whether it runs at all if (f) shows `STLFSI4` starting in or after 2020. Each changes its signal or its window: section (e).

**`VIXCLS`.** **Build choice (delegated):** dated by observation, `knowledge_date = period_end = observation date`, like `BAA10Y` (`decisions/0058` item 4, owner, 2026-10-11) and every Bloomberg close. Basis: VIX is a market close, as `BAA10Y` is, and 0058 item 4 rules a one-day publication delay on such a series is "publication, not information from after Friday", and that one source dated otherwise "would measure the dating rule rather than the signal". **Condition:** the metadata check (f) reports `VIXCLS`'s vintage count. If it shows more than one vintage before 2020, the loader treats `VIXCLS` like the other three (from ALFRED), and this choice is reopened in part 2's receipt. Part 2 serves `VIXCLS` through ALFRED either way (one code path), with `realtime_start` replaced by the observation date only where the choice holds.

## (c) The loader

**Endpoints** (FRED API documentation; the host is `params/data_sources.yaml`'s `fred.base_url`, so **no new host is called**: ALFRED is the FRED API with real-time parameters. *That ALFRED is served by the same host and parameters is the API's documentation as recalled, unverified in the repo; (f) exercises it.*):
- `fred/series/vintagedates`: the vintage dates of a series, no values. Used by (f) and by the pull's own pre-check.
- `fred/series/observations` with `realtime_start` and `realtime_end`, `output_type=1` (one row per observation per real-time period: `realtime_start`, `realtime_end`, `date`, `value`), `file_type=json`, `observation_end=2019-12-31`, `realtime_end=2019-12-31`. `realtime_start` is the earliest FRED accepts. If the API caps vintages or rows per request (unverified), the pull splits the real-time range into windows and concatenates; it never relies on one call returning everything.

**The pull** (part 2 writes it; **the owner runs it**, `0069` item 2, like `make jpmaqs-pull`):
- `scripts/fred_alfred_pull.py`, `make fred-alfred-pull`. Series: the four of (a), read from a request file `data/requests/fred_alfred_request.txt`, one id per line, so a later hypothesis adds a line rather than code. An id matching `data.fred.exclude_series_prefixes` is refused before any call.
- The key comes from `FredLoader().api_key()` and is never printed or written. The URL carries the key, so an HTTP error prints the status code and the series id only, as `fetch_fred_baa10y.py` does; no traceback carries the URL (`from None`).
- **The holdout cut is in the request:** `realtime_end` and `observation_end` are 2019-12-31, so nothing known or observed on or after `HOLDOUT_START` is asked for. The script also refuses, before writing anything, any returned row with `realtime_start` or `date` on or after `HOLDOUT_START`.
- FRED's `.` is a missing value: the row is dropped and counted, never zero, never carried.
- **Raw layout (Build choice, basis: `jpmaqs.py`'s, so one reader pattern serves both sources):** a folder `fred_alfred/` beside the other raw sources, one subfolder per pull `P-<UTC stamp>/`, holding `vintages.parquet` (long: `series_id`, `date`, `realtime_start`, `realtime_end`, `value`) and `pull_manifest.json`: the series list, the request parameters without the key, the sha256 of the parquet, row counts per series (valued, missing), first and last `realtime_start` per series, number of vintages per series, the script's git commit. The pull prints counts and dates only.

**`FredLoader.load_macro(snapshot_id, pull_id=None)`** (part 2):
- Finds the newest (or named) pull, checks the parquet's sha256 against its manifest, refuses on mismatch (as `JPMaQSLoader.load_macro_with_counts`).
- `enforce_holdout` on the raw `realtime_start` and the raw `date` before anything else, then again on the panel's `knowledge_date`.
- Builds `VintagePanel` rows: `series_id` = the FRED id; `period_end` = `date`; `knowledge_date` = `realtime_start` (except `VIXCLS` under (b)'s choice: `= date`); `value`. No `grading`. `eop_lag` is written as `knowledge_date - period_end` in days, for the coverage report only.
- **Build choice: `period_may_follow_knowledge` stays `False`.** Only the JPMaQS loader switches it off (`decisions/0047` item 2: "every other source keeps it"). A FRED row known before its observation date is an error and `VintagePanel` refuses it.
- Compression to change points: a row is kept when `(period_end, value)` differs from that series' value for the same `period_end` in the previous vintage. ALFRED's `output_type=1` already gives one row per real-time period, so this is a check rather than a reduction.
- `SeriesMeta`: `true_daily_start` = the series' first `knowledge_date`, `tier` by the existing tier rule on that date, `section="macro_fred"`.
- Counts returned beside the panel, as `build_macro_panel` returns them: per series, rows raw, missing, kept; vintages; first and last knowledge date; development weeks covered under (i).
- **`signal_inputs.py`'s `fred` field** stays `None` in part 2: no registered module reads it. Wiring it is the task that registers `H-2026-0008`'s module.

**Refusals**, each an exception that builds nothing:
1. no key, or a malformed one (`api_key()` and `check_secret`, unchanged);
2. no pull, or a named pull absent (`RawPullMissing`);
3. the parquet's sha256 differs from its manifest;
4. any `realtime_start` or `date` on or after `HOLDOUT_START` (`HoldoutViolation`, no bypass);
5. any row with `realtime_start` before `date` (the `VintagePanel` check, not switched off);
6. a requested series absent from the pull, or a series in the pull that was not requested;
7. the same `(series_id, date, realtime_start)` twice with different values;
8. a series id matching an excluded prefix (`data.fred.exclude_series_prefixes`);
9. a missing column of the five.

## (d) Part 2's tests

All on hand-made vintages in `tmp_path`; no network, no vendor file. A new file, `tests/test_fred_loader.py`.

1. `test_observation_not_used_before_its_knowledge_date` — **the one that must fail on look-ahead.** A series with observation 2005-01-07 first published 2005-01-12 at 1.0 and revised 2005-01-19 to 2.0. `as_of(2005-01-11)` has no row for 2005-01-07; `as_of(2005-01-12)` gives 1.0; `as_of(2005-01-19)` gives 2.0; `usage_log(2005-01-11)` is empty for it. A loader that keyed `knowledge_date` on `date` fails the first assertion.
2. `test_no_row_before_first_vintage` — option (i): a back history inside the first vintage (observations from 1990, first `realtime_start` 2011-05-25) yields no row known before 2011-05-25; `as_of(2010-12-31)` is empty for the series; no lag argument exists on the loader.
3. `test_holdout_refused_on_knowledge_date` — a row with `date` 2019-12-27 and `realtime_start` 2020-01-02 raises `HoldoutViolation`, and nothing is returned.
4. `test_holdout_refused_on_observation_date` — a row with `date` 2020-01-03 raises.
5. `test_knowledge_before_observation_refused` — `realtime_start` before `date` raises `ValueError` from `VintagePanel`.
6. `test_dot_is_missing_not_zero` — FRED's `.` becomes a dropped, counted row; `as_of` neither returns 0 nor the previous value.
7. `test_sha_mismatch_refused` — a parquet altered after its manifest was written raises.
8. `test_missing_and_unrequested_series_refused`.
9. `test_duplicate_vintage_conflict_refused`.
10. `test_excluded_prefix_refused` — `BAMLH0A0HYM2` in the request file is refused before any call (the pull's request builder, called with a fake opener that fails if reached).
11. `test_vix_dated_by_observation` — under the (b) choice, `VIXCLS`'s `knowledge_date == period_end`; the other three keep `realtime_start`.
12. `test_key_never_printed` — the pull with a fake opener raising an HTTP 400 and a sentinel key: the key is absent from stdout, stderr, the manifest and the exception's text.
13. `test_request_ends_before_holdout` — the request builder's parameters carry `realtime_end` and `observation_end` of 2019-12-31 (fake opener records them).
14. `test_counts_carry_no_value` — a sentinel value is absent from the printed and returned counts.

## (e) What is reserved to the owner (`0069` item 2)

1. **The pull itself** (a new data pull) and the metadata check of (f), which is a call to the vendor: the owner runs both. **Recommendation:** run (f) first; it decides between the cases below at no data cost.
2. **The holdout, if `STLFSI4` (or any of the four) has no vintage before 2020-01-01.** Its first knowledge date would be in the holdout, and the lock binds on the knowledge date (`decisions/0047` item 4, decided for JPMaQS; this record reads it as the lab's rule for every vintage source). Reading the current vintage's history instead, as `fetch_fred_baa10y.py` does for `BAA10Y` under `0058`, would be reading post-2020 knowledge of pre-2020 observations. For a market close that the owner ruled is not revised (`0058` item 4) that is harmless; for a re-estimated index it is not. **Recommendation:** no exception to the lock; the series is unavailable in the development window.
3. **Option (ii) for any series.** It does not drop a series, but it constructs knowledge dates the `lookahead` veto cannot see through, which changes what that veto's verdict means (every veto is reserved). **Recommendation:** refuse, as the grade-3 rule does.
4. **How `H-2026-0008` runs: (i) or (iii), or re-registration.** (i) shortens its window (to 449 weeks if 2011-05-25 holds, to none if `STLFSI4` starts after 2019); (iii) runs a composite with fewer inputs than registered on the gap weeks; dropping `NFCI`/`ANFCI`/`STLFSI4` or replacing them (for example by a Bloomberg FCI, SUBSTRATE §5.3) changes its signal. **Recommendation:** decide after (f). If `STLFSI4` has vintages from before 2011, (i): run from the first week all four are known, and state the window and its power on the record. If it has none before 2020, `H-2026-0008` cannot run as registered; the choice is between parking it on the record and registering a new hypothesis without it (a new registration is a new test, SUBSTRATE §7 and §9).
5. **`params/`.** None needed, on this record's reading: the host is already `fred.base_url`, the key is already `FRED_API_KEY`, and the exclusions are already in `data.fred`. If the owner wants the ALFRED use named in the allowlist (SUBSTRATE §2, "call any external API not listed"), this fenced diff, **not applied**:

```diff
   fred:
     kind: http
     enabled: true
     base_url: "https://api.stlouisfed.org/fred/"
+    # ALFRED (real-time vintages) is this API with realtime_start/realtime_end;
+    # requests end on 2019-12-31 (decisions/proposed/0082).
+    endpoints: ["series/observations", "series/vintagedates"]
     env_keys: ["FRED_API_KEY"]
     coverage: data/universe/fred_coverage.csv
```

(with the `params_version` bump in the seven files that any params change carries.)

**Delegated (`0069` item 3), standing unless struck:** the loader never constructs a knowledge date (no lag); `knowledge_date = realtime_start`; `VIXCLS` dated by observation, conditional on (f); `period_may_follow_knowledge` off for FRED; the raw layout; the refusals; the tests. A reviewer (`0069` item 4) reads these with part 2's diff, since part 2 is a number-making path.

## (f) The metadata check (draft; not run)

Vintage dates only, no values, for the four series; the owner's shell, with `FRED_API_KEY` exported the way he exports it for `fetch_fred_baa10y.py` (its docstring). It prints, per series, the number of vintages before 2020, the first and the last. The key is passed with `--data-urlencode` and never echoed; `--fail` prints the status code without the URL.

```bash
for s in VIXCLS NFCI ANFCI STLFSI4; do
  curl -sS --fail -G "https://api.stlouisfed.org/fred/series/vintagedates" \
    --data-urlencode "series_id=$s" \
    --data-urlencode "api_key=$FRED_API_KEY" \
    --data-urlencode "file_type=json" \
    --data-urlencode "realtime_start=1776-07-04" \
    --data-urlencode "realtime_end=2019-12-31" \
  | jq -r --arg s "$s" '"\($s): \(.vintage_dates | length) vintages before 2020, first \(.vintage_dates[0] // "none"), last \(.vintage_dates[-1] // "none")"'
done
```

*`1776-07-04` is FRED's documented earliest real-time date, as recalled; unverified. If the API pages its answer (`limit`, `offset`), the count is of the first page: part 2's pull pre-check pages it.* What the answer decides: `NFCI`/`ANFCI` first vintage (re-checks 2011-05-25); `STLFSI4` before or after 2020 ((e) 2 and 4); `VIXCLS` one vintage or many ((b)'s condition).

## (g) Part 2's task, for Cowork to transcribe

> ### N. The FRED point-in-time loader (M4), part 2: `FredLoader.load_macro`, the ALFRED pull script, synthetic tests; no pull; then push
>
> Added <date> by Cowork from `decisions/proposed/0082` (HANDOFF task 122). **Waits on:** the owner's metadata check (0082 (f)) and his rulings on 0082 (e) 2 to 4 as far as they bear on the loader (only (e) 3 does: if he rules for (ii), this task is rewritten). Suggested release: `push=yes by=cowork model=sonnet`. Lane 2: `src/signal_lab/loaders/fred.py`, `scripts/fred_alfred_pull.py`, `build.mk` (one target, `fred-alfred-pull`, the owner runs it), `data/requests/fred_alfred_request.txt` (the four ids of 0082 (a)), `tests/test_fred_loader.py`. **Nothing under `params/`, `vetoes/`, `hypotheses/` or `SUBSTRATE.md`; `signal_inputs.py`'s `fred` stays `None`. No call to FRED or ALFRED; every test uses a fake opener. No worker command names a path under the raw data root or the snapshots, nor the secrets file.** Where the text does not settle a build choice outside `decisions/0069` item 2, choose, state the basis in the receipt, and go on.
>
> **0. Check.** `git status --short` shows at most ` M HANDOFF.md`, ` M OWNER-QUEUE.md` and files under `decisions/`; commit them with this task's receipt. `decisions/proposed/0082` is in history. Anything else: stop.
>
> **1. Read:** `decisions/proposed/0082` (sections (b) to (d) are the specification), `src/signal_lab/loaders/fred.py`, `base.py`, `jpmaqs.py`, `holdout.py`, `scripts/fetch_fred_baa10y.py`, `scripts/jpmaqs_pull.py`.
>
> **2. Build** `scripts/fred_alfred_pull.py` and `FredLoader.load_macro` / `load_macro_with_counts` as 0082 (c) states, with the nine refusals. The pull script refuses to run without `FRED_API_KEY` and is never run by this task.
>
> **3. Tests:** the fourteen of 0082 (d). The first must fail if `knowledge_date` is keyed on `date`: show it by a one-line local edit that keys it so, run that one test (it fails), and edit it back; say so in the receipt.
>
> **4. Gate:** `make lint`; `scripts/unattended.sh check-scoped` rc 0.
>
> **5. Review** (`0069` item 4): the receipt carries a reviewer's line on 0082's delegated choices (no constructed knowledge date; `VIXCLS` by observation, conditional; `period_may_follow_knowledge` off; the raw layout), from a fresh Opus session reading 0082 and the diff, or names the review as pending for Cowork to release.
>
> **6. Commit, receipt, push.** One commit citing `HANDOFF task N` and `decisions/proposed/0082`. Receipt: files, refusals, tests, the gate's tier and time, choices the text did not settle. Then `git push origin main` (report the range it prints).
>
> **Stop conditions:** step 0 differs; a test needs a vendor file, a key or the network; a task-named command is denied; the push is rejected.
>
> **Not in this task:** the pull; the metadata check; any params change; wiring `fred` into `signal_inputs.py`; `H-2026-0008`'s module or any edit of it; opening the search.
>
> Expected: 45 to 90 minutes, $2 to $5 on Sonnet.

---

## What is unverified, in one place

- `NFCI`'s and `ANFCI`'s first ALFRED vintage, 2011-05-25 (checked 2026-10-07, not since).
- `STLFSI4`'s first vintage, and whether it is before 2020.
- `VIXCLS`'s vintages, and whether it is ever revised.
- How much of each index's history a release revises.
- The observation-date convention and release lag of the three weekly indices.
- The ALFRED API's parameters, its earliest real-time date and any paging limits, as used in (c) and (f).
- The 991 and 542 week counts were counted from the dates by hand; part 2 recounts them in code.

**Owner ruling, 2026-12-21 17:11 ET (chat, linked session): section (e) as recommended ("i want to follow the recommendation in what is pending my decision").** Recorded by Claude (chat).
1. The metadata check of (f) runs first; the owner runs it, and the pull later.
2. No exception to the holdout lock for a series with no vintage before 2020-01-01: it is unavailable in the development window.
3. Option (ii) is refused: the loader constructs no knowledge date.
4. How `H-2026-0008` runs is decided after (f). Not ruled here.
5. No `params/` change.

**Result of the metadata check (f), run by the owner, 2026-12-22 16:38 ET** (vintages before 2020; dates and counts only). Recorded by Claude (chat).
- `VIXCLS`: 2258 vintages, first 2010-11-22, last 2019-12-31.
- `NFCI`: 448 vintages, first 2011-05-25, last 2019-12-26.
- `ANFCI`: 448 vintages, first 2011-05-25, last 2019-12-26.
- `STLFSI4`: HTTP 400. Claude's reading: no vintage before 2020 (ALFRED's series page shows a first real-time date of 2022-11-10).

**Owner ruling, 2026-12-22 16:45 ET (chat, linked session): "Agree with recommendations about the other points."** The recommendation put to him: park `H-2026-0008`, and do not build the FRED loader yet. Recorded by Claude (chat).
- Item 4: `H-2026-0008` is parked. It cannot run as registered. No replacement is registered. The hypothesis file is not edited.
- HANDOFF task 127 is held: **do not release it** without a new owner instruction. Only `H-2026-0008` needs it.
- **To fix before any FRED build:** (b)'s condition on `VIXCLS` ("more than one vintage") does not detect revisions, because a daily series gains a vintage with each release. Applied as written it would drop `VIXCLS` before 2010-11-22. The test needs to compare values for the same date across vintages.
