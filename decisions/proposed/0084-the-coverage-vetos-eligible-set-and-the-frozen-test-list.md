# 0084 -- The `coverage` veto's eligible set and the frozen test list

**Status:** PROPOSED by Claude Code (HANDOFF task 128, revision note 1). Nothing here is applied. It transcribes the owner's ruling of 2026-12-22 16:30 ET on `decisions/proposed/0083` (d) 4 ("4a eligible set, 4b freeze the list, 4c data") and sets out what that ruling leaves open. 4c is built (`d152ca9`, and task 128 A5 for the leaderboard). 4a needs a SUBSTRATE §10 and `vetoes/` change, which is drafted as the committed patch `decisions/proposed/0084-the-coverage-vetos-eligible-set-and-the-frozen-test-list.patch` and **not applied**. 4b leaves one item open, set out in (c) as options. Every item that `decisions/0069` item 2 reserves to the owner is listed in (e), each with a recommendation. A recommendation is not a ruling.

Written 2026-12-23 by Claude Code (opus, nightly, HANDOFF task 128). **No code was run for this record, and no data file was opened.** The counts come from the lab's own label files (`data/universe/label_map.csv` and `data/universe/investable_universe.csv`), columns and counts only. Nothing under `data/raw/` or `data/snapshots/` was read.

Read for it: `decisions/proposed/0083` (all, above all F3 to F5 and the owner ruling); `SUBSTRATE.md` §2, §3, §5.2, §6, §7, §9, §10, §11; `vetoes/rules.py` (`veto_coverage`, `veto_multiple_testing`); `params/vetoes.yaml`; `params/data.yaml` (the label map's pin); `scripts/nightly_cycle.py`; `src/signal_lab/harness/experiment.py` (`run_experiment`, `_package`); `src/signal_lab/harness/hypotheses.py` (`KINDS`, `PORTFOLIO_VETOES`, `TARGET_AXES`); the `hypotheses/` files (fields `kind`, `target_axis`, `expected_expression`, `scope`, `group_by`); the committed patch.

**Convention.** Line numbers are at `fef707b`. *Known* means the code or a file says it. *Unverified* means nobody has run it, and an unverified line is never the basis for a choice.

---

## Where the search's list of tests and `m` are defined today

**No section of SUBSTRATE defines the list of tests.** `m` is defined only by implication:
- §9: "the joint distribution of all test statistics in a search is obtained from block shuffles of the signals, one permutation shared by every hypothesis in each draw", and "a search of fewer than 8 statistics is gated at g = 1" (`decisions/0045`).
- §10, row `multiple_testing`: "g = 1 when the stepdown runs over fewer than 8 statistics ... family level, then within family".
- `params/vetoes.yaml` l. 55 to 59: "m is the verdict's n_tests, the number of statistics the stepdown actually ran over".
- `vetoes/rules.py` l. 440 to 446 reads `romano_wolf.n_tests`.
- §13: the proposer runs weekly, so a "search" is in practice a cycle's batch.

So today `m` is whatever the caller of `stats.multiple_testing.gate` hands it (`0083` F5), and no cycle code calls it. The owner's 4b turns that implicit `m` into a list that is written down before any statistic is seen. Under 4b, every listed test has a statistic by the time the gate runs, because a failure after statistics are visible holds the search. So "`m` = the length of the frozen list" and the params comment's "`m` = the statistics the stepdown ran over" agree whenever the gate runs. The wording does not need to change for that reason. Whether SUBSTRATE should say where the list lives is an owner item in (e).

---

## (a) 4a: the eligible set

**The owner's rule** (`0083`, ruling of 2026-12-22): `coverage`'s 80% is measured over "the estimation-universe series the hypothesis can act on (those that form a group on its target axis and inside its scope), fixed at registration". Both thresholds are unchanged. For `region` this is ruled. For the other axes it is "not settled here", so everything below except `region` is options and a recommendation marked as the owner's.

**The population.** The estimation universe is the backbone and second tiers of `investable_universe.csv` (SUBSTRATE §5.2): **89 series (77 backbone, 12 second)**. 10 of them have no `label_map.csv` row, so no label-based eligible set can include them. These counts are from the 2026-12-22 receipt; I re-read both files today and they agree. The 19 estimation series with a non-blank `curve` are the 16 `USD` rows (cash `LD20TRUU` among them) plus `LBUTTRUU` (`USD_real`), `I02513EU` (`EUR_multi`) and `I20344US` (`EM_local_multi`). The other bond rows of the label map (the euro and gilt ladders, `I29064JP` to `I29068JP`, `BEIG1T`, `BEIG3T`, `LET1TREU`, `LP05TREU`, `I02913JP`, `LG38TRUU`) are not in the backbone or second tier.

**Axes the registry uses** (`target_axis` across `hypotheses/pending/` and `done/`): signal hypotheses use `region`, `duration`, `credit`, `real_nominal` and `cash`. Measurement hypotheses (`kind: measurement`) use `conviction`, `covariance` and `loadings`. `coverage` is not in `PORTFOLIO_VETOES` (`hypotheses.py` l. 90), so today it applies to measurement runs too.

### Per axis

| Axis | Rule | Options (owner's except `region`) | Recommendation |
|---|---|---|---|
| `region` | **Ruled:** estimation series with `region_view = yes`, inside the scope | -- | (as ruled) |
| `duration`, grouped by `curve` | -- | (a) estimation series with a non-blank `curve` label (the literal "forms a group"); (b) as (a) but `asset_group = bond` only, leaving out the cash index, whose duration is near zero | (a), the literal rule. (b) only if the owner reads cash as not "acting on" duration. |
| `duration`, scoped by `curve` and directional | -- | the scope's members, under (a) or (b) above | same choice as the row above |
| `real_nominal`, grouped by `curve` | -- | (a) as `duration` (a); (b) inflation-linked series only (`rating_class` contains "inflation-linked") | (a). Under (b) the set is one series, so `coverage` would test a single column. |
| `credit`, grouped by `[rating, hy_bucket]` | -- | (a) the estimation series that form a group under the pair (the one `hy_bucket = all` row forms none, per `0060`); (b) every series with a non-blank `rating` | (a), the literal rule |
| `credit`, directional, unscoped | -- | (a) series whose `rating` is not `Government` (they carry credit risk); (b) every series with a non-blank `rating`; (c) series with a non-zero credit loading in the exposure matrix | (a). (c) is estimated and time-varying, so it cannot be fixed at registration from labels. |
| `credit`, scoped `rating: [HY]` | -- | the scope's members | as listed |
| `cash`, directional | -- | (a) the cash instrument alone, so availability is "the signal is defined on the date"; (b) all 89 estimation series (timing cash moves the whole book); (c) `not_applicable` | (a). (b) measures what the book holds, not whether the signal exists. (c) is a veto change. |
| `conviction`, `covariance`, `loadings` (measurement) | -- | (a) all 89 estimation series (the measurement serves the whole risk model or map); (b) add `coverage` to the measurement run's `not_applicable` set; (c) for `conviction`, the union of the eligible sets of the signal hypotheses it is measured on | (a), on the plainest reading. (b) changes which vetoes judge a measurement run, which is the owner's (`decisions/0016`). |

### Per registered hypothesis (counts from the label files, not from a run)

| Hypothesis | Kind, axis, expression | Scope or grouping | Eligible-set size |
|---|---|---|---|
| H-2026-0001 | signal, region, cross-sectional | none | **46** (ruled) |
| H-2026-0006 | signal, region, cross-sectional | none | **46** (ruled) |
| H-2026-0009 | signal, region, cross-sectional | none | **46** (ruled) |
| H-2026-0011 | signal, region, cross-sectional | none | **46** (ruled) |
| H-2026-0018 | signal, region, both (to be split, `0059` item 2) | none | **46** (ruled) for each half |
| H-2026-0002 | signal, real_nominal, both | `group_by: curve` | (a) 19 (4 curve groups: USD 16, USD_real 1, EUR_multi 1, EM_local_multi 1); (b) 1 |
| H-2026-0003 | signal, duration, both | `group_by: curve` | (a) 19; (b) 18 |
| H-2026-0010 | signal, duration, cross-sectional | `group_by: curve` | (a) 19; (b) 18 |
| H-2026-0019 | signal, duration, directional | `scope: curve [USD]` | (a) 16; (b) 15 |
| H-2026-0007 | signal, credit, cross-sectional | `group_by: [rating, hy_bucket]` | (a) 18; (b) 19 |
| H-2026-0004 | signal, credit, directional | none | (a) 10 (HY 5, IG 2, Agency 1, Mixed 2); (b) 19 |
| H-2026-0005 | signal, credit, directional | none | (a) 10; (b) 19 |
| H-2026-0020 | signal, credit, directional | `scope: rating [HY]` | 5 |
| H-2026-0008 | signal, cash, directional | none | (a) 1; (b) 89 |
| H-2026-0012 | measurement, conviction | -- | (a) 89 |
| H-2026-0021 | measurement, covariance | -- | (a) 89 |
| H-2026-0013 to 0017 | measurement, loadings (in `done/`) | -- | (a) 89 |

*Known:* every count above is an estimation-tier series with a label-map row. *Unverified:* whether every series in a set carries a non-zero exposure on the axis in the exposure matrix on every date. That is a run fact, and the rule as ruled does not ask it.

**Where the set is fixed, and how a change after registration is refused.** *Build choice for part 5* (basis: SUBSTRATE §7 "written before any result is seen", and `params/data.yaml` l. 80 to 96, which already pins the label map by sha256):
- At registration the registry computes the set from the pinned label map and the estimation tier. It writes the set into the hypothesis file as `eligible_series:` (a sorted list), with `eligible_rule:` (the axis rule and the option the owner chose) and `label_map_sha256:` (the pin it was computed on). The file is committed before the hypothesis is released for a search.
- At run time, `run_experiment` copies the file's list into `RunContext.eligible_series`. It does not recompute it.
- A change is refused in two places. (1) Triage recomputes the set from the file's own `label_map_sha256` and rule, and rejects the hypothesis (`rejected`, not `blocked:*`) if the list differs. (2) When the hypothesis is put on a frozen list, its file's sha256 goes into the list (see (c)), so editing the file afterwards changes the hash and the search refuses the run.
- If the label map's pin moves later (it has moved before, `params/data.yaml` l. 83), an already-registered set is **not** recomputed. A new set means a new registration, and therefore a new hypothesis and test (SUBSTRATE §6: "the same signal under another scope is another hypothesis").
- *Known gap:* no immutability check exists for hypothesis files today (`hypotheses.py` has no hash). Part 5 adds the first one.

---

## (b) The patch (committed in `d152ca9`, not applied)

`decisions/proposed/0084-the-coverage-vetos-eligible-set-and-the-frozen-test-list.patch`, a unified diff against the working-tree bytes (CRLF kept where the files have it). It was made in memory by the 2026-12-22 run, without editing any owner-only file (that run's receipt explains why). Four files:

1. **`SUBSTRATE.md`**: §10's `coverage` row becomes "signal available for ≥ 80% of the estimation-universe series the hypothesis can act on, fixed at registration, on ≥ 90% of dates (`decisions/0084`)". A new paragraph after the measurement-hypothesis paragraph says the set is the estimation-universe series (§5.2) that form a group on the target axis and inside the scope (§6), fixed at registration and not changed after. A series outside the set neither helps nor hurts. A series in the set but absent from availability counts as unavailable. Both thresholds are unchanged. A run without its eligible set fails as a missing input.
2. **`vetoes/rules.py`** `veto_coverage`: it reads `ctx.require("eligible_series")` beside `signal_availability`. It cuts the set to `estimation_universe` when one is given, keeps order and drops duplicates. An empty result fails as a missing input. Availability is reindexed to the set with `fill_value=False`, so an absent eligible column is a gap and not a smaller denominator. The detail line names how many eligible series were absent. The same `min_universe_fraction` and `min_date_fraction` from params apply.
3. **`src/signal_lab/harness/run_context.py`**: a new field `eligible_series: list[str] | None = None`, commented as `coverage`'s denominator.
4. **`tests/test_vetoes.py`**: a helper `covered(frame)` gives the existing coverage tests an eligible set equal to their columns, so their expectations are unchanged. Three new tests: `test_coverage_without_an_eligible_set_fails_closed`, `test_coverage_is_measured_over_the_eligible_set_only` and `test_an_eligible_series_absent_from_availability_counts_as_unavailable`. The all-vetoes fixture gets `eligible_series` for `S0` to `S49`.

**No `params/` change.** Thresholds unchanged.

**Cowork's check** (HANDOFF task 128 revision note 1): "Cowork ran `git apply --check -v` on it against `fef707b`: rc 0." (four files, not applied). This run did not run `git apply` in any form (the worker's list denies it, and the revision note says not to).

**Not run:** the patch's tests. They need the patch applied, and applying it is the owner's. `ruff check` and `ruff format --check` passed on the edited copies on 2026-12-22.

**Found while writing this record** (owner and Cowork items in (e); the `.patch` is not edited here):
- P1. `params/vetoes.yaml` l. 28's comment still reads "signal available for >= 80% of the estimation universe". The patch leaves it. It is a comment, not a value, but the file is owner-only. If the owner wants it to match, it needs a one-line addition to the patch.
- P2. The patch's veto fails closed on an absent eligible set. Until part 5 fills `eligible_series` on every registered run, `coverage` still fails as a missing input for every registered run, as it does today (`0083` F4). That is no worse than today, and it is the intended order (patch, then part 5).
- P3. The patch does not touch `hypotheses.py` `PORTFOLIO_VETOES`. If the owner chooses (b) for measurement axes (`coverage` `not_applicable`), that is a further change outside the patch.

---

## (c) 4b: the frozen list

**The owner's rule:** the list of tests is fixed before any statistic is seen. A hypothesis already known to be blocked (data, or a missing module) is left off. Every run that produced a statistic stays in `m`, vetoed or not. A failure after statistics are visible holds the search. **Open:** how a left-off hypothesis is counted when it enters a later search.

### Where the list lives, and what writes it (build choices for part 5, except where marked)

- **What one entry is.** One entry is one test, a pair (hypothesis id, expression). `expected_expression: both` is already ruled: `decisions/0059` item 2, quoted in `experiment.py` l. 89 to 92 (`BOTH_MESSAGE`), says "'both' is two tests: register one hypothesis per expression", and `run_experiment` refuses `both`. So H-2026-0002, 0003 and 0018 cannot be listed until each is registered as two hypotheses. Each of those is then one entry. That re-registration is a change to a hypothesis file, which is the owner's. It is in (e).
- **One list per leaderboard.** Signal and measurement hypotheses are ranked on separate leaderboards "with multiplicity controlled separately within each" (`hypotheses.py` l. 80 to 84, `decisions/0016`). So a search has one list per kind.
- **The file.** `results/searches/<search_id>/tests.yaml`, written by a new step in `scripts/nightly_cycle.py` after triage and a pre-flight, and before the first `run_experiment`. It holds `search_id`, `kind`, `params_version`, `params_hash`, `data_snapshot_hash`, `label_map_sha256`, `g`, `alpha`, `min_shuffles`, the shuffle seed, and for each entry: `hypothesis_id`, `expression`, `family`, the hypothesis file's sha256, and `eligible_series`' length. Then come the left-off hypotheses with their `blocked:*` status. The file's sha256 is its identity.
- **Its record in the store.** The list's sha256 has to reach the store so a run can be tied to it. *Options:* (i) a new append-only table `searches(search_id, ts, kind, tests_sha256, n_tests, path)` plus `search_members(search_id, run_id, hypothesis_id, expression)`; (ii) no new table: a `hypothesis_transitions` row per entry (`pending -> listed`, `detail` = `search_id` and sha256). SUBSTRATE §11 lists the schema, so (i) changes a section the owner holds. (ii) reuses an existing table but stretches `hypothesis_transitions`' meaning. *Recommendation:* (i), with the §11 line in the same owner patch as part 5. It is in (e).
- **The pre-flight** decides "already known to be blocked" without reading any return. It uses triage's `blocked:data` and `resolve_signal_module` (`blocked:no_signal_module`). The other two `ExperimentBlocked` statuses, `no_optimiser` (`experiment.py` l. 182, in `_sigma_for`) and `no_exposure_matrix` (l. 147, `ExposureMap.from_params`), are also decided from params and the hypothesis alone, before any statistic. *Build choice:* the pre-flight checks all four, so a hypothesis blocked for any of these reasons is left off. *Basis:* the ruling's "already known to be blocked" is about what is known before statistics, and these four are. "(data or missing module)" names examples, not a closed list. If the owner reads it as closed, `no_optimiser` and `no_exposure_matrix` would instead hold the search. That is in (e).

### What refuses a run not on the list

A search run is started only from the list. `run_experiment` gains a `search` argument, and when it is given, the run's (hypothesis id, expression) and the hypothesis file's sha256 must match an entry, else `ValueError` (a loud stop, as `0083` (d) 1 rules for faults). A run with no `search` cannot carry a `romano_wolf` verdict, so it fails `multiple_testing` as a missing input. That is today's behaviour, and it keeps such a run off the candidate list.

### How `m` is read for `multiple_testing`

The gate step runs once per search, **after** every listed test has produced its statistic and its `k` block shuffles (one permutation shared across the list in each draw, SUBSTRATE §9). It calls `stats.multiple_testing.gate` with `t` and `T0` stacked in the list's order. It asserts `t.shape[0] == len(list)` and that each test's `net_ir_excess` is finite. It writes each run's `romano_wolf` dict with `n_tests = len(list)` and the list's sha256. Then `veto_multiple_testing` is evaluated for each run. **This moves `multiple_testing` out of the per-run veto pass** (`nightly_cycle.py` l. 236 applies all vetoes per run today). The other eight vetoes stay per run, and `multiple_testing` is evaluated in the search step. The verdict row is still one per run, so "every verdict is recorded" (§10) holds. `level: family_then_within` (`params/vetoes.yaml` l. 62) is applied to the same list: first over family-level statistics, then within surviving families. How a family-level statistic is formed from its members is not settled anywhere I found. It is in (e).

### "A failure after statistics are visible holds the search"

Once the first listed test's statistic exists, any listed test that ends without a statistic **holds the search**. That covers an `ExperimentBlocked` raised in the run, a non-finite `net_ir_excess`, and a loud stop. Holding means:
- the run's own row is recorded as usual (its `blocked:*` status, or nothing for a loud stop, per `0083` (d) 1);
- no `romano_wolf` verdict is written for any test on the list, so every run of that search fails `multiple_testing` as a missing input and none can be a candidate;
- a `searches` row (or transition) records `status = held`, with the entry that failed;
- the cycle exits non-zero (a new code, e.g. 4, "search held"), so the morning review sees it.

The search resumes only by re-running the failed entry on the same list, the same snapshot and the same seeds, once the fault is fixed. A new list is a new search. *Basis:* the ruling, SUBSTRATE §3 (multiplicity is the central risk) and `0083` (d) 4b's argument: dropping a member after statistics are visible is selection on an outcome of the data.

### The open item: how a left-off hypothesis is counted when it enters a later search (the owner's)

Romano and Wolf's stepdown controls the error rate over the set of hypotheses whose joint null distribution it uses, and no further (Romano and Wolf 2005, "Stepwise multiple testing as formalized data snooping", *Econometrica* 73(4), 1237-1282, doi:10.1111/j.1468-0262.2005.00615.x; the g-FWER form: Romano and Wolf 2007, "Control of generalized error rates in multiple testing", *Annals of Statistics* 35(4), 1378-1408, doi:10.1214/009053606000001622). Harvey, Liu and Zhu (2016), "... and the cross-section of expected returns", *Review of Financial Studies* 29(1), 5-68, doi:10.1093/rfs/hhv059, argue for counting every test ever tried. *These references are from memory. This run fetched none of them, so the harness's resolver must confirm them, as SUBSTRATE §7 requires.*

*Update (Cowork review, 2026-12-23 afternoon): the three references were looked up by web search: authors, titles, journals, volume and issue, pages and DOIs as written above match the publishers' and RePEc records (econometricsociety.org for the 2005 paper; projecteuclid.org for the 2007 paper; RePEc oup:rfinst v29 i1 p5-68 for Harvey, Liu and Zhu). The content claims attributed to them were not re-read here.*

| Option | What happens | Effect on error control | Basis |
|---|---|---|---|
| **A.** A new search of its own (its own `m`) | The late hypothesis is gated alone, or with other late entrants | Exact within that search. But a lone entrant has `m = 1`, so g = 1 at 5% (`0045`): the most lenient gate a test can get. It rewards being blocked and arriving late, and across searches the lab's false passes add up search by search. | RW 2005: control is per joint set. Nothing ties searches together. |
| **B.** It joins the next search's list, so that search's `m` grows by its entries | The late hypothesis is one more entry in the next frozen list, shuffled jointly with the rest | Exact within the next search, at that search's `m`. It is neither favoured nor penalised against the tests it is gated with. The first search's verdicts are untouched (append-only). Clean provided it is put on the list before that search's statistics are seen, which 4b already requires. | RW 2005/2007 applied to the next search's joint set |
| **C.** It is tested against the first search's frozen `m` plus one | The first search's stepdown is re-run with one more member | Exact only if the first search's joint distribution is recomputed with the same shared permutations, which the stored seeds allow. But it changes the critical values, and so possibly the verdicts, of tests already reported, and the store is append-only (§2, §11). The late test is also evaluated knowing the earlier results. | RW 2005 joint set, but against §2 and §11 |
| **D.** Cumulative `m`: every search's `m` counts every test listed in any earlier search, plus the late one | The bar rises with the lab's whole history | The most conservative: it controls the error over everything ever tried. Power falls each cycle, and SUBSTRATE §3 already measures power at about a third for IC 0.70. | HLZ 2016 |

**Recommendation (the owner's):** **B.** It is the only option that keeps every search's control exact without rewriting a reported verdict (against C) and without a lenient lone gate (against A). The late hypothesis was left off for a reason that is not an outcome (data or a module missing), so putting it on the next list is not selection on results. D is a legitimate stricter policy, but it is a choice about the lab's whole error budget (SUBSTRATE §9's last bullet makes that an owner decision, like `0043`), not a counting rule for late entrants.

---

## (d) Part 5's specification (for Cowork to transcribe once the owner applies (b) and rules (a)'s other axes and (c)'s open item)

> ### 1NN. The pre-M8 wiring, part 5: `signal_availability` and `eligible_series` on a registered run; the frozen test list; the search's stepdown (`decisions/0084`, once ruled and the patch applied); synthetic tests only; then push
>
> **Lane:** `src/signal_lab/harness/hypotheses.py`, `src/signal_lab/harness/experiment.py`, `src/signal_lab/harness/search.py` (new), `src/signal_lab/results/store.py` (only if the owner chose table option (i)), `scripts/nightly_cycle.py`, `scripts/digest.py`, `tests/test_hypotheses.py`, `tests/test_experiment.py`, `tests/test_signals_contract.py`, `tests/test_scripts.py`, `tests/test_search.py` (new), and this file's receipt. **No edit to `vetoes/`, `params/`, `SUBSTRATE.md`, `signals/`. No real-data run. Every snapshot built with source `synthetic`.** The M8 guard of `0077` (2026-12-20) stays.
>
> **0. Check.** `decisions/0084-*` exists (out of `proposed/`), with the owner's rulings on (a)'s other axes and (c)'s open item. `vetoes/rules.py` `veto_coverage` reads `eligible_series` (the patch is applied). `RunContext.eligible_series` exists. Anything else: stop.
>
> **1. The eligible set** (`hypotheses.py`):
> - `eligible_series_for(hypothesis, label_map, universe) -> list[str]`, one rule per axis as ruled. It applies the scope, then the grouping (`0057`, `0060`), keeps the estimation tier only and returns a sorted list. An axis with no ruled rule raises `ValueError` (a fault, loud).
> - Registration writes `eligible_series`, `eligible_rule` and `label_map_sha256` into the hypothesis file. Triage recomputes from the file's own pin and rule and **rejects** a mismatch, with reason `eligible set changed after registration`.
> **2. Availability** (`experiment.py`): `run_experiment` sets `result.run_context.signal_availability`, a bool frame of rebalance dates × eligible series. A series is available on a date when the view it receives is defined: for a grouped signal, its group's score is not NaN. For a directional signal, the axis score is not NaN. It also sets `eligible_series` from the file. No metric is added.
> **3. The list** (`search.py`): `freeze(kind, triage, preflight, params, snapshot) -> SearchList` writes `results/searches/<search_id>/tests.yaml` (fields of (c)) and returns it with its sha256. `preflight(hypothesis, params)` returns the `blocked:*` status or `None` without reading a return. A hypothesis with `expected_expression: both` is refused at `freeze` (`decisions/0059` item 2), with a loud `ValueError`. The store row is written as the owner chose in (e).
> **4. The cycle** (`nightly_cycle.py`): triage, then the pre-flight, then `freeze` (one list per kind), then run each entry (`run_experiment(..., search=entry)`), recording rows and eight vetoes per run as today. Then the search step: if every entry has a finite `net_ir_excess` and its shuffles, call `gate` with the stacked `t`, `T0`, write each run's `romano_wolf` (`n_tests = len(list)`, the list's sha256) and evaluate `multiple_testing`. Otherwise mark the search `held`, write no `romano_wolf`, and exit with the held code.
> **5. The digest:** one line per search (id, kind, `m`, status `gated` or `held`, and the held entry).
>
> **Tests** (synthetic; planted modules as `tests/test_signals_contract.py` does):
> - S1 `eligible_series_for` gives the counts of `0084` (a) on the committed label files, for every registered hypothesis, under the ruled options.
> - S2 an edited `eligible_series` in a registered file is rejected by triage.
> - S3 a grouped planted signal NaN for one group: `signal_availability` is False on exactly that group's eligible series, and `coverage` reads the expected fraction.
> - S4 the list is written before the first `run_experiment` call (a planted module records the file's existence when called).
> - S5 a `blocked:data` and a `no_signal_module` hypothesis are left off the list and absent from `m`.
> - S6 a run whose (id, expression) or file hash is not on the list raises `ValueError`.
> - S7 a listed test that raises `ExperimentBlocked` after another listed test completed holds the search: no `romano_wolf` for any member, every member fails `multiple_testing` as missing, the exit code is the held code, and the store records `held`.
> - S8 a vetoed run (e.g. `cash` failed) stays in `m`: `n_tests` equals the list length.
> - S9 `m` below 8 gives g = 1 in the written verdict (`0045`). `m` of 8 or more gives g = 2.
> - S10 a measurement list and a signal list in the same cycle are gated separately.
> - S11 `test_every_blocked_status_is_distinct_and_specific` unchanged and passing.
>
> **Gate:** `make lint`; `scripts/unattended.sh check-scoped` rc 0 (likely FULL). One commit citing this task, then `git push origin main`.
>
> **Stop conditions:** step 0 differs; any existing test changes expectation other than by `multiple_testing` moving to the search step (report which and why); a task-named command is denied; the push is rejected.
>
> **Not in this task:** opening the search; any threshold, `g`, `alpha` or `min_shuffles`; the family-level statistic if the owner has not ruled it (then the search step runs within-family only and says so, or stops: the owner's choice in (e)).
>
> Expected: 2 to 4 hours on Opus; a candidate for two tasks (1 to 2, then 3 to 5).

---

## (e) The owner's items, and the build choices

### Reserved to the owner (`decisions/0069` item 2), each with a recommendation

1. **Apply the patch of (b)** (SUBSTRATE §10, `vetoes/rules.py`, `run_context.py`, `tests/test_vetoes.py`). The patch's tests have not been run. *Recommendation:* apply it, then run `make check-full`.
2. **P1:** whether `params/vetoes.yaml` l. 28's comment should match the new wording (one line, owner-only). *Recommendation:* yes, in the same patch. Cowork can add the hunk. This record does not edit the `.patch`.
3. **The eligible set for `duration` and `real_nominal` grouped by `curve`:** (a) every curve-labelled estimation series, or (b) without cash (`duration`) or inflation-linked only (`real_nominal`). *Recommendation:* (a), the literal "forms a group".
4. **The eligible set for directional `credit`, unscoped:** (a) non-`Government` rating, (b) any rating, (c) a non-zero credit loading. *Recommendation:* (a).
5. **The eligible set for `credit` grouped by `[rating, hy_bucket]`:** (a) the series that form a group, (b) any rating. *Recommendation:* (a).
6. **The eligible set for `cash`:** (a) the cash instrument, (b) all 89, (c) `not_applicable`. *Recommendation:* (a).
7. **Measurement axes (`conviction`, `covariance`, `loadings`):** (a) all 89, (b) `coverage` made `not_applicable` for measurement runs (P3, outside the patch), (c) for `conviction`, the union of the measured signals' sets. *Recommendation:* (a).
8. **The open item of 4b, a left-off hypothesis entering later:** A, B, C or D of (c). *Recommendation:* B.
9. **H-2026-0002, 0003 and 0018 carry `expected_expression: both`,** which `decisions/0059` item 2 says must be registered as one hypothesis per expression. `run_experiment` refuses them as they stand, so they cannot go on a frozen list. *Recommendation:* split each into two registrations before the first search (a hypothesis's signal or direction is the owner's; the split changes neither). Each half is one entry in `m`.
10. **Whether "already known to be blocked" covers `no_optimiser` and `no_exposure_matrix`** (both decided before any statistic), or only data and a missing module. *Recommendation:* all four.
11. **Where the list's record lives:** (i) new `searches` and `search_members` tables (a SUBSTRATE §11 schema line), or (ii) `hypothesis_transitions` rows. *Recommendation:* (i).
12. **The family-level statistic** for `level: family_then_within`: how a family's statistic is formed from its members. Nothing I read settles it. *Recommendation:* a ruling before part 5. Until then the search step runs within-family only and says so in every verdict's detail.
13. **Whether SUBSTRATE §9 or §10 should say that `m` is the frozen list's length** (today it is implicit, see the opening section). *Recommendation:* yes, one sentence in §9 with part 5's patch.

### Build choices this record made, with their basis

- (i) Counts reused from the 2026-12-22 receipt (89, 77, 12, 10 unlabelled, 46, 19, 16, 5, 18) and checked today against the two files. The extra counts (10 non-government ratings, 18 and 15 without cash, 1 inflation-linked) were read from the same files today. *Basis:* the revision note allows reuse and asks for a recount of anything new.
- (ii) The eligible set is written into the hypothesis file at registration, with the label map's pin, and checked by triage. *Basis:* SUBSTRATE §7 (written before any result) and the existing pin in `params/data.yaml`.
- (iii) One list per kind (signal, measurement). *Basis:* `hypotheses.py` l. 80 to 84 and `0016`.
- (iv) `multiple_testing` moves to a search step after all listed runs. *Basis:* §9 (one joint distribution per search). A per-run evaluation cannot see the other statistics.
- (v) Held means no `romano_wolf` for any member, so `multiple_testing` fails as a missing input. *Basis:* §10's fail-closed rule. No new veto or threshold is needed.
- (vi) The references in (c) are from memory and were not fetched. *Basis:* SUBSTRATE §7's resolver, which must confirm them.
- (vii) The `.patch` was neither edited nor applied, and `git apply` was not run. *Basis:* revision note 1.
