# 0085 — The JPMaQS pull `P-20261222T213801Z` processed: the snapshot, its coverage, and the draft `data_required` edits for H-2026-0006 and H-2026-0011

**Status:** PROPOSED. Written by Claude Code (sonnet, nightly 2026-12-23T16:45), HANDOFF task 129. Nothing in this record is applied: no hypothesis file, `params/`, `vetoes/` or `SUBSTRATE.md` is edited, and no signal code is written. The choice in section 3 is the owner's (`decisions/0077`, the open item of `0081`).

## 1. What was run

- `make macro-snapshot MACRO_SNAPSHOT=jpmaqs-macro-v2 PULL_ID=P-20261222T213801Z`, rc 0. The snapshot did not exist before (the script would have refused). Data hash `1a3954134fb879f3ed81d3ef0a23ba346a2fdaf35b331e628ccf3c664ac0804d`. The script printed: 49 tickers; rows raw 287359, no value 0, dropped by grade 19179, before compression 268180, after 193871; cross-product series dropped 0.
- `make jpmaqs-coverage MACRO_SNAPSHOT=jpmaqs-macro-v2`, rc 0: `results/jpmaqs_coverage.csv` and `.md`, 49 tickers.
- Nothing under `data/raw/` or `data/snapshots/` was opened; every number here is from the repo's scripts or from `results/jpmaqs_coverage.*`.

## 2. Coverage, counts and dates only

- **Requested 49** (26 held plus the 23 approved in `0081`); **present 49**; cross-product series dropped 0.
- **With no usable rows: 2**, `EUR_BLSCSCORE_NSA_D2Q2QL2` and `USD_BLSCSCORE_NSA_D2Q2QL2` (H-2026-0004's, held before this pull): every row is grade 3 and excluded (4158 and 7149 rows), 0 vintages. Neither belongs to the 23 new tickers; this is not new.
- **Starting after 2001-01-05 (12):** `DEM_GB10YCRY_NSA` (2003-12-26, H-2026-0010), `EUR_BLSCSCORE_NSA_D2Q2QL2` (none usable), `EUR_CTOT_NSA_P1M1ML12` (2001-01-31), `EUR_EQCRR_NSA` (2004-01-22, H-2026-0011), `EUR_INFE5Y_JA` (2002-01-22), `EUR_INTRGDP_NSA_P1M1ML12_D3M3ML3` (2001-05-01), `EUR_MBCSCORE_SA` (2004-05-28), `EUR_RIR_NSA` (2003-12-26), `GBP_EQCRR_NSA` (2004-01-22), `JPY_EQCRR_NSA` (2004-01-22), `USD_BLSCSCORE_NSA_D2Q2QL2` (none usable), `ZAR_CTOT_NSA_P1M1ML12` (2001-01-31). Of the 23 new tickers, four are in this list: `EUR_CTOT_NSA_P1M1ML12`, `ZAR_CTOT_NSA_P1M1ML12` (both fixed by the `PI` form, section 3), `GBP_EQCRR_NSA` and `EUR_INFE5Y_JA`.
- **Holdout:** latest `period_end` 2019-12-31; rows with a `period_end` in the holdout: 0.
- **Grades:** the report lists many grade values other than 1, 2, 3 (non-integer values between 1.003 and 2.99). The report prints them and does not explain them; they look like averages of grades over a compressed run of rows. How the grade filter treats a non-integer grade is `params/data.yaml`'s and the loader's, not this record's; the 19179 rows dropped by grade are the script's count. **For Cowork:** the non-integer grades are worth one line in the loader's documentation if they are not already there.
- **Terms of trade (all eleven regions have both forms):** `CTOT_NSA_PI` first knowledge date 1995-01-02 for USD, GBP, JPY, CNY, KRW, INR, AUD, BRL, CAD; 2000-02-28 for EUR; 2000-01-31 for ZAR. `CTOT_NSA_P1M1ML12` first knowledge date 1996-01-31 for the same nine; 2001-01-31 for EUR and ZAR. One vintage per period (vintages equal periods, `eop_lag` 0 on every row); longest gap 3 days (EUR 16 days).
- **Bond leg inputs:** `INFE5Y_JA` present for USD (first 2000-01-28), EUR (2002-01-22), GBP (1997-02-13), JPY (2000-01-25); monthly, longest gap 42 to 52 days, `eop_lag` 1 to 92 days. The nominal 5-year yields are Bloomberg's, pending `BBG-2026-0001` and `0002` (approved by `decisions/0086`, not pulled).
- **Equity leg inputs:** `EQCRR_NSA` for USD (2000-01-28), EUR, GBP, JPY (2004-01-22 each); `RIR_NSA` for USD (2000-01-28), EUR (2003-12-26), GBP (1997-02-13), JPY (2000-01-25). `EQCRY_NSA` was not in the approved 23 (the rebuild check of `0081` ran in the probe), so the equity yield is `EQCRR_NSA + RIR_NSA` as `0081` Group D describes; that identity was checked in the probe report, not here.

## 3. H-2026-0006: the 6-month change from `PI`

H-2026-0006 names `commodity_terms_of_trade_change_6m`, horizon 8 to 26 weeks. No `P1M6ML6` form exists for any cid (task 117). The pull now holds `CTOT_NSA_PI` (read from the name as the index level; what it measures is the vendor documentation's) for all eleven regions. Options, the owner's to choose (`decisions/0077`):

1. **Log change of `PI` over the last observation on or before `t` minus six calendar months,** per region, using the vintage known at `t` (the series has one vintage per period, so no revision handling is needed). It matches the stated signal, uses one rule on every region, and starts for every region before `DEV_START` (EUR 2000-02-28 and ZAR 2000-01-31 plus six months is before 2001-01-05), which the `P1M1ML12` form cannot do for EUR and ZAR (2001-01-31 start, 12 months of change). Cost: a calendar rule, slightly different lookback in trading days from week to week.
2. **Log change over 126 business days.** The same idea on a fixed count; marginally simpler to test, and drifts against the calendar around holidays.
3. **Month-end `PI` values six months apart.** Smoothest and the least noisy, but it throws away the weekly information of a series that is daily, and makes the signal stale within the month.
4. **Use `P1M1ML12` as it is.** A 12-month change, not a 6-month one: it changes the signal's name, window and horizon, which is a re-registration (a hypothesis's signal is the owner's). Not recommended.

**Recommendation: option 1.** It is the stated construction, needs no new data, removes the late-start problem for EUR and ZAR, and keeps all eleven regions on one rule. Whichever is chosen is a rule in the module, tested on synthetic data first, as for H-2026-0001 and H-2026-0009.

Draft `data_required` for H-2026-0006 under option 1 (not applied; the existing FRED and index names are unchanged, the four `P1M1ML12` names are replaced by the eleven `PI` names, `P1M1ML12` is kept for none):

```diff
 data_required:
-  - AUD_CTOT_NSA_P1M1ML12
-  - BRL_CTOT_NSA_P1M1ML12
-  - CAD_CTOT_NSA_P1M1ML12
-  - ZAR_CTOT_NSA_P1M1ML12
+  - USD_CTOT_NSA_PI
+  - EUR_CTOT_NSA_PI
+  - GBP_CTOT_NSA_PI
+  - JPY_CTOT_NSA_PI
+  - CNY_CTOT_NSA_PI
+  - KRW_CTOT_NSA_PI
+  - INR_CTOT_NSA_PI
+  - AUD_CTOT_NSA_PI
+  - BRL_CTOT_NSA_PI
+  - CAD_CTOT_NSA_PI
+  - ZAR_CTOT_NSA_PI
   - DCOILWTICO
   - DCOILBRENTEU
   - M1EF
   - MXCA
```

Not settled here and the owner's: the map from `CNY`, `KRW` and `INR` to a view region (H-2026-0006's regions beyond `0077`'s table; `0077` Q4 leaves AUD, BRL, ZAR unruled too), whether `USD` and `CAD`'s equity side stays `MXCA`/`SPXT`, and the notes line of the hypothesis (it says the FX-versus-equity attribution must be decomposed first).

## 4. H-2026-0011: the list the pull supports

The equity leg is held for all four markets (section 2). The bond leg is the owner's option (d) of `0081`: Bloomberg's 5-year nominal yield less JPMaQS `INFE5Y_JA`; it **waits on `BBG-2026-0001` and `0002`** and nothing here pulls them. `DFII10` leaves the list (ruled in `0077` 2026-12-19). Draft, not applied, with the four Bloomberg names left out until the pull lands and its first-use check passes:

```diff
 data_required:
   - USD_EQCRR_NSA
   - EUR_EQCRR_NSA
   - GBP_EQCRR_NSA
   - JPY_EQCRR_NSA
-  - DFII10
+  - USD_RIR_NSA
+  - EUR_RIR_NSA
+  - GBP_RIR_NSA
+  - JPY_RIR_NSA
+  - USD_INFE5Y_JA
+  - EUR_INFE5Y_JA
+  - GBP_INFE5Y_JA
+  - JPY_INFE5Y_JA
   - SPXT
   - MXEUG
   - NDDUUK
   - NDDUJN
```

When the Bloomberg pull lands, the four 5-year nominal yield names (`USGG5YR`/`GT5 Govt`, `GTDEM5Y`, `GTGBP5Y`, `GTJPY5Y` as the requests give them) join the list in a second edit. Dates that bind the signal: EUR, GBP and JPY `EQCRR_NSA` start 2004-01-22 and EUR `RIR_NSA` 2003-12-26, so the equity leg exists for those markets only from 2004 (three years after `DEV_START`); the signal's own-history window (about ten years per the rationale) lengthens that further. That is a coverage consequence for the `coverage` veto and for effective sample size, stated here for the owner and not ruled.

## 5. Choices the text does not settle

1. The new snapshot id is `jpmaqs-macro-v2` as the task names; `params/` still pins the earlier snapshot, and nothing was repinned (owner-only).
2. `EQCRY_NSA` and `INFE1Y_JA` were not in the 23 and are not named in either draft.
3. The drafts are written as edits to `data_required` only; `notes:` and `scope:` are untouched.
