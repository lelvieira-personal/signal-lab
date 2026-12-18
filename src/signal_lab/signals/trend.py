"""
trend: H-2026-0009, `multi_horizon_price_trend_1_3_12m` (decisions/0077 Q1 and Q4, HANDOFF task 110).

Per index of the hypothesis file (SPXT, MXEUG, NDDUUK, NDDUJN, M1EF), at each rebalance date `t`:
the trailing 4, 13 and 52-week total returns of the universe's weekly levels, ending at the last
weekly level on or before `t`. Each is divided by its trailing volatility times `sqrt(lookback)`
and the three are averaged (decisions/0077 "For the owner" item 2 (b)). The volatility is
the standard deviation (`ddof=1`) of the 52 weekly returns to `t`, a fitted parameter reported as
`parameter_usage` rows `trendvol_<hypothesis id>`. A score needs all three lookbacks, so it is NaN
before 52 weeks of levels.

Groups (decisions/0077 Q4 rule 1): SPXT -> US, MXEUG and NDDUUK -> Developed Europe (the
equal-weighted mean of the two present at `t`, "For the owner" item 1 (a)), NDDUJN ->
Japan, M1EF -> EM. `LUACTRUU` is not read ("For the owner" item 5).

Built on the record's defaults behind `pending_owner` (HANDOFF task 110); the owner ruled items
1 (a) and 2 (b) on 2026-12-07 (decisions/0077, owner ruling of 2026-12-07 08:44 ET), the forms
built here, so the registry entry carries no `pending_owner` (HANDOFF task 116).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from signal_lab.loaders.holdout import enforce_holdout
from signal_lab.signals import (
    OBSERVATION_COLUMNS,
    PARAMETER_COLUMNS,
    SignalInputs,
    SignalScores,
)

SIGNAL = "multi_horizon_price_trend_1_3_12m"

LOOKBACKS = (4, 13, 52)  # weeks: one, three and twelve months ("1_3_12m")
VOL_WINDOW = 52  # weekly returns to `t` (decisions/0077 "For the owner" item 2 (b))
# a weekly level older than this before `t` is not `t`'s close (no forward fill, SUBSTRATE section 2)
MAX_LEVEL_AGE = pd.Timedelta(days=6)

# decisions/0077 Q4 rule 1: each index by its own `region` label
INDEX_REGION = {
    "SPXT": "US",
    "MXEUG": "Developed Europe",
    "NDDUUK": "Developed Europe",
    "NDDUJN": "Japan",
    "M1EF": "EM",
}
GROUPS = ("US", "Developed Europe", "Japan", "EM")


def _per_index(levels: pd.Series) -> tuple[pd.Series, pd.Series]:
    """The trend and its volatility on the series' own weekly dates (NaN where not computable)."""
    weekly = levels / levels.shift(1) - 1.0
    vol = weekly.rolling(VOL_WINDOW, min_periods=VOL_WINDOW).std(ddof=1)
    vol = vol.where(vol > 0)
    parts = [
        (levels / levels.shift(lookback) - 1.0) / (vol * np.sqrt(lookback))
        for lookback in LOOKBACKS
    ]
    # all three lookbacks are needed: a plain sum over three, NaN if any is NaN
    trend = sum(parts) / len(LOOKBACKS)
    return trend, vol


def multi_horizon_price_trend_1_3_12m(
    hypothesis, inputs: SignalInputs, dates: pd.DatetimeIndex
) -> SignalScores:
    prices = inputs.prices
    if prices is None:
        raise ValueError(f"{SIGNAL}: no weekly price levels were handed in (SignalInputs.prices)")
    missing = [t for t in INDEX_REGION if t not in prices.columns]
    if missing:
        raise ValueError(f"{SIGNAL}: the weekly levels do not hold {missing}")
    dates = pd.DatetimeIndex(dates)
    enforce_holdout(dates, inputs.params, f"{SIGNAL} dates")
    levels_all = prices[list(INDEX_REGION)].sort_index()
    levels_all = levels_all[levels_all.index <= dates.max()] if len(dates) else levels_all.iloc[0:0]
    level_dates = pd.DatetimeIndex(levels_all.index)

    # the weekly level each rebalance date reads: the last on or before `t`, within six days
    pos = level_dates.searchsorted(dates, side="right") - 1
    valid = pos >= 0
    safe = np.where(valid, pos, 0)
    if len(level_dates):
        read_on = pd.DatetimeIndex(level_dates[safe]).where(valid)
        valid &= np.asarray((dates - read_on) <= MAX_LEVEL_AGE, dtype=bool)
    else:
        read_on = pd.DatetimeIndex([pd.NaT] * len(dates))
        valid[:] = False

    per_index: dict[str, pd.Series] = {}
    obs_rows: list[pd.DataFrame] = []
    par_rows: list[pd.DataFrame] = []
    window = max(max(LOOKBACKS), VOL_WINDOW)  # 52 returns back: 53 levels
    parameter = f"trendvol_{hypothesis.id}"
    for ticker in INDEX_REGION:
        trend, vol = _per_index(levels_all[ticker])
        values = (
            np.where(valid, trend.to_numpy()[safe], np.nan)
            if len(level_dates)
            else np.full(len(dates), np.nan)
        )
        per_index[ticker] = pd.Series(values, index=dates)
        scored = np.flatnonzero(valid & ~np.isnan(values))
        if not len(scored):
            continue
        # what was read: the levels from 52 weeks back to the one on or before `t`
        rows = [
            pd.DataFrame(
                {
                    "series_id": ticker,
                    "period_end": level_dates[pos[i] - window : pos[i] + 1],
                    "knowledge_date": level_dates[pos[i] - window : pos[i] + 1],
                    "used_on_date": dates[i],
                }
            )
            for i in scored
        ]
        obs_rows.extend(rows)
        par_rows.append(
            pd.DataFrame(
                {
                    "instrument": ticker,
                    "parameter": parameter,
                    "store_week": pd.NaT,
                    "fitted_through": read_on[scored],
                    "used_on_date": dates[scored],
                }
            )
        )

    scores = pd.DataFrame(
        {
            "US": per_index["SPXT"],
            # decisions/0077 Q4 rule 2: the mean of the two present (one when the other is NaN)
            "Developed Europe": pd.concat([per_index["MXEUG"], per_index["NDDUUK"]], axis=1).mean(
                axis=1, skipna=True
            ),
            "Japan": per_index["NDDUJN"],
            "EM": per_index["M1EF"],
        },
        index=dates,
    ).astype(float)

    observation_usage = (
        pd.concat(obs_rows, ignore_index=True)
        if obs_rows
        else pd.DataFrame(columns=list(OBSERVATION_COLUMNS))
    )
    parameter_usage = (
        pd.concat(par_rows, ignore_index=True)
        if par_rows
        else pd.DataFrame(columns=list(PARAMETER_COLUMNS))
    )
    notes = {
        "dates": int(len(dates)),
        "dates_scored_by_group": {g: int(scores[g].notna().sum()) for g in GROUPS},
        "dates_without_a_level_within_6_days": int((~valid).sum()),
    }
    return SignalScores(
        scores=scores,
        observation_usage=observation_usage[list(OBSERVATION_COLUMNS)],
        parameter_usage=parameter_usage[list(PARAMETER_COLUMNS)],
        groups={g: g for g in GROUPS},
        notes=notes,
    )
