"""
The trend module of H-2026-0009 (decisions/0077 Q1, Q4 and Q5, HANDOFF task 110).

Synthetic weekly levels only; no vendor data, no store.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from signal_lab.harness import experiment as ex
from signal_lab.harness.hypotheses import Hypothesis
from signal_lab.loaders.holdout import HoldoutViolation
from signal_lab.signals import REGISTRY, SignalInputs, trend

TICKERS = ("SPXT", "MXEUG", "NDDUUK", "NDDUJN", "M1EF", "LUACTRUU")
N_WEEKS = 80


def hypothesis(**overrides) -> Hypothesis:
    base = Hypothesis(
        id="H-2026-0009",
        family="trend",
        signal=trend.SIGNAL,
        direction="positive",
        target_axis="region",
        rationale="synthetic",
        horizon_weeks="4-13",
        expected_expression="cross_sectional",
        proposed_by="owner",
        provenance="adaptation",
        data_required=list(TICKERS),
    )
    return dataclasses.replace(base, **overrides)


@pytest.fixture(scope="module")
def levels() -> pd.DataFrame:
    rng = np.random.default_rng(9)
    index = pd.date_range("2005-01-07", periods=N_WEEKS, freq="W-FRI")
    rets = rng.normal(0.001, 0.02, size=(N_WEEKS, len(TICKERS)))
    return pd.DataFrame(100.0 * np.cumprod(1 + rets, axis=0), index=index, columns=TICKERS)


def run(levels, params, dates=None):
    dates = levels.index if dates is None else dates
    return trend.multi_horizon_price_trend_1_3_12m(
        hypothesis(), SignalInputs(params=params, prices=levels), pd.DatetimeIndex(dates)
    )


def by_hand(series: pd.Series, i: int) -> float:
    p = series.to_numpy()
    weekly = p[1:] / p[:-1] - 1.0  # weekly[k] is the return into week k + 1
    vol = np.std(weekly[i - 52 : i], ddof=1)  # the 52 returns ending at week i
    parts = [(p[i] / p[i - lb] - 1.0) / (vol * np.sqrt(lb)) for lb in (4, 13, 52)]
    return float(np.mean(parts))


def test_scores_equal_hand_computed_values(levels, params):
    out = run(levels, params)
    assert list(out.scores.columns) == ["US", "Developed Europe", "Japan", "EM"]
    for i in (52, 60, 79):
        t = levels.index[i]
        assert abs(out.scores.at[t, "US"] - by_hand(levels["SPXT"], i)) < 1e-12
        assert abs(out.scores.at[t, "Japan"] - by_hand(levels["NDDUJN"], i)) < 1e-12
        assert abs(out.scores.at[t, "EM"] - by_hand(levels["M1EF"], i)) < 1e-12
        europe = (by_hand(levels["MXEUG"], i) + by_hand(levels["NDDUUK"], i)) / 2
        assert abs(out.scores.at[t, "Developed Europe"] - europe) < 1e-12


def test_nan_before_52_weeks_of_levels(levels, params):
    out = run(levels, params)
    assert out.scores.iloc[:52].isna().all().all()
    assert out.scores.iloc[52].notna().all()


def test_truncation_on_ten_dates(levels, params):
    full = run(levels, params)
    for i in range(55, 75, 2):
        t = levels.index[i]
        cut = levels[levels.index <= t]
        part = run(cut, params, cut.index)
        pd.testing.assert_series_equal(part.scores.loc[t], full.scores.loc[t], rtol=0, atol=1e-12)


def test_the_holdout_is_refused(levels, params):
    dates = levels.index.append(pd.DatetimeIndex([pd.Timestamp("2020-01-03")]))
    with pytest.raises(HoldoutViolation):
        run(levels, params, dates)


def test_developed_europe_with_one_series_missing(levels, params):
    gap = levels.copy()
    gap["NDDUUK"] = np.nan
    out = run(gap, params)
    for i in (52, 70):
        t = levels.index[i]
        assert abs(out.scores.at[t, "Developed Europe"] - by_hand(levels["MXEUG"], i)) < 1e-12


def test_usage_is_dated_and_luactruu_is_not_read(levels, params):
    out = run(levels, params)
    obs, par = out.observation_usage, out.parameter_usage
    assert len(obs) and len(par)
    assert (pd.to_datetime(obs["knowledge_date"]) <= pd.to_datetime(obs["used_on_date"])).all()
    assert (pd.to_datetime(par["fitted_through"]) <= pd.to_datetime(par["used_on_date"])).all()
    assert set(par["parameter"]) == {"trendvol_H-2026-0009"}
    assert "LUACTRUU" not in set(obs["series_id"])
    # 53 levels read per index and scored date
    assert len(obs) == 53 * 5 * (N_WEEKS - 52)


def test_a_date_with_no_level_within_six_days_is_nan(levels, params):
    t = levels.index[70] + pd.Timedelta(days=10)
    gap = levels[levels.index <= levels.index[70]]  # the last level is ten days before `t`
    out = run(gap, params, pd.DatetimeIndex([t]))
    assert out.scores.loc[t].isna().all()
    assert out.notes["dates_without_a_level_within_6_days"] == 1


def test_the_registered_module_is_ruled_and_resolves():
    """The owner ruled items 1 (a) and 2 (b) on 2026-12-07 (decisions/0077; HANDOFF task 116)."""
    spec = REGISTRY[trend.SIGNAL]
    assert spec.build is trend.multi_horizon_price_trend_1_3_12m
    assert spec.pending_owner is None
    assert ex.resolve_signal_module(hypothesis()) is spec


def test_the_resolved_module_handed_no_data_refuses(params):
    """Clearing the lock opens no run: with no prices the module raises (HANDOFF task 116 step 3)."""
    spec = ex.resolve_signal_module(hypothesis())
    dates = pd.DatetimeIndex([pd.Timestamp("2010-01-08")])
    with pytest.raises(ValueError, match="no weekly price levels"):
        spec.build(hypothesis(), SignalInputs(params=params), dates)
