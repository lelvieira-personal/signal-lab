"""
growth: H-2026-0001, `growth_surprise_vs_trend_3m` (decisions/0077 Q1 and Q4, HANDOFF task 110).

At each rebalance date `t`, from what the macro panel knew at `t` (`macro.as_of(t)`, the latest
vintage of each period with `knowledge_date <= t`):

* per country (USD, EUR, GBP, JPY), `<cid>_INTRGDP_NSA_P1M1ML12_D3M3ML3`, the latest period, as
  delivered (already differenced);
* for the US also `USD_MBCSCORE_SA` and the unemployment gap `USD_UNEMPLRATE_SA_3MMAV5YMA`, each in
  the `D3M3ML3` form computed here: the mean of the latest three monthly periods less the mean of
  the three before, all six months present; the gap with a negative sign (the hypothesis file's
  notes);
* the US composite (decisions/0077 "For the owner" item 4 (a)): each of the three US
  components standardised by its own expanding mean and standard deviation (`ddof=1`) over its
  values on the rebalance dates up to and including `t` (each known at its date), live from
  `MIN_COMPONENT_HISTORY` values; then the equal-weighted mean of the live ones. The fitted
  standardisation is reported as `parameter_usage` rows `component_<hypothesis id>`;
* a component whose latest knowable `period_end` is more than 100 days before `t` is NaN at `t`
  (decisions/0077 Q1). This limit is a default for synthetic tests only: the reviewer of 0077
  (HANDOFF task 107, (iii)) asks for a per-series check before any real-data run (M8).

Groups (decisions/0077 Q4 rule 1): USD -> US, EUR and GBP -> Developed Europe (the equal-weighted
mean of the two present at `t`, "For the owner" item 1 (a)), JPY -> Japan.

Built on the record's defaults behind `pending_owner` (HANDOFF task 110); the owner ruled items
1 (a) and 4 (a) on 2026-12-07 (decisions/0077, owner ruling of 2026-12-07 08:44 ET), the forms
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

SIGNAL = "growth_surprise_vs_trend_3m"

STALE_AFTER = pd.Timedelta(days=100)  # decisions/0077 Q1
MIN_COMPONENT_HISTORY = 52  # weekly values before a US component's standardisation is live

GDP = "{cid}_INTRGDP_NSA_P1M1ML12_D3M3ML3"
US_SURVEY = "USD_MBCSCORE_SA"
US_GAP = "USD_UNEMPLRATE_SA_3MMAV5YMA"
COUNTRY_GROUP = {"USD": "US", "EUR": "Developed Europe", "GBP": "Developed Europe", "JPY": "Japan"}
GROUPS = ("US", "Developed Europe", "Japan")
# the US components and their signs (the gap: a wider gap is weaker growth)
US_COMPONENTS = ((GDP.format(cid="USD"), 1.0), (US_SURVEY, 1.0), (US_GAP, -1.0))
DIFFERENCED_HERE = (US_SURVEY, US_GAP)
SERIES = tuple(GDP.format(cid=c) for c in COUNTRY_GROUP) + DIFFERENCED_HERE


def _latest(col: pd.Series, t: pd.Timestamp) -> tuple[float, list[pd.Timestamp], str]:
    """The latest period's value as delivered, the periods read, and why it is NaN if it is."""
    col = col.dropna()
    if col.empty:
        return np.nan, [], "absent"
    last = pd.Timestamp(col.index[-1])
    if t - last > STALE_AFTER:
        return np.nan, [], "stale"
    return float(col.iloc[-1]), [last], ""


def _d3m3ml3(col: pd.Series, t: pd.Timestamp) -> tuple[float, list[pd.Timestamp], str]:
    """Mean of the latest three monthly periods less the mean of the three before."""
    col = col.dropna()
    if col.empty:
        return np.nan, [], "absent"
    last = pd.Timestamp(col.index[-1])
    if t - last > STALE_AFTER:
        return np.nan, [], "stale"
    months = pd.PeriodIndex(col.index, freq="M")
    by_month = pd.Series(col.to_numpy(), index=months)
    by_month = by_month[~by_month.index.duplicated(keep="last")]
    want = pd.period_range(end=months[-1], periods=6, freq="M")
    if not want.isin(by_month.index).all():
        return np.nan, [], "short"
    v = by_month.reindex(want).to_numpy()
    keep = months.isin(want)
    read = [pd.Timestamp(d) for d in col.index[keep]]
    return float(v[3:].mean() - v[:3].mean()), read, ""


def growth_surprise_vs_trend_3m(
    hypothesis, inputs: SignalInputs, dates: pd.DatetimeIndex
) -> SignalScores:
    macro = inputs.macro
    if macro is None:
        raise ValueError(f"{SIGNAL}: no macro panel was handed in (SignalInputs.macro)")
    dates = pd.DatetimeIndex(dates)
    enforce_holdout(dates, inputs.params, f"{SIGNAL} dates")

    raw = pd.DataFrame(np.nan, index=dates, columns=list(SERIES), dtype=float)
    lost = {s: {"stale": 0, "short": 0, "absent": 0} for s in SERIES}
    obs_rows: list[pd.DataFrame] = []
    for t in dates:
        wide = macro.as_of(t, list(SERIES))
        used: list[tuple[str, pd.Timestamp]] = []
        for series in SERIES:
            col = wide[series] if series in wide.columns else pd.Series(dtype=float)
            read = _d3m3ml3 if series in DIFFERENCED_HERE else _latest
            value, periods, why = read(col, t)
            if why:
                lost[series][why] += 1
                continue
            raw.at[t, series] = value
            used.extend((series, p) for p in periods)
        if used:
            # what was read, from the panel's own log: the vintage `as_of` returned for each period
            log = macro.usage_log(t, sorted({s for s, _ in used}))
            wanted = pd.MultiIndex.from_tuples(used)
            keys = pd.MultiIndex.from_arrays(
                [log["series_id"], pd.DatetimeIndex(log["period_end"])]
            )
            log = log[keys.isin(wanted)]
            log = log.sort_values(["series_id", "period_end", "knowledge_date"])
            obs_rows.append(log.groupby(["series_id", "period_end"], as_index=False).last())

    # the US composite: each component's expanding, knowledge-dated standardisation, equal weight
    parameter = f"component_{hypothesis.id}"
    z_parts = []
    par_rows: list[pd.DataFrame] = []
    for series, sign in US_COMPONENTS:
        x = raw[series] * sign
        count = x.notna().cumsum()
        mean = x.expanding().mean()
        std = x.expanding().std(ddof=1)
        live = (count >= MIN_COMPONENT_HISTORY) & x.notna() & (std > 0)
        z_parts.append(((x - mean) / std).where(live))
        on = dates[live.to_numpy()]
        if len(on):
            par_rows.append(
                pd.DataFrame(
                    {
                        "instrument": series,
                        "parameter": parameter,
                        "store_week": pd.NaT,
                        "fitted_through": on,
                        "used_on_date": on,
                    }
                )
            )
    us = pd.concat(z_parts, axis=1).mean(axis=1, skipna=True)

    scores = pd.DataFrame(
        {
            "US": us,
            # decisions/0077 Q4 rule 2: the mean of the two present (one when the other is NaN)
            "Developed Europe": raw[[GDP.format(cid="EUR"), GDP.format(cid="GBP")]].mean(
                axis=1, skipna=True
            ),
            "Japan": raw[GDP.format(cid="JPY")],
        },
        index=dates,
    ).astype(float)

    observation_usage = (
        pd.concat(obs_rows, ignore_index=True)[list(OBSERVATION_COLUMNS)]
        if obs_rows
        else pd.DataFrame(columns=list(OBSERVATION_COLUMNS))
    )
    parameter_usage = (
        pd.concat(par_rows, ignore_index=True)[list(PARAMETER_COLUMNS)]
        if par_rows
        else pd.DataFrame(columns=list(PARAMETER_COLUMNS))
    )
    notes = {
        "dates": int(len(dates)),
        "dates_lost_by_series": lost,
        "dates_scored_by_group": {g: int(scores[g].notna().sum()) for g in GROUPS},
    }
    return SignalScores(
        scores=scores,
        observation_usage=observation_usage,
        parameter_usage=parameter_usage,
        groups={g: g for g in GROUPS},
        notes=notes,
    )
