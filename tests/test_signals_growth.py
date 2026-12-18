"""
The growth module of H-2026-0001 (decisions/0077 Q1, Q4 and Q5, HANDOFF task 110).

A synthetic `VintagePanel` only; no vendor data, no store.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from signal_lab.harness import experiment as ex
from signal_lab.harness.hypotheses import Hypothesis
from signal_lab.loaders.base import VintagePanel
from signal_lab.loaders.holdout import HoldoutViolation
from signal_lab.signals import REGISTRY, SignalInputs, growth

GDP = {c: f"{c}_INTRGDP_NSA_P1M1ML12_D3M3ML3" for c in ("USD", "EUR", "GBP", "JPY")}
SURVEY, GAP = "USD_MBCSCORE_SA", "USD_UNEMPLRATE_SA_3MMAV5YMA"
ALL = (*GDP.values(), SURVEY, GAP)
LAG = pd.Timedelta(days=20)  # each month's number is published 20 days after its month-end
MIN_HISTORY = 3  # the US standardisation's minimum, lowered so a short panel exercises it


def hypothesis(**overrides) -> Hypothesis:
    base = Hypothesis(
        id="H-2026-0001",
        family="growth",
        signal=growth.SIGNAL,
        direction="positive",
        target_axis="region",
        rationale="synthetic",
        horizon_weeks="4-13",
        expected_expression="cross_sectional",
        proposed_by="agent",
        provenance="adaptation",
        data_required=list(ALL),
    )
    return dataclasses.replace(base, **overrides)


def make_frame(series=ALL, months=30, seed=3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    ends = pd.date_range("2004-01-31", periods=months, freq="ME")
    rows = []
    for s in series:
        for pe, v in zip(ends, rng.normal(size=months), strict=True):
            rows.append((s, pe, pe + LAG, float(v)))
    return pd.DataFrame(rows, columns=["series_id", "period_end", "knowledge_date", "value"])


def panel(frame: pd.DataFrame) -> VintagePanel:
    return VintagePanel(frame=frame.reset_index(drop=True), meta={})


@pytest.fixture
def short_history(monkeypatch):
    monkeypatch.setattr(growth, "MIN_COMPONENT_HISTORY", MIN_HISTORY)


DATES = pd.date_range("2004-08-06", "2006-04-28", freq="W-FRI")


def run(frame, params, dates=DATES):
    return growth.growth_surprise_vs_trend_3m(
        hypothesis(), SignalInputs(params=params, macro=panel(frame)), pd.DatetimeIndex(dates)
    )


# --- by hand, from the frame directly ----------------------------------------------------------


def known(frame, series, t) -> pd.Series:
    sub = frame[(frame["series_id"] == series) & (frame["knowledge_date"] <= t)]
    sub = sub.sort_values(["period_end", "knowledge_date"]).groupby("period_end")["value"].last()
    return sub


def raw_by_hand(frame, series, t) -> float:
    vals = known(frame, series, t)
    if vals.empty or (t - vals.index[-1]).days > 100:
        return np.nan
    if series in (SURVEY, GAP):
        v = vals.to_numpy()[-6:]
        return float(v[3:].mean() - v[:3].mean()) if len(v) == 6 else np.nan
    return float(vals.iloc[-1])


def us_by_hand(frame, dates, t) -> float:
    zs = []
    for series, sign in ((GDP["USD"], 1.0), (SURVEY, 1.0), (GAP, -1.0)):
        x = np.array([sign * raw_by_hand(frame, series, d) for d in dates if d <= t])
        x = x[~np.isnan(x)]
        if len(x) < MIN_HISTORY or np.isnan(sign * raw_by_hand(frame, series, t)):
            continue
        zs.append((x[-1] - x.mean()) / np.std(x, ddof=1))
    return float(np.mean(zs)) if zs else np.nan


def test_scores_equal_hand_computed_values(params, short_history):
    frame = make_frame()
    out = run(frame, params)
    assert list(out.scores.columns) == ["US", "Developed Europe", "Japan"]
    for t in DATES[[3, 20, 50, -1]]:
        assert abs(out.scores.at[t, "Japan"] - raw_by_hand(frame, GDP["JPY"], t)) < 1e-12
        europe = (raw_by_hand(frame, GDP["EUR"], t) + raw_by_hand(frame, GDP["GBP"], t)) / 2
        assert abs(out.scores.at[t, "Developed Europe"] - europe) < 1e-12
        assert abs(out.scores.at[t, "US"] - us_by_hand(frame, DATES, t)) < 1e-12


def test_truncation_on_ten_dates(params, short_history):
    frame = make_frame()
    full = run(frame, params)
    for t in DATES[10:80:7]:
        cut = frame[frame["knowledge_date"] <= t]
        part = run(cut, params, DATES[DATES <= t])
        pd.testing.assert_series_equal(part.scores.loc[t], full.scores.loc[t], rtol=0, atol=1e-12)


def test_a_revision_dated_after_t_does_not_reach_t(params, short_history):
    frame = make_frame()
    t = DATES[40]
    latest = known(frame, GDP["JPY"], t).index[-1]
    revision = pd.DataFrame(
        [(GDP["JPY"], latest, t + pd.Timedelta(days=1), 1e6)], columns=frame.columns
    )
    base = run(frame, params)
    revised = run(pd.concat([frame, revision]), params)
    assert revised.scores.at[t, "Japan"] == base.scores.at[t, "Japan"]
    later = DATES[DATES > t][0]
    if known(frame, GDP["JPY"], later).index[-1] == latest:
        assert revised.scores.at[later, "Japan"] == 1e6


def test_a_stale_component_is_nan_at_101_days_and_a_value_at_99(params):
    period = pd.Timestamp("2005-03-31")
    frame = pd.DataFrame(
        [(GDP["JPY"], period, period + pd.Timedelta(days=5), 0.7)],
        columns=["series_id", "period_end", "knowledge_date", "value"],
    )
    dates = pd.DatetimeIndex([period + pd.Timedelta(days=99), period + pd.Timedelta(days=101)])
    out = run(frame, params, dates)
    assert out.scores.at[dates[0], "Japan"] == 0.7
    assert np.isnan(out.scores.at[dates[1], "Japan"])
    assert out.notes["dates_lost_by_series"][GDP["JPY"]]["stale"] == 1


def test_the_holdout_is_refused(params):
    dates = DATES.append(pd.DatetimeIndex([pd.Timestamp("2020-01-03")]))
    with pytest.raises(HoldoutViolation):
        run(make_frame(), params, dates)


def test_developed_europe_with_one_series_missing(params):
    frame = make_frame()
    frame = frame[frame["series_id"] != GDP["GBP"]]
    out = run(frame, params)
    for t in DATES[[5, 40]]:
        assert out.scores.at[t, "Developed Europe"] == raw_by_hand(frame, GDP["EUR"], t)


def test_a_month_missing_in_the_six_leaves_that_component_nan(params):
    frame = make_frame()
    t = DATES[40]
    drop = known(frame, SURVEY, t).index[-3]
    frame = frame[~((frame["series_id"] == SURVEY) & (frame["period_end"] == drop))]
    out = run(frame, params, pd.DatetimeIndex([t]))
    assert out.notes["dates_lost_by_series"][SURVEY]["short"] == 1


def test_usage_rows_are_dated(params, short_history):
    out = run(make_frame(), params)
    obs, par = out.observation_usage, out.parameter_usage
    assert len(obs) and len(par)
    assert (pd.to_datetime(obs["knowledge_date"]) <= pd.to_datetime(obs["used_on_date"])).all()
    assert (pd.to_datetime(par["fitted_through"]) <= pd.to_datetime(par["used_on_date"])).all()
    assert set(par["parameter"]) == {"component_H-2026-0001"}
    assert set(par["instrument"]) == {GDP["USD"], SURVEY, GAP}
    # one row per period read: the latest period of a delivered series, six of a differenced one
    t = DATES[40]
    on_t = obs[pd.to_datetime(obs["used_on_date"]) == t]
    counts = on_t.groupby("series_id").size().to_dict()
    assert counts == {**dict.fromkeys(GDP.values(), 1), SURVEY: 6, GAP: 6}


def test_the_registered_module_is_ruled_and_resolves():
    """The owner ruled items 1 (a) and 4 (a) on 2026-12-07 (decisions/0077; HANDOFF task 116)."""
    spec = REGISTRY[growth.SIGNAL]
    assert spec.build is growth.growth_surprise_vs_trend_3m
    assert spec.pending_owner is None
    assert ex.resolve_signal_module(hypothesis()) is spec


def test_the_resolved_module_handed_no_data_refuses(params):
    """Clearing the lock opens no run: with no macro panel the module raises (HANDOFF task 116
    step 3)."""
    spec = ex.resolve_signal_module(hypothesis())
    dates = pd.DatetimeIndex([pd.Timestamp("2010-01-08")])
    with pytest.raises(ValueError, match="no macro panel"):
        spec.build(hypothesis(), SignalInputs(params=params), dates)
