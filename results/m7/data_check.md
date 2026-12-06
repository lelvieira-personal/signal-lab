# M7 pre-M8 data check (HANDOFF task 112, decisions/0077)

How often each input of the two built modules is live on the lab's real panels. Counts, shares, dates and day-gaps only; no module run, no score, nothing in the store. Dates: the 991 rebalance dates `run_experiment` hands a module (`universe.dates`), 2001-01-05 to 2019-12-27. JPMaQS pull `P-20261002T032635Z`, read through `JPMaQSLoader.load_macro` (grade 3 excluded) and `macro.as_of(t)`.

## H-2026-0001 (growth)

Rules from `signals/growth.py`: `STALE_AFTER` = 100 days, `MIN_COMPONENT_HISTORY` = 52 values, six consecutive months for the `D3M3ML3` form. Shares are of the dates from the series' first knowable value to the last date.

| series | first knowable | periods by 2019-12-31 | release gap median / p95 / max (d) | gaps > 100 d | age median / p95 / max (d) | (i) 100-day | (ii) six-month | (iii) both | (iv) + 52 |
|---|---|---|---|---|---|---|---|---|---|
| `USD_INTRGDP_NSA_P1M1ML12_D3M3ML3` | 2001-01-05 | 252 | 30 / 33 / 34 | 0 | 16 / 30 / 32 | 100.0% | n/a | 100.0% | 94.9% |
| `EUR_INTRGDP_NSA_P1M1ML12_D3M3ML3` | 2001-05-04 | 225 | 31 / 33 / 33 | 0 | 12 / 25 / 27 | 100.0% | n/a | 100.0% | n/a |
| `GBP_INTRGDP_NSA_P1M1ML12_D3M3ML3` | 2001-01-05 | 252 | 31 / 34 / 53 | 0 | 23 / 42 / 51 | 100.0% | n/a | 100.0% | n/a |
| `JPY_INTRGDP_NSA_P1M1ML12_D3M3ML3` | 2001-01-05 | 252 | 30 / 33 / 33 | 0 | 0 / 46 / 58 | 100.0% | n/a | 100.0% | n/a |
| `USD_MBCSCORE_SA` | 2001-01-05 | 359 | 30 / 35 / 35 | 0 | 1 / 14 / 16 | 100.0% | 100.0% | 100.0% | 94.9% |
| `USD_UNEMPLRATE_SA_3MMAV5YMA` | 2001-01-05 | 361 | 28 / 35 / 46 | 0 | 17 / 30 / 48 | 100.0% | 100.0% | 100.0% | 94.9% |

US composite, live components under rule (iv), share of all dates: 0: 5.1%, 1: 0.0%, 2: 0.0%, 3: 94.9%; from its first live date (2001-12-28): 0: 0.0%, 1: 0.0%, 2: 0.0%, 3: 100.0%.

Rows the loader excludes at grade 3 (the whole pull, before compression; the table above is after it): `USD_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0, `EUR_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0, `GBP_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0, `JPY_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0, `USD_MBCSCORE_SA` 3806, `USD_UNEMPLRATE_SA_3MMAV5YMA` 0.

### The rules against the 20% line

- (i) the 100-day rule alone: NaN share at or below 20% for every series it applies to (`USD_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0.0%, `EUR_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0.0%, `GBP_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0.0%, `JPY_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0.0%, `USD_MBCSCORE_SA` 0.0%, `USD_UNEMPLRATE_SA_3MMAV5YMA` 0.0%).
- (ii) the six-month rule alone: NaN share at or below 20% for every series it applies to (`USD_MBCSCORE_SA` 0.0%, `USD_UNEMPLRATE_SA_3MMAV5YMA` 0.0%).
- (iii) both: NaN share at or below 20% for every series it applies to (`USD_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0.0%, `EUR_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0.0%, `GBP_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0.0%, `JPY_INTRGDP_NSA_P1M1ML12_D3M3ML3` 0.0%, `USD_MBCSCORE_SA` 0.0%, `USD_UNEMPLRATE_SA_3MMAV5YMA` 0.0%).
- (iv) both plus the 52-value minimum: NaN share at or below 20% for every series it applies to (`USD_INTRGDP_NSA_P1M1ML12_D3M3ML3` 5.1%, `USD_MBCSCORE_SA` 5.1%, `USD_UNEMPLRATE_SA_3MMAV5YMA` 5.1%). The 52-value burn-in costs live dates inside the development window (the 0077 addendum of 2026-12-06 asks): `USD_INTRGDP_NSA_P1M1ML12_D3M3ML3` 51 dates, live from 2001-12-28, `USD_MBCSCORE_SA` 51 dates, live from 2001-12-28, `USD_UNEMPLRATE_SA_3MMAV5YMA` 51 dates, live from 2001-12-28.

## H-2026-0009 (trend)

No loader builds `SignalInputs.prices` yet (nothing under `src/` constructs it); the weekly levels are taken as M8 would see them from the Bloomberg loader's daily levels on the development window (`bloomberg_universe(params).panel.levels`, the panel `run_experiment` uses): at each rebalance date, the index's last daily level on or before it, live when 6 days old or less (`trend.MAX_LEVEL_AGE`), no fill. 53 levels means 53 consecutive live weekly levels (52 returns). The panel is clipped at DEV_START, so a first level on the window's first day is the clip, not the index's history.

| index | first daily level in the window | first date with 53 weekly levels | level <= 6 d old | dates older than 6 d | dates with no level | age median / p95 / max (d) |
|---|---|---|---|---|---|---|
| `SPXT` | 2001-01-05 | 2002-01-04 | 100.0% | 0 | 0 | 0 / 0 / 1 |
| `MXEUG` | 2001-01-05 | 2002-01-04 | 100.0% | 0 | 0 | 0 / 0 / 0 |
| `NDDUUK` | 2001-01-05 | 2002-01-04 | 100.0% | 0 | 0 | 0 / 0 / 0 |
| `NDDUJN` | 2001-01-05 | 2002-01-04 | 100.0% | 0 | 0 | 0 / 0 / 0 |
| `M1EF` | 2001-01-05 | 2002-01-04 | 100.0% | 0 | 0 | 0 / 0 / 0 |

### The rules against the 20% line

- The 6-day level rule: dates without a level 6 days old or less, at or below 20% for every index (`SPXT` 0.0%, `MXEUG` 0.0%, `NDDUUK` 0.0%, `NDDUJN` 0.0%, `M1EF` 0.0%).
- The 53-level requirement (52 returns): first date with 53 weekly levels: `SPXT` 2002-01-04, `MXEUG` 2002-01-04, `NDDUUK` 2002-01-04, `NDDUJN` 2002-01-04, `M1EF` 2002-01-04.

- Seconds: 46.1. Load before `0.35 0.41 0.26 2/442 38578`, after `0.79 0.52 0.30 1/441 38613`. Threads `{'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'RAYON_NUM_THREADS': '1'}`.
