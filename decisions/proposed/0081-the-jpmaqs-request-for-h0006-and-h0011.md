# 0081 -- The one JPMaQS request for H-2026-0006 and H-2026-0011 (OWNER-QUEUE L47)

**Status:** PROPOSED, for the owner. Drafted by Cowork (afternoon review, 2026-12-19) as the queue note of 2026-12-19 11:50 ET asks ("After 118: Cowork drafts the one JPMaQS request (L47) for the owner's approval"). A new data pull is the owner's (`decisions/0069` item 2). Nothing here edits `data/jpmaqs/request.txt`, runs a pull, or opens anything under `data/raw/`.

**Sources:** `decisions/0077` owner rulings of 2026-12-07, 2026-12-19 11:13 and 11:35; HANDOFF tasks 115, 117 and 118 receipts; the names-only CSVs `data/requests/jpmaqs_name_search_H-2026-0006.csv`, `..._H-2026-0011.csv`, `..._H-2026-0011_eq.csv` (every ticker below was checked to appear in them, 2026-12-19 afternoon); `results/jpmaqs_coverage.md` for what the lab already holds; `scripts/jpmaqs_pull.py` and `data/jpmaqs/request.txt` for how a pull runs.

## The draft ticker list

### Group A -- H-2026-0006, commodity terms of trade (14 tickers)
`CTOT_NSA_PI` and `CTOT_NSA_P1M1ML12` for USD, EUR, GBP, JPY, CNY, KRW, INR:

```
USD_CTOT_NSA_PI         USD_CTOT_NSA_P1M1ML12
EUR_CTOT_NSA_PI         EUR_CTOT_NSA_P1M1ML12
GBP_CTOT_NSA_PI         GBP_CTOT_NSA_P1M1ML12
JPY_CTOT_NSA_PI         JPY_CTOT_NSA_P1M1ML12
CNY_CTOT_NSA_PI         CNY_CTOT_NSA_P1M1ML12
KRW_CTOT_NSA_PI         KRW_CTOT_NSA_P1M1ML12
INR_CTOT_NSA_PI         INR_CTOT_NSA_P1M1ML12
```

Why these two forms: no 6-month change form (`P1M6ML6`) exists for any cid (task 117), while H-2026-0006 names a 6-month change. `PI` (read from the name as the index level; what it measures is the vendor documentation's) is what a stated 6-month construction would be computed from. `P1M1ML12` is the form the lab already holds for AUD, BRL, CAD and ZAR, so the 12-month form stays available for all eleven. DEM has no CTOT; EUR carries it.

### Group B -- H-2026-0006, the four regions already held, in the `PI` form (4 tickers, recommended)
`AUD_CTOT_NSA_PI`, `BRL_CTOT_NSA_PI`, `CAD_CTOT_NSA_PI`, `ZAR_CTOT_NSA_PI`. If the stated construction is a 6-month change from `PI`, all eleven regions need it; without these, the re-registration would mix forms across regions.

### Group C -- H-2026-0011, the bond leg (4 tickers)
`USD_GB05YRYLD_NSA`, `GBP_GB05YRYLD_NSA`, `JPY_GB05YRYLD_NSA`, `DEM_GB05YRYLD_NSA` (the 11:35 ruling: JPMaQS 5-year real yields, DEM for the euro area, `DFII10` dropped).

### Group D -- H-2026-0011, the equity yield rebuild, choice (i) (5 tickers)
`USD_EQCRY_NSA`, `EUR_EQCRY_NSA`, `GBP_EQCRY_NSA`, `JPY_EQCRY_NSA`, and `GBP_EQCRR_NSA` (the lab holds `EQCRR_NSA` for USD, EUR, JPY and `RIR_NSA` for USD, EUR, GBP, JPY already). The equity yield is `EQCRR_NSA + RIR_NSA` if `EQCRR` nets exactly `RIR`; `EQCRY_NSA` is the second route to the same yield, which the check compares against.

### Group E -- for the rebuild check only (4 tickers, optional)
`USD_INFE1Y_JA`, `EUR_INFE1Y_JA`, `GBP_INFE1Y_JA`, `JPY_INFE1Y_JA`. **This is a guess about Macrosynergy's construction:** if `EQCRY` nets a nominal 1-month rate `i` and `EQCRR` nets the real rate `RIR = i - pi_e`, then `EQCRY - EQCRR = -pi_e`, and with no nominal short-rate name in the catalogue (task 118), the only way to test that on data is against the inflation expectation `RIR` uses. Whether that is `INFE1Y_JA` or another form is not established; the documentation should be read first. Leave Group E out if the documentation settles the identity.

**Totals:** A + C + D = 23 tickers (the minimum); + B = 27 (recommended); + E = 31.

## How it would run (unchanged machinery)
`scripts/jpmaqs_pull.py` reads `data/jpmaqs/request.txt`, writes a new `data/raw/jpmaqs/P-<UTC>/` and never overwrites; you run it in your shell (`set -a; source .env; set +a; make jpmaqs-pull`). It ends the day before `HOLDOUT_START`. The API returns the cross product of the requested cids and xcats; the loader filters back to the named list (`request.txt` header).

**Open build point (Cowork's to rule after your approval, not yours):** append these names to the existing 26 in `request.txt` (one pull holds everything; the new pull's values for the 26 old tickers can be compared with the old pull's as an integrity check) or write a second request file. Recommendation: append. A follow-up task then edits H-2026-0006's and H-2026-0011's `data_required` and `data/requests/*.yaml` and wires the snapshot.

## What you are asked
1. Approve groups A, C and D (the minimum), and say yes or no to B (recommended: yes) and E (recommended: yes unless you read the documentation first).
2. Then either edit `data/jpmaqs/request.txt` yourself, or say so and Cowork writes a task that appends the approved names (a names-only edit, no pull) for you to run the pull after.
3. Not asked now: H-2026-0006's stated 6-month construction from `PI` (yours, after the pull, as ruled 2026-12-07), and the design of the equity-yield rebuild check (a task after the pull).

## What this record does not decide
Any series' use in a signal; H-2026-0006's construction; whether the rebuild passes; the Bloomberg puller (`decisions/proposed/0080`).
