"""
The (b1) measurement under the full bar 2, part 1 (HANDOFF task 102; decisions/0072, 0043,
0045, 0075): the probe's draw indexing and the design's statistic through `gate`.

Synthetic factors and synthetic net IRs only. No vendor data, no store, nothing on or after
2020-01-01.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from signal_lab.audit import pilot
from signal_lab.audit.axis_signals import plant_axis_signal
from signal_lab.stats.blocks import baseline_rng

H = 13


def _bar2():
    scripts = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import pilot_bar2

    return pilot_bar2


def weekly_factor(columns, seed=0, start="2001-01-05", end="2019-12-27"):
    index = pd.date_range(start, end, freq="W-FRI")
    rng = np.random.default_rng(seed)
    x = rng.normal(scale=0.01, size=(len(index), len(columns)))
    for t in range(1, len(index)):
        x[t] += 0.3 * x[t - 1]
    return pd.DataFrame(x, index=index, columns=columns)


def test_draw_zero_is_not_the_twins_stream_and_draws_are_distinct():
    bar2 = _bar2()
    assert bar2.draw_stream(3, None) is None  # no draw: the twin's own path
    twin = baseline_rng(3).integers(0, 2**62, size=8)
    draws = [tuple(bar2.draw_stream(3, d).integers(0, 2**62, size=8)) for d in range(5)]
    assert all(d != tuple(twin) for d in draws)  # d = 0 included
    assert len(set(draws)) == len(draws)
    # the same (seed, draw) is the same stream; another seed is another
    assert tuple(bar2.draw_stream(3, 0).integers(0, 2**62, size=8)) == draws[0]
    assert tuple(bar2.draw_stream(4, 0).integers(0, 2**62, size=8)) != draws[0]


def test_the_wrapper_hands_a_baseline_plant_the_draws_stream_only(params):
    bar2 = _bar2()
    factor = weekly_factor(["d"], 4)
    real = pilot.plant_axis_signal
    twin = plant_axis_signal(factor, 0.0, H, 4, "directional", params, baseline=True)
    live = plant_axis_signal(factor, 0.0, H, 4, "directional", params)
    want = plant_axis_signal(
        factor,
        0.0,
        H,
        4,
        "directional",
        params,
        baseline=True,
        shuffle_rng=pilot.null_shuffle_rng(4, 0),
    )
    with bar2.shuffled_baseline(bar2.draw_stream(4, 0)):
        got_kw = pilot.plant_axis_signal(factor, 0.0, H, 4, "directional", params, baseline=True)
    with bar2.shuffled_baseline(bar2.draw_stream(4, 0)):
        got_pos = pilot.plant_axis_signal(factor, 0.0, H, 4, "directional", params, True)
        got_live = pilot.plant_axis_signal(factor, 0.0, H, 4, "directional", params)
    assert pilot.plant_axis_signal is real  # restored on exit
    pd.testing.assert_frame_equal(got_kw.score, want.score)
    pd.testing.assert_frame_equal(got_pos.score, want.score)
    assert not got_kw.score.equals(twin.score)  # draw 0 is not the twin
    pd.testing.assert_frame_equal(got_live.score, live.score)  # a live plant passes through
    with bar2.shuffled_baseline(None):
        assert pilot.plant_axis_signal is real
        same = pilot.plant_axis_signal(factor, 0.0, H, 4, "directional", params, baseline=True)
    pd.testing.assert_frame_equal(same.score, twin.score)


def test_null_rows_are_each_draws_excess_over_the_twin():
    bar2 = _bar2()
    rows = bar2.null_rows([0.4, 0.5, 0.1], 0.3)
    assert rows.shape == (3, 1)
    np.testing.assert_allclose(rows[:, 0], [0.1, 0.2, -0.2])


def test_the_design_statistic_through_gate_on_a_synthetic_table(params):
    """One IC 0 run as its own one-test search: k = 100 synthetic draws, m = 1, so `gate`
    runs at `small_search_g` (decisions/0045); the decision is the live run's rank."""
    bar2 = _bar2()
    k = int(params.require("vetoes.multiple_testing")["min_shuffles"])
    assert k == 100
    g_small = int(params.require("vetoes.multiple_testing")["small_search_g"])
    rng = np.random.default_rng(11)
    twin = 0.25
    draws = twin + rng.normal(scale=0.05, size=k)

    top = bar2.bar2_verdict(float(draws.max()) + 0.10, twin, draws, params)
    assert top["gate_n_shuffles"] == k
    assert top["gate_g"] == g_small
    assert top["gate_rejected"] and top["net_ir_excess"] > 0
    assert top["false_pass"] == top["bar1"]  # bar 1 decides the rest

    middle = bar2.bar2_verdict(float(np.median(draws)), twin, draws, params)
    assert not middle["gate_rejected"] and not middle["false_pass"]

    # bar 1 met, rank top, but no excess over the twin: not a false pass
    neg = bar2.bar2_verdict(0.5, 0.9, draws, params)
    assert neg["bar1"] and neg["net_ir_excess"] < 0 and not neg["false_pass"]

    # a false pass needs all three: bar 1, excess > 0, the gate
    hi = 0.6
    full = bar2.bar2_verdict(hi, 0.4, 0.4 + rng.normal(scale=0.01, size=k), params)
    assert full["bar1"] and full["net_ir_excess"] > 0 and full["gate_rejected"]
    assert full["false_pass"]

    # the twin's constant cancels in the standardisation: the p-value is the rank's
    a = bar2.bar2_verdict(0.31, 0.20, draws, params)
    b = bar2.bar2_verdict(0.31, 0.10, draws, params)
    assert a["gate_p_adjusted"] == pytest.approx(b["gate_p_adjusted"], abs=1e-12)

    # fewer draws than min_shuffles is refused by gate
    with pytest.raises(ValueError):
        bar2.bar2_verdict(0.5, twin, draws[: k - 1], params)
