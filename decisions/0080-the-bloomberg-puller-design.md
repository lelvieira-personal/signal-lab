# 0080 -- The lab's own Bloomberg puller: its design and the draft `params/data_sources.yaml` change (part 1 of `decisions/0071` option (c))

**Status:** RULED by the owner, 2026-12-21 17:30 ET: (a), (b), (c) approved with three additions to (c) (last paragraph). As written: PROPOSED by Claude Code (HANDOFF task 114) for the owner; reserved under decisions/0069 item 2 (the vendor-data rule; params/data_sources.yaml)

Written 2026-12-19 by Claude Code (opus, nightly, HANDOFF task 114) from `decisions/0071` (owner ruling of 2026-11-13: option (c); guardrails (1) to (4) of option (b) approved as the shape; "the exact patch still comes to the owner as a draft before any build"). **Nothing here is applied.** No code, no `blpapi` install, no connection to `localhost:8194`, no pull. No file under `data/raw/`, `data/snapshots/` or `.env` was opened to write it; of `data/universe/raw_manifest.csv` only the header line was read.

Read for it: `decisions/0071`, `0068` (the "who pulls it" paragraph of the ruling of 2026-11-11 and the addendum of 2026-11-14), `0062`, `0065`, `0069`; `SUBSTRATE.md` §2, §5, §15; `params/data_sources.yaml`; `src/signal_lab/loaders/bloomberg.py`, `exusd_extra.py` (its `check_file` pin); `scripts/build_snapshot.py`; `scripts/jpmaqs_pull.py`; `scripts/nightly/run.sh`, `guard.py`; `scripts/exec_server/server.py`, `allow.json`; `data/requests/*.yaml` (format only).

Choices the task text did not settle are marked **Build choice** with their basis (`decisions/0069` item 3). Everything the owner rules is in section (f).

---

## (a) The draft change to `params/data_sources.yaml`

Guardrail (1) of `0071` (b): Bloomberg moves to `kind: sdk`, host `localhost` only, `network: localhost`. The Excel path stays: every existing raw file is still read from `data/raw/bloomberg/` by the same loader, so `path` and `manifest` stay.

```diff
 # The allowlist SUBSTRATE section 2 refers to: "Call any external API not
 # listed in params/data_sources.yaml" is forbidden. Owner-only.
 # Secrets are read from environment variables only; no key is ever written here.
-params_version: "0.11.3"
+params_version: "0.11.4"
 
 sources:
   bloomberg:
-    kind: file
+    kind: sdk
     enabled: true
     path: data/raw/bloomberg/
     manifest: data/universe/raw_manifest.csv
-    network: false
+    network: localhost
     env_keys: []
+    # decisions/0080 (draft; decisions/0071 option (c), guardrails (1) to (4)).
+    # The Desktop API on the owner's own licensed terminal, reached from WSL over
+    # mirrored networking. scripts/bbg_pull.py refuses any other host, reads host
+    # and port from here only (no command-line override), and runs only
+    # interactively in the owner's shell: never under scripts/nightly/ or the
+    # exec server. Excel pulls saved under `path` are read exactly as before.
+    sdk:
+      package: blpapi
+      host: localhost
+      port: 8194
+      allowed_hosts: ["localhost", "127.0.0.1", "::1"]
+      service: "//blp/refdata"
+      request_types: ["HistoricalDataRequest"]
+      requests_dir: data/requests/bloomberg/
+      pulls_dir: data/raw/bloomberg/pulls/
+      pull_log: data/universe/bbg_pull_log.csv
+      max_securities: 50
+      max_fields: 10
```

Each line's reason:

| Line | Reason |
|---|---|
| `params_version` 0.11.3 → 0.11.4 | `src/signal_lab/params.py` refuses a params dir whose seven files disagree on `params_version` (lines 141-150), so **all seven files** move to `0.11.4`, as every earlier bump did (`a631614`, `25c125f`). A patch-level step, because no level, threshold or store moves. `tests/test_params.py:135` pins the version and moves with it. |
| `kind: sdk` | Guardrail (1). Today no code reads `sources.bloomberg.kind` (searched `src/`, `scripts/`, `tests/`); it is the allowlist SUBSTRATE §2 points at, so the change is what makes a call to the Desktop API lawful under §2. |
| `network: localhost` | Guardrail (1). `false` today; the puller refuses to run unless it reads exactly `localhost`. |
| `sdk.host`, `sdk.port` | `localhost:8194` is the Desktop API's default port, named in `0071` (b); the owner's `ReferenceDataRequest` of 2026-11-11 reached it from WSL (`0068`). |
| `sdk.allowed_hosts` | The puller compares `host` against this list before opening a session and refuses anything else, so a typo cannot reach a Server API or B-PIPE host. Three spellings of the loopback, nothing more. |
| `sdk.service` | The one service the puller opens. `//blp/refdata` serves `HistoricalDataRequest` (BDH's API equivalent). |
| `sdk.request_types` | Historical only. A reference probe (`ReferenceDataRequest`, as for `NAME`/`CRNCY` on 2026-11-14) is not in part 2; adding it is a later change to this list. **Build choice:** every pull the lab has asked for so far was a BDH. |
| `sdk.requests_dir` | Where the approved request files live (section (b)). |
| `sdk.pulls_dir` | Where the puller writes (section (c)): under `path`, so guardrail (3)'s "only under `data/raw/bloomberg/`" holds, and in its own subfolder so a pulled file can never be confused with an Excel file of the same name. |
| `sdk.pull_log` | The committed log of pulls (section (c)): counts and hashes only, no value. |
| `sdk.max_securities`, `max_fields` | A ceiling per request so a mistaken request cannot become a bulk download. **The numbers are a guess** (the largest Excel pull so far had 15 level series, `0068`); the licence's own data limits are unread (section (f)). |

**What the change forces elsewhere.**
- `params_hash` changes (it is over the bytes of `params/`), so `REAL_EXPECTED_IDENTITY` (`tests/test_signals_contract.py:275`) and the identity of the next real-data run change with it, as on every bump. No number moves: no code path that makes a number reads `sources.bloomberg`.
- **No loader change is forced by (a)**: the Bloomberg loader never reads `kind` or `network`. The reader for the puller's output is section (d), and it is a part-2 addition, not a change to an existing path.
- `pyproject.toml` gains an optional dependency group `bbg = ["blpapi"]`, with an index entry for Bloomberg's own package repository (`blpapi` is not on PyPI). The default `dev` group, the lock used by `make check`, and CI do not install it; every test uses a fake session (section (e)). Installing it is the owner's act, once, in his shell (part 2, step 5).
- `CLAUDE.md`, `scripts/nightly/` and `scripts/exec_server/allow.json` need **no** edit for the puller to be safe (section (c), refusals), but two optional hardenings are listed in (f) for the owner.

## (b) The request file

**Where.** `data/requests/bloomberg/<request_id>.yaml`, committed. `request_id` is `BBG-<YYYY>-<NNNN>` (four digits, in order of writing). **Build choice:** `data/requests/` is already where the lab keeps what it asks vendors for (the per-hypothesis `H-2026-*.yaml`, which hold no values); a subfolder keeps the puller from ever reading a hypothesis request as a pull request, and the exec server may already commit under `data/requests/` (`0065` item 3), so Cowork can write a request without a protected-path change.

**Schema** (every key required; any other key refuses):

```yaml
request_id: BBG-2027-0001
purpose: >
  One or two lines: what the pull is for, which record or hypothesis asks for it.
request_type: HistoricalDataRequest     # the only value in part 2
securities:                             # Bloomberg security strings, exact
  - "BEIG3T Index"
fields:                                 # Bloomberg field mnemonics, exact
  - MODIFIED_DURATION
start_date: "1999-12-31"
end_date: "2019-12-31"                  # on or before the day before HOLDOUT_START
periodicity: DAILY                      # DAILY | WEEKLY | MONTHLY
non_trading_day_fill: ACTIVE_DAYS_ONLY  # the only value: trading days only, no fill
overrides: []                           # must be empty: no override
currency: null                          # must be null: the security's own currency; conversion is the loader's (decisions/0053, 0056)
```

The puller maps the file one-to-one onto the request's elements: `securities`, `fields`, `startDate`, `endDate`, `periodicitySelection`, `nonTradingDayFillOption = ACTIVE_DAYS_ONLY`, and nothing else (no `overrides` element, no `currency`, no `adjustment*`, no `maxDataPoints`). "No fill" is enforced twice: the request asks for active days only, and the puller writes only the data points the response contains (a field absent on a date is a missing row, never a carried value: SUBSTRATE §2, "Forward-fill any data gap").

**Approval.** A new data pull is reserved to the owner (`0069` item 2), so the puller pulls only a request the owner approved, and checks it mechanically:

1. The request file is committed and unchanged: `git status --porcelain -- <file>` is empty and `git ls-files --error-unmatch <file>` succeeds.
2. A record under `decisions/` (not `decisions/proposed/`) contains the exact line
   `bbg-pull-approved: <request_id> sha256=<64 hex>`
   where the hash is the SHA-256 of the request file's bytes **with line endings normalised to LF** (the tree is CRLF on files git wrote, `CLAUDE.md`; a hash of raw bytes would differ between Windows and WSL checkouts).
3. That line sits inside a section that begins with a line starting `**Owner ruling` or `## Owner ruling` (the form every recorded owner ruling takes, e.g. `0071`, `0068`), and no `**Delegated ruling` heading comes between the two.
4. The request validates against the schema above, and `params/data_sources.yaml` reads `kind: sdk`, `network: localhost`, `enabled: true`.

Any failure refuses with the reason and writes nothing. An edit to the request after approval changes its hash and refuses, so a changed request needs a new line from the owner. **Build choice** for (2) and (3): a hash in the record ties the approval to exactly the bytes approved; the `Owner ruling` anchor is a mechanical check only (an agent could forge the heading, as it could forge any record), so it is not the control. The control is the owner's read of `git log` and the fact that only he can run `--pull` (section (c)).

**The holdout.** The request may not reach past `HOLDOUT_START`: `end_date` must be on or before the day before it, read from `params/data.yaml` through `signal_lab.loaders.holdout.holdout_start`, as the lab's earlier pulls did. Cited, not decided anew:
- `scripts/jpmaqs_pull.py` (the lab's one puller) requests to "the last calendar day before `holdout_start`" (its docstring and line 72) and refuses a result that reaches the holdout (lines 121-126);
- the approved Bloomberg request of `0068` (ruling of 2026-11-11) and the Excel pull of `0071` both ended on 2019-12-31;
- `bbg_exusd_bonds_extra.xlsx` holds "nothing on or after 2020-01-01" (`0068`).
The puller also refuses, and writes nothing, if any returned date is on or after `HOLDOUT_START`. The loader's own holdout cut (SUBSTRATE §2, `enforce_holdout`) still applies on load; the puller's check is the earlier of two, not a replacement.

## (c) The puller: `scripts/bbg_pull.py`

Modelled on `scripts/jpmaqs_pull.py`: `_bootstrap`, `get_params()`, an injectable `session_factory` (the counterpart of its `client_factory`) so tests run with a fake session, a lazy `import blpapi` inside the default factory only.

**Modes.**
- `python scripts/bbg_pull.py --request data/requests/bloomberg/<id>.yaml --dry-run` (also `make bbg-pull-dry REQUEST=<id>`). Checks (b)'s four approval steps, the holdout and the caps; **makes no connection and imports no `blpapi`**. Prints: the request id, its SHA-256 (first 16), the approving record's path, the number of securities, fields and weekdays in the window, and `dry run: OK` or `REFUSED: <reason>`. Safe for any agent and any slot: it touches no vendor data.
- `python scripts/bbg_pull.py --request ... --pull` (also `make bbg-pull REQUEST=<id>`). Everything `--dry-run` does, then the interactive refusals below, then the confirmation, then the session.

**What it writes**, only on success and only under `data/raw/bloomberg/pulls/` (guardrail (3)):

```
data/raw/bloomberg/pulls/<request_id>/<pull_id>/values.csv
data/raw/bloomberg/pulls/<request_id>/<pull_id>/pull_manifest.json
```

- `<pull_id>` is `P-<UTC stamp>` (`%Y%m%dT%H%M%SZ`), as `jpmaqs_pull.py`; an existing folder is never overwritten (refuse).
- `values.csv`: the long layout `date,ticker,field,value` (`0071` owner ruling 2's layout for the linkers' pull), LF line endings, UTF-8, sorted by `ticker, field, date`, `date` ISO, `value` written with Python's `repr(float(v))` (shortest round-trip), one row per data point the response returned. No empty values, no `#N/A`: a missing point is a missing row.
- `pull_manifest.json`: `pull_id`, `request_id`, `request_sha256`, `approved_by` (the record's path), `utc_start`, `utc_end`, `blpapi_version`, `host`, `port`, `n_rows`, `rows_per_ticker_field` (counts), `first_date`/`last_date` per ticker and field, `values_sha256` (the canonical hash below), `file_sha256` (of `values.csv`'s bytes).
- The **one log row**: appended to `data/universe/bbg_pull_log.csv` (committed; header `request_id,pull_id,utc_time,n_rows,n_ticker_fields,n_empty_ticker_fields,values_sha256,file_sha256`). Counts and hashes only, so it may be committed and Cowork may read it. **Build choice:** the row does not go in `raw_manifest.csv`. That file is the loader's layout table (`file,sheet,layout,field,currency,role,header_rows,first_data_row`, read by `read_manifest` and keyed by `role`); a pull log in it would mix two meanings, and a pull is not loaded until a load task gives it a role (section (d)).
- **The canonical values hash** (`values_sha256`): SHA-256 over the UTF-8 lines `ticker\tfield\tdate\trepr(float(value))\n`, sorted. It is defined on the data, not on a file, so the same function applied to an Excel copy (section (d)) gives the same hash when the values agree. Write is atomic: into a temporary folder beside the target, renamed on success, removed on any exception (as `jpmaqs_pull.py` lines 156-158).

**What it prints.** Counts, dates and hashes, never a value: the request id; per ticker and field the row count, first and last date; the totals; the two hashes (first 16); the output folder. Errors from the API are printed by category and security/field name (`securityError` on `X Index`, `fieldException` `NOT_AUTHORIZED` on `Y`), never with a data element. **Build choice:** the response is never logged or echoed raw; the code reads only `securityData`/`fieldData` element names it was asked for.

**Refusals** (non-zero exit, nothing written, no log row):
1. The request is not approved (any of (b)'s four steps fails), or it is past the holdout, or over the caps.
2. A security or field in the response is not in the request (the cross-product filter `SUBSTRATE` §5.6 asks of JPMaQS, applied here too).
3. The response carries a `securityError` for any requested security, or a `fieldException` for any requested field (invalid, not authorised). **Build choice:** refuse the whole pull, as `jpmaqs_pull.py` refuses a missing ticker. A field that is valid and **returns no data point** is not refused: it is written as zero rows and reported in the counts (`n_empty_ticker_fields`), because the owner's pull of 2026-11-14 shows "no value on any date" can be the finding itself (`0071`, `INDEX_OAD_TSY`).
4. Any returned date on or after `HOLDOUT_START`.
5. `host` is not in `allowed_hosts`, or `network` is not `localhost`, or `kind` is not `sdk`. Host and port come from params only; there is no command-line override.
6. **It is not the owner's interactive shell.** Detected by four tests, each cited, any one of which refuses `--pull` (not `--dry-run`):
   - `SIGNAL_LAB_LOCK_HELD` is set in the environment: `scripts/nightly/run.sh` line 42 exports it for the whole nightly run, so every command the worker runs inherits it.
   - `results/audit/_nightly/RUNNING` was modified under 5 minutes ago: `run.sh` rewrites it every 60 s while a run lives (`0062` item 5), and the exec server uses the same test to refuse jobs (`server.py`, `nightly_live`, line 231).
   - The lab's lock cannot be taken: the puller takes `~/.locks/signal-lab.lock` with `flock` non-blocking for the whole pull and refuses if it is held (`run.sh` lines 39-41; `scripts/unattended.sh` and the exec server's unattended jobs take the same lock, `server.py` line 41).
   - `sys.stdin.isatty()` or `sys.stdout.isatty()` is false: the exec server starts every job with `stdin=subprocess.DEVNULL` in a new session (`server.py` lines 246-253), and the nightly worker runs `claude -p` headless (`0062` item 6). **Reading, not tested:** that a Claude Code Bash tool call, headless or interactive, has no TTY on stdin. If it ever had one, the confirmation below still stands between it and a pull.
7. **The confirmation.** After the dry-run summary, `--pull` asks the operator to type the request id and refuses on anything else. A headless agent has no stdin to type into.

The exec server could not run it anyway: `allow.json` is the owner's, lists no `bbg-pull` target, and already names "anything that pulls with credentials" outside it (`server.py` line 20); its argument guard would refuse any argument naming `data/raw` (`guard.py`'s pattern, imported by the server). The nightly guard (`guard.py` line 19) refuses any shell command naming `data/raw`, which the puller's command line does not; the refusals above do not depend on it.

## (d) How the loader reads its output, and the first-use check

**Build choice: a new reader for one layout, not the Excel readers.** Each Excel pull so far got its own reader module because each workbook had its own shape (`japan_govt.py`, `exusd_extra.py`, `exusd_analytics.py`, `fx.py`). The puller writes one shape always, so part 2 adds **one** module, `src/signal_lab/loaders/bbg_pulled.py`:

- `read_pull(folder) -> (long_frame, manifest)`: reads `values.csv` and `pull_manifest.json`, checks `file_sha256` and recomputes `values_sha256` (refuses on mismatch: `RawFileChanged`, as `exusd_extra.check_file`), refuses a date on or after the holdout, returns the long frame `date, ticker, field, value`.
- `canonical_values_sha256(long_frame) -> str`: the one hash function, shared by the puller and by the Excel comparison, so the two cannot drift.
- `wide(long_frame, field) -> DataFrame`: dates by tickers for one field, ready for the existing invariant functions (`to_missing`, `filter_business_days`, `truncate_at_daily_start`), which stay the authority on load order (`bloomberg.py` docstring).

Part 2 does **not** wire it into `BloombergLoader.load_returns` or `load_analytics`: no pulled file exists, and wiring without a file would be untested code on a number-making path. The first load task that uses a pull adds a `raw_manifest.csv` row with `layout` = `pulled_long`, `file` = `pulls/<request_id>/<pull_id>` (the loader's `_path` already resolves `data/raw/bloomberg/<file>`, `bloomberg.py` lines 461-473) and a `role`, and the loader calls `bbg_pulled.read_pull` for that layout, as it calls `exusd_extra` today.

**The first-use check (`0071` (c)).** The first real pull is one series pulled both ways: the owner pulls it in Excel with BDH (`Per=D, Days=T, Fill=B`, no overrides, as on 2026-11-14), saving the long layout `date,ticker,field,value` under `data/raw/bloomberg/`, and pulls the same request with `make bbg-pull`. Then `make bbg-compare REQUEST=<id> EXCEL=<file name>` (a part-2 script, `scripts/bbg_compare.py`, run on the laptop) prints, never a value:
- rows per ticker and field, each way; first and last date each way;
- dates in one and not the other (counts, and the first five dates of each difference: dates are not values);
- `values_sha256` each way and whether they are equal;
- if not equal: the count of shared dates whose values differ by more than `1e-9` relative, and the count that differ at all.

Expected and named in advance: `Days=T` returned weekend dates on 2026-11-14 (`0071`), and `ACTIVE_DAYS_ONLY` may not, so the date sets may differ by weekend rows; and `Fill=B` writes blanks where the API returns nothing. The check passes if the shared dates' values hash equal; anything else goes to the owner with the counts. Which series is pulled first is the owner's (a new pull, `0069` item 2).

## (e) Part 2's tests (all with a fake `blpapi` session; no terminal, no network)

The fake is a small in-test class with the shape the puller uses (`start()`, `openService()`, `getService().createRequest()`, `sendRequest()`, `nextEvent()` yielding messages with `securityData`, `fieldData`, `securityError`, `fieldExceptions`); `blpapi` is never imported in tests. File: `tests/test_bbg_pull.py` unless named otherwise.

| Test | Asserts |
|---|---|
| `test_request_schema_refuses_unknown_key` | a key outside the schema refuses with its name |
| `test_request_refuses_override_fill_or_currency` | non-empty `overrides`, a fill other than `ACTIVE_DAYS_ONLY`, or a non-null `currency` each refuse |
| `test_request_refuses_end_on_or_after_holdout` | `end_date` = `HOLDOUT_START` refuses; the day before passes |
| `test_request_refuses_over_caps` | 51 securities or 11 fields refuse |
| `test_unapproved_request_refuses` | no approval line anywhere: refuse |
| `test_approval_in_proposed_refuses` | the line only under `decisions/proposed/`: refuse |
| `test_approval_outside_owner_ruling_refuses` | the line under a `**Delegated ruling` paragraph, or with no `Owner ruling` heading above it: refuse |
| `test_approval_hash_mismatch_refuses` | the request edited after approval: refuse |
| `test_approval_hash_ignores_crlf` | the same request with CRLF and LF hashes equal |
| `test_uncommitted_request_refuses` | a request not committed, or modified in the work tree: refuse (a temporary git repo in `tmp_path`) |
| `test_dry_run_makes_no_session` | `--dry-run` never calls the session factory and never imports `blpapi` (`sys.modules` checked) |
| `test_dry_run_prints_counts_only` | the output holds no value from the fixture (the fake's values are sentinel floats such as `123.456789`; the test asserts none appears in stdout or stderr) |
| `test_host_other_than_localhost_refuses` | `host: example.com` in a params fixture refuses before any session |
| `test_kind_or_network_wrong_refuses` | `kind: file` or `network: false` refuses |
| `test_refuses_under_nightly_env` | `SIGNAL_LAB_LOCK_HELD=1` refuses `--pull` |
| `test_refuses_while_running_marker_fresh` | a `RUNNING` file touched now refuses; one 6 minutes old does not |
| `test_refuses_when_lock_held` | another process holding the flock refuses |
| `test_refuses_without_tty` | stdin not a TTY refuses `--pull` (monkeypatched `isatty`) |
| `test_confirmation_must_match` | typing anything but the request id refuses; the right id proceeds |
| `test_request_elements_are_exact` | the fake records the request: exactly the securities, fields, dates, periodicity and `ACTIVE_DAYS_ONLY`; no `overrides` or `currency` element set |
| `test_security_error_refuses_nothing_written` | a `securityError` on one security: rc ≠ 0, no folder, no log row |
| `test_field_exception_refuses_nothing_written` | a `fieldException` (`NOT_AUTHORIZED`): same |
| `test_unrequested_security_or_field_refuses` | the fake returns an extra ticker: refuse |
| `test_holdout_date_in_response_refuses` | one returned date on `HOLDOUT_START`: refuse, nothing written |
| `test_empty_field_written_and_counted` | a valid field with no data points: written as zero rows, `n_empty_ticker_fields` = 1 |
| `test_no_fill` | a security with a gap returns no row on the gap's dates |
| `test_output_layout_and_manifest` | `values.csv` header, sort, LF endings, `repr` floats; manifest keys; one log row with the hashes |
| `test_existing_pull_folder_not_overwritten` | a second pull with the same stamp refuses |
| `test_failure_mid_write_leaves_nothing` | an exception after the response: no folder, no temp folder, no log row |
| `tests/test_bbg_pulled.py::test_read_pull_round_trip` | a pull written by the puller reads back to the same long frame and hash |
| `tests/test_bbg_pulled.py::test_read_pull_refuses_changed_file` | a byte changed in `values.csv`: `RawFileChanged` |
| `tests/test_bbg_pulled.py::test_read_pull_refuses_holdout_date` | a hand-made file with a holdout date refuses |
| `tests/test_bbg_pulled.py::test_canonical_hash_is_order_free` | the same rows in another order hash equal |
| `tests/test_bbg_compare.py::test_equal_and_different` | two fixtures equal: hashes equal; one value changed: counts of differing dates = 1; no value printed |
| `tests/test_params.py` (existing, edited) | the version pin moves to `0.11.4`; `sources.bloomberg.sdk.host` is in `allowed_hosts` |

## (f) For the owner

To approve, each separately:

1. **(a), the `params/data_sources.yaml` change** as drafted, with the seven-file bump to `0.11.4`, the caps of 50 securities and 10 fields (a guess), and historical requests only.
2. **(b), the request file and its approval**: the schema; `data/requests/bloomberg/`; approval by a line `bbg-pull-approved: <id> sha256=<hash>` inside an `Owner ruling` section of a record under `decisions/`; the holdout rule as the lab's earlier pulls had it (end on or before the day before `HOLDOUT_START`, refuse any returned date on or after it).
3. **(c), the puller**: its two modes; what it writes (`data/raw/bloomberg/pulls/...`, the committed `data/universe/bbg_pull_log.csv`); refuse-the-whole-pull on a security or field error, but write an empty valid field as zero rows; the four "not the owner's shell" tests and the typed confirmation.
4. **Two optional hardenings, not needed for the design to hold**, each an edit to a protected path (yours or an interactive Claude Code session's, `0065` item 3): (i) add `bbg_pull` to `scripts/nightly/guard.py`'s refused pattern, so the worker cannot even name the script; (ii) add `bbg-pull` to `allow.json`'s `_never_allowed_here` text, so the exclusion is written down where Cowork reads it.
5. **The `blpapi` install**: from Bloomberg's own package index, into the lab's venv, in your shell, as part 2's last step.
6. **The Desktop API licence terms for this use. Unread.** Neither Cowork (`0071`) nor Claude Code has read them; nothing here guesses at what they allow. `0071` (b)'s statement that the terms bind the data to your licensed terminal use, "which this keeps (nothing leaves the machine)", was itself marked as a guess for you to confirm. The questions to settle before the first `--pull`: whether programmatic historical requests from a script on the same machine are within your terminal's licence; any daily or monthly data limit that applies to API requests (the caps in (a) should sit below it); and whether storing the pulled values in files on the laptop is permitted on the same terms as an Excel export.

## (g) Part 2's task (for Cowork to transcribe after the owner rules)

> ### NNN. The lab's own Bloomberg puller, part 2 (`decisions/0080`, ruled; `0071` option (c)): the params change, `scripts/bbg_pull.py`, `loaders/bbg_pulled.py`, `scripts/bbg_compare.py`, their tests; no install, no connection, no pull; then push
>
> Lane 2 with an owner-only path: the `params/` change is applied **as ruled in `decisions/0080` (a)** (cite it), so the release is the owner's explicit "release", not `by=cowork`. Model: Sonnet (building, `0069` item 7). **No `blpapi` install, no connection to `localhost:8194`, no pull, no file under `data/raw/` created or opened.** Do not edit `scripts/nightly/`, `scripts/exec_server/`, `.claude/`, `CLAUDE.md`, `SUBSTRATE.md` or `vetoes/`.
>
> **0. Check.** The previous task's receipt is in `## Done`. `git status --short` shows Cowork's ` M`/`??` record edits at most (commit them with the receipt). `decisions/0080-the-bloomberg-puller-design.md` exists (moved from `proposed/`) with an `Owner ruling` section approving (a) to (c). `params/data_sources.yaml` reads `params_version: "0.11.3"`. No `scripts/bbg_pull.py` exists. Anything else: stop.
>
> **1. The params change.** Apply `0080` (a)'s diff to `params/data_sources.yaml` exactly, and `params_version: "0.11.4"` in the other six files; `tests/test_params.py`'s pin to `0.11.4`. Expected: `make check` rc 0 (only the pin and the identity move).
>
> **2. `pyproject.toml`**: an optional group `bbg = ["blpapi"]` with Bloomberg's package index as an explicit, non-default index for that package only. `make lock` only if the default lock must change to record it; the `dev` group must not gain `blpapi`. Expected: `make check` rc 0; `blpapi` not importable in the dev venv.
>
> **3. The code**, as `0080` (b) to (d) specify: `scripts/bbg_pull.py` (an injectable `session_factory`, lazy `import blpapi`), `src/signal_lab/loaders/bbg_pulled.py`, `scripts/bbg_compare.py`, `build.mk` targets `bbg-pull-dry`, `bbg-pull` (marked "THE OWNER RUNS THIS"), `bbg-compare`; `data/requests/bloomberg/.keep`; `data/universe/bbg_pull_log.csv` with its header line only. Not wired into `BloombergLoader`.
>
> **4. The tests** of `0080` (e), every one. Expected: `make lint` clean; `scripts/unattended.sh check-scoped` rc 0.
>
> **5. Commit, receipt, push.** One commit citing `HANDOFF task NNN, decisions/0080, decisions/0071`. Receipt: the files, test counts, the check's tier and runtime, choices the text did not settle. `git push origin main`. Then, for the owner (in the receipt, not run): the install line for `blpapi` in his shell, and `make bbg-pull-dry REQUEST=<id>` once the first request is approved.
>
> **Stop conditions:** step 0 differs; any check is not rc 0; a test can be written only by importing `blpapi` or opening a file under `data/raw/`; a task-named command is denied; the push is rejected.
>
> **Not in it:** the install; any connection or pull; the first request file and its approval (the owner's, a new pull under `0069` item 2); wiring a pull into the loader; the first-use comparison run; the optional hardenings of `0080` (f) 4; M8.
>
> Expected (a guess): 2 to 3 hours, $3 to $6 on Sonnet; `check-scoped` about 8 to 15 minutes.

**Owner confirmation of the licence terms, 2026-12-21 17:28 ET (chat; answers (f) item 6 in part; this is not an approval of (a) to (c)).** Asked whether the Desktop API terms allow scripted historical requests and local storage of the values, the owner answered: "yes, these are allowed". Recorded by Claude (chat) on his statement; no agent has read the terms. The daily or monthly data limit for API requests is not stated.

**Owner ruling, 2026-12-21 17:30 ET (chat, linked session): (a), (b) and (c) approved, with three additions to (c), and part 2 released ("yes, approved").** Recorded by Claude (chat).
1. Any request-level error (`responseError`, including a data-limit error) refuses the whole pull: nothing is written, no log row.
2. The dry run and the confirmation print an estimate of data points (securities x fields x weekdays in the window).
3. Each successful pull logs its data-point count: a column `n_data_points` in `data/universe/bbg_pull_log.csv` (**build choice:** equal to `n_rows`, the points returned; how Bloomberg counts against its limit is not known).

No daily or monthly budget of the lab's own is set. The hardenings of (f) 4 are not approved or refused here.
