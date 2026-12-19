"""
A registered run builds its own `SignalInputs` (decisions/0077, delegated ruling of 2026-12-19;
HANDOFF task 119): only the fields the module reads, from params; handed inputs checked against
the build's sources and params hash.

Synthetic data only. The run's `Phase2Inputs` are `test_signals_contract`'s synthetic ones, handed
through `inputs=`. The price levels come through a monkeypatched `universe_levels`. The macro panel
comes through a monkeypatched `load_macro`, a small hand-built `VintagePanel`. An autouse guard
makes any unpatched reach of the real JPMaQS pull (`JPMaQSLoader.load_macro_with_counts`, which
`load_macro` wraps, or `find_pull`) fail the test.
"""

# ruff: noqa: F811  (fixtures imported by name, as test_signals_contract does)
from __future__ import annotations

import dataclasses
import inspect
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_phase2_rule import small_universe  # noqa: E402, F401
from test_signals_contract import (  # noqa: E402, F401
    hypothesis,
    planted_scores,
    wired_inputs,
)

from signal_lab.harness import experiment as ex  # noqa: E402
from signal_lab.harness import signal_inputs as si  # noqa: E402
from signal_lab.loaders import jpmaqs  # noqa: E402
from signal_lab.loaders.base import VintagePanel  # noqa: E402
from signal_lab.signals import (  # noqa: E402
    REGISTRY,
    SignalInputs,
    SignalScores,
    SignalSpec,
    growth,
    trend,
)

PRICE_LABEL = "bloomberg-v1"
MACRO_ID = "jpmaqs:jpmaqs-v1:P-synthetic:" + "ab" * 32


@pytest.fixture(autouse=True)
def no_real_pull(monkeypatch):
    """Any test here that reaches the real JPMaQS pull unpatched fails."""

    def refuse(*_a, **_k):
        raise AssertionError("a test reached the real JPMaQS pull (JPMaQSLoader / find_pull)")

    # `load_macro` wraps `load_macro_with_counts`, so patching the latter covers both
    monkeypatch.setattr(jpmaqs.JPMaQSLoader, "load_macro_with_counts", refuse)
    monkeypatch.setattr(jpmaqs, "find_pull", refuse)


def synthetic_daily(dates: pd.DatetimeIndex) -> pd.DataFrame:
    """Business-day levels for the trend's indices (and one more), covering the run's dates."""
    index = pd.bdate_range(dates[0] - pd.Timedelta(days=10), dates[-1])
    cols = [*trend.INDEX_REGION, "LUACTRUU"]
    rng = np.random.default_rng(5)
    rets = rng.normal(0.0002, 0.01, size=(len(index), len(cols)))
    return pd.DataFrame(100.0 * np.cumprod(1 + rets, axis=0), index=index, columns=cols)


def synthetic_macro() -> VintagePanel:
    ends = pd.date_range("2015-01-31", periods=36, freq="ME")
    rows = [
        (s, pe, pe + pd.Timedelta(days=20), float(i))
        for s in growth.SERIES
        for i, pe in enumerate(ends)
    ]
    frame = pd.DataFrame(rows, columns=["series_id", "period_end", "knowledge_date", "value"])
    return VintagePanel(frame=frame, meta={})


@pytest.fixture
def patched(wired_inputs, monkeypatch):
    """The two readers pointed at synthetic data; counts how often each is called."""
    inputs, params = wired_inputs
    dates = pd.DatetimeIndex(inputs.universe.dates)
    daily = synthetic_daily(dates)
    macro = synthetic_macro()
    calls = {"macro": 0, "levels": 0}

    def levels(_universe):
        calls["levels"] += 1
        return daily, PRICE_LABEL

    def load(_params):
        calls["macro"] += 1
        return macro, MACRO_ID

    monkeypatch.setattr(si, "universe_levels", levels)
    monkeypatch.setattr(si, "load_macro", load)
    monkeypatch.setattr(si, "macro_identity", lambda _p: MACRO_ID)
    return inputs, params, dates, daily, macro, calls


def spy_modules(signal: str, inputs, params):
    """A module under a real `signal` name, for `modules=` only: records what it was handed."""
    seen: list[SignalInputs] = []
    scores = planted_scores(inputs, params)

    def build(_hypothesis, handed, _dates):
        seen.append(handed)
        return SignalScores(scores=scores)

    return {signal: SignalSpec(build=build)}, seen


# --- the mapping --------------------------------------------------------------------------------


def test_every_registered_module_names_the_fields_it_reads():
    """A module with no `MODULE_READS` entry would be built nothing and raise on a real run."""
    assert set(REGISTRY) <= set(si.MODULE_READS)
    for name, reads in si.MODULE_READS.items():
        assert reads and set(reads) <= set(si.FIELDS), name
    assert si.fields_read(trend.SIGNAL) == ("prices",)
    assert si.fields_read(growth.SIGNAL) == ("macro",)
    assert si.fields_read("planted_test_signal") == ()


def test_the_macro_label_is_the_loaders_default():
    default = inspect.signature(jpmaqs.JPMaQSLoader.load_macro).parameters["snapshot_id"].default
    assert si.MACRO_SNAPSHOT_ID == default


def test_the_guard_catches_an_unpatched_pull(params):
    with pytest.raises(AssertionError, match="real JPMaQS pull"):
        si.load_macro(params)
    with pytest.raises(AssertionError, match="real JPMaQS pull"):
        jpmaqs.JPMaQSLoader(params).load_macro()
    with pytest.raises(AssertionError, match="real JPMaQS pull"):
        si.macro_identity(params)


def test_a_module_that_reads_nothing_is_built_nothing(params):
    """The planted modules of the tests and of `scripts/m7_gate.py`: no reader is called."""
    built = si.build_signal_inputs("planted_test_signal", params, None, pd.DatetimeIndex([]))
    assert built.macro is None and built.prices is None and built.fred is None
    assert built.sources == {} and built.params_hash == params.params_hash


# --- the weekly levels --------------------------------------------------------------------------


def test_weekly_levels_take_the_last_close_within_six_days_and_never_a_later_one():
    daily = pd.DataFrame(
        {"A": [1.0, 2.0, 3.0, np.nan], "B": [10.0, np.nan, np.nan, np.nan]},
        index=pd.DatetimeIndex(["2010-01-04", "2010-01-07", "2010-01-15", "2010-01-29"]),
    )
    dates = pd.DatetimeIndex(["2010-01-01", "2010-01-08", "2010-01-14", "2010-01-22", "2010-01-29"])
    got = si.weekly_levels(daily, dates)
    # A: none before 01-04; 01-07 (1 day old); 01-07 (7 days old: NaN); 01-15 (7 days: NaN); NaN
    np.testing.assert_array_equal(got["A"].to_numpy(), [np.nan, 2.0, np.nan, np.nan, np.nan])
    # B: 01-04 is 4 days before 01-08; 10 days before 01-14: NaN
    np.testing.assert_array_equal(got["B"].to_numpy(), [np.nan, 10.0, np.nan, np.nan, np.nan])
    assert list(got.index) == list(dates)


# --- run_experiment with no inputs handed -------------------------------------------------------


def test_the_trend_module_is_handed_the_built_levels(patched):
    inputs, params, dates, daily, _, calls = patched
    modules, seen = spy_modules(trend.SIGNAL, inputs, params)
    ex.run_experiment(
        hypothesis(signal=trend.SIGNAL), None, None, None, params, inputs=inputs, modules=modules
    )
    (handed,) = seen
    assert isinstance(handed, si.BuiltSignalInputs)
    pd.testing.assert_frame_equal(handed.prices, si.weekly_levels(daily, dates))
    assert handed.prices.index.max() <= dates.max()
    assert handed.macro is None and handed.fred is None
    assert set(handed.sources) == {"prices"}
    assert handed.sources["prices"].startswith(f"{PRICE_LABEL}:sha256:")
    assert handed.params_hash == params.params_hash
    assert calls["macro"] == 0  # lazy: the trend reads no macro panel


def test_the_growth_module_is_handed_the_built_macro_panel(patched):
    inputs, params, _, _, macro, calls = patched
    modules, seen = spy_modules(growth.SIGNAL, inputs, params)
    ex.run_experiment(
        hypothesis(signal=growth.SIGNAL), None, None, None, params, inputs=inputs, modules=modules
    )
    (handed,) = seen
    assert handed.macro is macro
    assert handed.prices is None and handed.fred is None
    assert handed.sources == {"macro": MACRO_ID}
    assert calls == {"macro": 1, "levels": 0}


# --- handed inputs ------------------------------------------------------------------------------


@pytest.mark.parametrize("signal", [trend.SIGNAL, growth.SIGNAL])
def test_matching_handed_inputs_are_used_without_a_rebuild(patched, monkeypatch, signal):
    inputs, params, dates, *_ = patched
    built = si.build_signal_inputs(signal, params, inputs.universe, dates)

    def no_build(*_a, **_k):
        raise AssertionError("rebuilt handed signal inputs")

    monkeypatch.setattr(si, "build_signal_inputs", no_build)
    monkeypatch.setattr(si, "load_macro", no_build)
    modules, seen = spy_modules(signal, inputs, params)
    ex.build_weight_rule(
        hypothesis(signal=signal),
        None,
        params,
        inputs=inputs,
        modules=modules,
        signal_inputs=built,
    )
    assert len(seen) == 1 and seen[0] is built


@pytest.mark.parametrize(
    "signal, change",
    [
        (trend.SIGNAL, {"params_hash": "0" * 64}),
        (trend.SIGNAL, {"sources": {"prices": f"{PRICE_LABEL}:sha256:" + "0" * 64}}),
        (trend.SIGNAL, {"sources": {}}),
        (trend.SIGNAL, {"prices": None}),
        (growth.SIGNAL, {"params_hash": None}),
        (growth.SIGNAL, {"sources": {"macro": "jpmaqs:jpmaqs-v1:P-other:" + "cd" * 32}}),
    ],
)
def test_handed_inputs_that_are_not_the_runs_own_are_refused(patched, signal, change):
    inputs, params, dates, *_ = patched
    built = si.build_signal_inputs(signal, params, inputs.universe, dates)
    other = dataclasses.replace(built, **change)
    modules, seen = spy_modules(signal, inputs, params)
    with pytest.raises(
        si.SignalInputsMismatch, match="do not match what run_experiment would build"
    ):
        ex.build_weight_rule(
            hypothesis(signal=signal),
            None,
            params,
            inputs=inputs,
            modules=modules,
            signal_inputs=other,
        )
    assert seen == []


def test_plain_handed_inputs_carry_no_identity_and_are_refused(patched):
    inputs, params, dates, daily, *_ = patched
    plain = SignalInputs(params=params, prices=si.weekly_levels(daily, dates))
    modules, _ = spy_modules(trend.SIGNAL, inputs, params)
    with pytest.raises(si.SignalInputsMismatch, match="params hash"):
        ex.build_weight_rule(
            hypothesis(signal=trend.SIGNAL),
            None,
            params,
            inputs=inputs,
            modules=modules,
            signal_inputs=plain,
        )
    assert issubclass(si.SignalInputsMismatch, ValueError)
    assert not issubclass(si.SignalInputsMismatch, ex.ExperimentBlocked)


def test_a_blocked_hypothesis_never_builds_signal_inputs(wired_inputs, monkeypatch):
    inputs, params = wired_inputs

    def no_build(*_a, **_k):
        raise AssertionError("built signal inputs for a blocked hypothesis")

    monkeypatch.setattr(si, "build_signal_inputs", no_build)
    modules, _ = spy_modules(trend.SIGNAL, inputs, params)
    pending = {trend.SIGNAL: dataclasses.replace(modules[trend.SIGNAL], pending_owner="item 9")}
    with pytest.raises(ex.SignalModuleMissing):
        ex.build_weight_rule(
            hypothesis(signal=trend.SIGNAL), None, params, inputs=inputs, modules=pending
        )
