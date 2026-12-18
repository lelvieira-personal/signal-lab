"""
The phase-2 pilot's harness (HANDOFF task 90, decisions/0059 G and its addendum of 2026-11-10):
the axis-level plant (`audit.axis_signals`) and the pilot cell runner (`audit.pilot`).

Synthetic factors, the synthetic universe of `test_phase2_rule` and a hand-built exposure stub.
No vendor data, no store, nothing on or after 2020-01-01 except where a test hands such a date
over to see it refused.
"""

# ruff: noqa: F811  (the fixtures of test_phase2_rule are imported by name, as test_phase2_reports does)
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_phase2_rule import StubExposures, small_universe  # noqa: E402, F401

from signal_lab.audit import pilot  # noqa: E402
from signal_lab.audit.axis_signals import (  # noqa: E402
    check_score_dates,
    holdout_cutoff,
    plant_axis_signal,
    realised_ic,
)
from signal_lab.characteristics.exposures import REGION_COLUMNS, USAGE_COLUMNS  # noqa: E402
from signal_lab.loaders.holdout import HoldoutViolation  # noqa: E402
from signal_lab.measurement.factors import FACTOR_NAMES  # noqa: E402
from vetoes.rules import veto_lookahead  # noqa: E402

H = 13


def weekly_factor(columns, seed=0, start="2001-01-05", end="2019-12-27"):
    """Persistent weekly changes, one column per view; nothing on or after 2020-01-01."""
    index = pd.date_range(start, end, freq="W-FRI")
    rng = np.random.default_rng(seed)
    x = rng.normal(scale=0.01, size=(len(index), len(columns)))
    for t in range(1, len(index)):
        x[t] += 0.3 * x[t - 1]
    return pd.DataFrame(x, index=index, columns=columns)


@pytest.mark.parametrize("ic", [0.0, 0.10, 0.35])
@pytest.mark.parametrize("expression", ["directional", "cross_sectional"])
def test_the_planted_score_recovers_the_planted_ic(params, ic, expression):
    columns = ["d"] if expression == "directional" else ["US", "Japan", "EM", "Canada"]
    pooled = []
    for seed in range(5):
        plant = plant_axis_signal(weekly_factor(columns, seed), ic, H, seed, expression, params)
        got = realised_ic(plant)
        # each column carries the planted IC exactly (orthogonal noise scaled to the column)
        assert got["by_column_mean"] == pytest.approx(ic, abs=1e-9)
        pooled.append(got["pooled"])
    # pooled over columns it is the planted IC up to the columns' differing means
    assert np.mean(pooled) == pytest.approx(ic, abs=0.03)


@pytest.mark.parametrize("expression", ["directional", "cross_sectional"])
def test_the_noise_is_orthogonal_to_the_truth_per_column(params, expression):
    columns = ["d"] if expression == "directional" else ["US", "Japan", "EM"]
    ic = 0.20
    plant = plant_axis_signal(weekly_factor(columns, 3), ic, H, 3, expression, params)
    noise = (plant.score - ic * plant.blend_truth) / np.sqrt(1.0 - ic * ic)
    for column in columns:
        both = pd.concat([noise[column], plant.blend_truth[column]], axis=1).dropna()
        assert len(both) > 500
        assert abs(np.corrcoef(both.iloc[:, 0], both.iloc[:, 1])[0, 1]) < 1e-9


def test_no_score_date_is_within_the_horizon_of_the_holdout(params):
    plant = plant_axis_signal(weekly_factor(["d"]), 0.35, H, 0, "directional", params)
    cutoff = holdout_cutoff(H, params)
    assert plant.score.index[-1] <= cutoff
    assert plant.score.index[-1] + pd.Timedelta(weeks=H) < pd.Timestamp("2020-01-01")
    assert plant.score.notna().any(axis=1).iloc[-1]  # the frame ends on a scored date


def test_a_score_frame_that_reaches_past_the_cutoff_is_refused(params):
    late = pd.date_range("2019-09-06", "2019-12-27", freq="W-FRI")
    with pytest.raises(HoldoutViolation):
        check_score_dates(late, H, params)
    with pytest.raises(HoldoutViolation):
        check_score_dates(pd.DatetimeIndex(["2020-01-03"]), H, params)
    check_score_dates(late[late <= holdout_cutoff(H, params)], H, params)  # the early part is fine


def test_a_factor_frame_reaching_the_holdout_is_refused(params):
    factor = weekly_factor(["d"], end="2020-03-27")
    with pytest.raises(HoldoutViolation):
        plant_axis_signal(factor, 0.1, H, 0, "directional", params)


def test_an_ic_zero_cell_and_its_baseline_are_different_shuffles_of_the_same_seed(params):
    factor = weekly_factor(["US", "Japan", "EM"], 7)
    live = plant_axis_signal(factor, 0.0, H, 7, "cross_sectional", params)
    base = plant_axis_signal(factor, 0.0, H, 7, "cross_sectional", params, baseline=True)
    # the same real truth; the baseline blends from a block shuffle of it, the live cell from it
    pd.testing.assert_frame_equal(live.truth, base.truth)
    pd.testing.assert_frame_equal(live.blend_truth, live.truth)
    assert not base.blend_truth.equals(live.truth)
    a = np.sort(live.truth.stack().to_numpy())
    b = np.sort(base.blend_truth.where(live.truth.notna()).stack().to_numpy())
    assert len(a) == len(b)  # the same availability
    # the scores differ (noise orthogonalised against different truths) but share the seed's draw
    assert not base.score.equals(live.score)
    for column in factor.columns:
        both = pd.concat([live.score[column], base.score[column]], axis=1).dropna()
        assert np.corrcoef(both.iloc[:, 0], both.iloc[:, 1])[0, 1] > 0.9
    # another seed is another draw
    other = plant_axis_signal(factor, 0.0, H, 8, "cross_sectional", params)
    both = pd.concat([live.score["US"], other.score["US"]], axis=1).dropna()
    assert abs(np.corrcoef(both.iloc[:, 0], both.iloc[:, 1])[0, 1]) < 0.5


@pytest.mark.parametrize("expression", ["directional", "cross_sectional"])
def test_the_null_probe_reproduces_an_ic_zero_baseline_and_draws_other_shuffles(params, expression):
    """HANDOFF task 98 step 1: the probe's value with the twin's own shuffle is the twin's
    `realised_ic_by_column` exactly; another draw is another shuffle of the same truth."""
    columns = ["d"] if expression == "directional" else ["US", "Japan", "EM", "Canada"]
    factor = weekly_factor(columns, 4)
    twin = plant_axis_signal(factor, 0.0, H, 4, expression, params, baseline=True)
    want = realised_ic(twin)["by_column_mean"]
    assert pilot.baseline_ic_by_column(factor, expression, 4, params) == pytest.approx(
        want, abs=1e-12
    )
    other = [
        pilot.baseline_ic_by_column(
            factor, expression, 4, params, shuffle_rng=pilot.null_shuffle_rng(4, d)
        )
        for d in range(3)
    ]
    assert len({round(v, 12) for v in [want, *other]}) == 4
    # the live IC 0 cell carries no truth by construction; only the twin's noise can
    live = plant_axis_signal(factor, 0.0, H, 4, expression, params)
    assert realised_ic(live)["by_column_mean"] == pytest.approx(0.0, abs=1e-9)
    assert pilot.scored_blocks(factor) == int(twin.truth.notna().any(axis=1).sum()) // H


# --- HANDOFF task 99: the null probe's step 1 parts, the null grid, the factor attribution ---


def _probe():
    scripts = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import pilot_null_probe

    return pilot_null_probe


@pytest.mark.parametrize("expression", ["directional", "cross_sectional"])
def test_the_seed_unit_value_and_variant_k_reproduce_the_built_baseline(params, expression):
    """Task 99 step 1 (a) and (c): the seed-unit value is the twin's own `realised_ic_by_column`,
    and the probe's restated plant at (k) is `plant_axis_signal`, live and twin."""
    probe = _probe()
    columns = ["d"] if expression == "directional" else ["US", "Japan", "EM", "Canada"]
    factor = weekly_factor(columns, 6)
    for baseline in (False, True):
        built = plant_axis_signal(factor, 0.35, H, 6, expression, params, baseline=baseline)
        mine = probe.plant_variant(factor, 0.35, 6, expression, params, baseline, "k")
        gap = np.nanmax(np.abs((mine.score - built.score).to_numpy(float)))
        assert gap <= 1e-12
    twin = plant_axis_signal(factor, 0.0, H, 6, expression, params, baseline=True)
    want = realised_ic(twin)["by_column_mean"]
    assert pilot.baseline_ic_by_column(factor, expression, 6, params) == pytest.approx(
        want, abs=1e-12
    )
    k = probe.plant_variant(factor, 0.0, 6, expression, params, True, "k")
    assert realised_ic(k)["by_column_mean"] == pytest.approx(want, abs=1e-12)


def test_the_shuffle_correlation_of_an_identity_permutation_is_one(params):
    """Task 99 step 1 (b): with the rows left in place the correlation is exactly 1."""
    probe = _probe()
    truth = plant_axis_signal(
        weekly_factor(["US", "Japan", "EM"], 2), 0.0, H, 2, "cross_sectional", params
    ).truth
    same = probe.shuffle_correlation(truth, None, shuffle=lambda df, block, rng: df)
    assert same == pytest.approx(1.0, abs=1e-12)
    drawn = probe.shuffle_correlation(truth, pilot.null_shuffle_rng(0, 0))
    assert abs(drawn) < 0.5  # a real draw moves the rows


@pytest.mark.parametrize("expression", ["directional", "cross_sectional"])
def test_variant_m_twin_noise_is_orthogonal_to_the_shuffled_and_the_real_truth(params, expression):
    """Task 99 step 1 (c): (m)'s twin noise is orthogonal to both vectors, per column, to 1e-12;
    so its IC 0 twin carries exactly 0 about the real truth, as the live cell does."""
    probe = _probe()
    columns = ["d"] if expression == "directional" else ["US", "Japan", "EM", "Canada"]
    factor = weekly_factor(columns, 3)
    twin = probe.plant_variant(factor, 0.0, 3, expression, params, True, "m")
    noise = twin.score  # at IC 0 the score is the noise
    for column in columns:
        frame = pd.concat(
            [noise[column], twin.blend_truth[column], twin.truth[column]], axis=1
        ).dropna()
        e, s, t = (frame.iloc[:, j].to_numpy(float) for j in range(3))
        e, s, t = e - e.mean(), s - s.mean(), t - t.mean()
        assert abs(e @ s) / (np.linalg.norm(e) * np.linalg.norm(s)) < 1e-12
        assert abs(e @ t) / (np.linalg.norm(e) * np.linalg.norm(t)) < 1e-12
    assert realised_ic(twin)["by_column_mean"] == pytest.approx(0.0, abs=1e-12)
    # (k)'s twin is orthogonal to the shuffled truth only, so it keeps a chance IC
    k = probe.plant_variant(factor, 0.0, 3, expression, params, True, "k")
    assert abs(realised_ic(k)["by_column_mean"]) > 1e-6


def test_the_null_grid_is_ic_zero_on_ten_more_seeds_each_paired_plus_the_zero_score_runs():
    """Task 99 step 2 (task 98's): the null grid as data."""
    cells = pilot.null_cells()
    assert len(cells) == 42 and len({c.key() for c in cells}) == 42
    assert not any(c.legacy or c.legacy_objective for c in cells)  # no legacy argument
    runs = [c for c in cells if not c.zero_scores]
    assert len(runs) == 40
    assert {c.ic for c in runs} == {0.0} and {c.horizon for c in cells} == {13}
    assert {c.seed for c in runs} == set(range(5, 15))
    assert not set(pilot.PILOT_SEEDS) & {c.seed for c in runs}  # no seed of task 94's grid
    for a, b in zip(runs[::2], runs[1::2], strict=True):  # each live run followed by its twin
        assert not a.baseline and b.baseline
        assert (a.expression, a.ic, a.seed) == (b.expression, b.ic, b.seed)
    zero = [c for c in cells if c.zero_scores]
    assert sorted(c.expression for c in zero) == sorted(pilot.AXIS_OF_EXPRESSION)
    assert not any(c.baseline for c in zero)
    # seed-major: a shorter list of seeds is a prefix of the full one (the timing rule)
    short = pilot.null_cells(tuple(range(5, 10)))
    assert len(short) == 22
    assert [c.key() for c in short[:20]] == [c.key() for c in cells[:20]]
    assert [c.key() for c in short[20:]] == [c.key() for c in cells[40:]]


def test_the_first_view_trade_leaves_out_the_forced_sale_and_its_reinvestment():
    """Task 99 step 3: the forced sale `f` and the solve's buy-back of its proceeds are both
    forced; the view's first trade is the first date the rest passes the threshold."""
    _probe()  # puts scripts/ on the path
    import pilot_first_dates_probe as fd

    dates = pd.date_range("2004-01-02", periods=5, freq="W-FRI")
    table = pd.DataFrame(
        {
            "index": range(5),
            "engine_traded_notional": [np.nan, 0.0, 0.003, 0.00005, 0.004],
            "left_holdable_weight": [np.nan, 0.0, 0.0015, 0.0, 0.0],
        },
        index=dates,
    )
    out = fd.first_view_trade(table)
    assert out["sale"]["index"] == 2  # the sale alone leaves the buy-back
    assert out["both_legs"]["index"] == 4
    assert fd.first_trade(table)["index"] == 2


def test_the_factor_attribution_explains_exposure_times_the_next_move():
    dates = pd.date_range("2010-01-01", periods=6, freq="W-FRI")
    factors = pd.DataFrame({"a": [0.0, 0.01, 0.02, -0.01, 0.03, 0.0], "b": 0.001}, index=dates)
    exposure = pd.DataFrame(
        {"a": [1.0, 2.0, 0.5, 1.0, 1.0], "b": 0.0, "duration": 9.0}, index=dates[:5]
    )
    active = pd.Series([0.001, 0.002, 0.0, 0.001, 0.0, 0.0], index=dates)
    out = pilot.factor_attribution(exposure, factors, active, ppy=52.0)
    # a: 1*0.01 + 2*0.02 + 0.5*-0.01 + 1*0.03 + 1*0.0 over five dates
    want_a = (0.01 + 0.04 - 0.005 + 0.03 + 0.0) / 5 * 52.0
    assert out["fx_a_explained_annual"] == pytest.approx(want_a)
    assert out["fx_b_explained_annual"] == pytest.approx(0.0)
    assert out["fx_a_exposure_mean"] == pytest.approx(1.1)
    assert "fx_duration_exposure_mean" not in out  # factors only, not the axes
    assert out["fx_unexplained_annual"] == pytest.approx(active.mean() * 52.0 - want_a)


def test_the_cross_sectional_truth_sums_to_zero_across_regions(params):
    factor = weekly_factor(["US", "Japan", "EM", "Canada"], 2)
    plant = plant_axis_signal(factor, 0.2, H, 2, "cross_sectional", params)
    full = plant.truth.dropna()
    assert len(full) > 500
    assert np.abs(full.sum(axis=1)).max() < 1e-9


def test_the_grid_is_g_as_data():
    full = pilot.pilot_cells(pilot.PILOT_GRID)
    assert len(full) == 140
    assert len(pilot.pilot_cells(pilot.PILOT_SMOKE_GRID)) == 8
    live = [c for c in full if not c.baseline]
    assert {c.prior_multiplier for c in live if c.ic != pilot.PRIOR_IC} == {1.0}
    assert {c.prior_multiplier for c in live if c.ic == pilot.PRIOR_IC} == {0.5, 1.0, 2.0}
    for a, b in zip(full[::2], full[1::2], strict=True):  # each live cell is followed by its twin
        assert not a.baseline and b.baseline
        assert (a.expression, a.ic, a.seed, a.prior_multiplier) == (
            b.expression,
            b.ic,
            b.seed,
            b.prior_multiplier,
        )
    assert len({c.key() for c in full}) == len(full)


def test_the_g_grid_is_140_cells_on_the_0070_defaults_with_every_baseline_paired():
    """HANDOFF task 94: G's grid as data, no legacy argument on any cell."""
    cells = pilot.g_cells()
    assert len(cells) == 140 and len({c.key() for c in cells}) == 140
    assert not any(c.legacy_objective or c.legacy for c in cells)
    for a, b in zip(cells[::2], cells[1::2], strict=True):  # each live cell is followed by its twin
        assert not a.baseline and b.baseline
        assert (a.expression, a.ic, a.seed, a.prior_multiplier) == (
            b.expression,
            b.ic,
            b.seed,
            b.prior_multiplier,
        )
    live = [c for c in cells if not c.baseline]
    assert len(live) == 70
    assert {c.prior_multiplier for c in live if c.ic != pilot.PRIOR_IC} == {1.0}
    assert {c.prior_multiplier for c in live if c.ic == pilot.PRIOR_IC} == {0.5, 1.0, 2.0}
    assert {c.seed for c in live} == set(pilot.PILOT_SEEDS)
    assert {c.horizon for c in cells} == {13}
    # the recorded 140-run grid keeps the legacy objective and the same shape
    old = pilot.pilot_cells(pilot.PILOT_GRID)
    assert [(c.expression, c.ic, c.seed, c.prior_multiplier, c.baseline) for c in old] == [
        (c.expression, c.ic, c.seed, c.prior_multiplier, c.baseline) for c in cells
    ]


def test_the_g_summary_gives_mean_min_max_over_seeds_and_the_first_trade():
    rows = []
    for seed, (live, base, first) in enumerate([(0.5, 0.1, 12), (0.3, 0.4, 13)]):
        common = {
            "expression": "directional",
            "ic": 0.35,
            "seed": seed,
            "ic_prior_multiplier": 1.0,
            "transfer": 0.2,
            "turnover_annual": 0.5,
            "te_ex_ante_mean": 0.05,
            "te_p95": 0.06,
            "equity_tracking_variance_share": 0.1,
            "bias_stat": 1.0,
            "inaccurate_share": 0.0,
            "infeasible_te_share": 0.0,
            "lookahead_passed": True,
            "seconds": 10.0,
            "first_trade_index": first,
        }
        rows.append({**common, "baseline": False, "net_ir": live})
        rows.append({**common, "baseline": True, "net_ir": base})
    out = pilot.summarise_g(pd.DataFrame(rows))
    assert len(out) == 1
    r = out.iloc[0]
    assert r["n"] == 2
    assert r["excess_mean"] == pytest.approx(0.15) and r["excess_min"] == pytest.approx(-0.1)
    assert r["excess_max"] == pytest.approx(0.4) and r["excess_positive_share"] == 0.5
    assert (r["first_trade_index_min"], r["first_trade_index_max"]) == (12, 13)


def test_ic_prior_is_varied_in_memory_never_in_params(params):
    before = params.require("constraints.views.ic_prior")
    doubled = pilot.with_ic_prior(params, 2 * before)
    assert doubled.require("constraints.views.ic_prior") == 2 * before
    assert params.require("constraints.views.ic_prior") == before
    assert doubled.params_hash == params.params_hash


# --- the cell runner on the synthetic universe ----------------------------------------------


class PilotStub(StubExposures):
    """The stub of `test_phase2_rule`, with the six factors, the region reporting columns, a
    usage log, and the last two ids without a row (as a store's tradable-only instruments)."""

    def __init__(self, ids, cash):
        super().__init__(ids, cash)
        n = len(self.frame)
        for k, name in enumerate(FACTOR_NAMES):
            self.frame[name] = np.linspace(-1.0 + 0.2 * k, 1.0 - 0.1 * k, n)
        regions = self.frame["region"]
        names = ["US", "Developed Europe", "Japan", "APAC ex-Japan", "Canada", "EM", "Global"]
        for col, region in zip(REGION_COLUMNS, names, strict=True):
            self.frame[col] = (regions == region).astype(float)
        self.unrowed = list(self.frame.index[-2:])
        self.frame = self.frame.drop(index=self.unrowed)
        self.cells = self.cells.drop(index=self.unrowed)
        self._usage = []

    def at(self, date):
        frame = self.frame.copy()
        self._usage.append(
            pd.DataFrame(
                {
                    "instrument": frame.index.astype(str),
                    "parameter": "loadings",
                    "store_week": pd.Timestamp(date),
                    "fitted_through": pd.Timestamp(date),
                    "used_on_date": pd.Timestamp(date),
                }
            )
        )
        return frame

    def axis(self, name, date):
        self.at(date)
        return super().axis(name, date)

    def usage(self):
        if not self._usage:
            return pd.DataFrame(columns=list(USAGE_COLUMNS))
        return pd.concat(self._usage, ignore_index=True).drop_duplicates()


@pytest.fixture(scope="module")
def pilot_inputs(small_universe):
    universe, params = small_universe
    stub = PilotStub(universe.holdable, set(universe.cash))
    index = universe.weekly.index
    rng = np.random.default_rng(11)
    factors = pd.DataFrame(
        rng.normal(scale=0.002, size=(len(index), len(FACTOR_NAMES))),
        index=index,
        columns=list(FACTOR_NAMES),
    )
    overlay = pd.Series(1.0, index=index)
    inputs = pilot.build_inputs(
        universe, stub, factors, params, benchmark_equity="SYN_EQ", overlay=overlay
    )
    return inputs, params, stub


def test_the_rowed_universe_drops_instruments_without_a_row(pilot_inputs):
    inputs, _, stub = pilot_inputs
    rowed = pilot.RowedUniverse(inputs.universe, inputs.rowed)
    date = inputs.universe.audit_dates()[5]
    rowed.covariance(date)
    assert set(stub.unrowed) <= set(inputs.universe.holdable)
    assert not set(stub.unrowed) & set(rowed.holdable)
    assert rowed.weekly is inputs.universe.weekly  # everything else is the universe's


@pytest.mark.slow
@pytest.mark.parametrize("expression", ["directional", "cross_sectional"])
def test_a_pilot_row_has_every_reported_field(pilot_inputs, expression):
    inputs, params, stub = pilot_inputs
    rows = []
    for baseline in (False, True):
        cell = pilot.PilotCell(expression, 0.35, 0, baseline=baseline)
        row, rule, path = pilot.run_pilot_cell(
            inputs, cell, params, lookahead_veto=veto_lookahead, solver="scipy"
        )
        assert set(pilot.ROW_FIELDS) <= set(row)
        assert row["lookahead_passed"], row["lookahead_detail"]
        assert row["status"] == "ok"
        assert np.isfinite(row["net_ir"]) and np.isfinite(row["turnover_annual"])
        assert np.isfinite(row["equity_tracking_variance_share"])
        assert row["n_rebalances"] > 10
        # no weight on an instrument without a row, at any rebalance
        held = path.weights.reindex(columns=stub.unrowed).fillna(0.0)
        assert float(held.abs().to_numpy().max()) == 0.0
        rows.append(row)
    table = pilot.with_excess(pd.DataFrame(rows))
    live = table[~table["baseline"]]
    assert live["net_ir_excess"].iloc[0] == pytest.approx(rows[0]["net_ir"] - rows[1]["net_ir"])
    summary = pilot.summarise(pd.DataFrame(rows))
    assert len(summary) == 1 and summary["n"].iloc[0] == 1


@pytest.mark.slow
def test_a_null_grid_row_carries_the_factor_attribution_and_others_do_not(pilot_inputs):
    """HANDOFF task 99 step 2: the attribution columns are on the null grid's rows only, and the
    explained parts and the remainder add up to the run's annualised active return."""
    inputs, params, _ = pilot_inputs
    cell = pilot.PilotCell("directional", 0.0, 5)
    plain, _, _ = pilot.run_pilot_cell(
        inputs, cell, params, lookahead_veto=veto_lookahead, solver="scipy"
    )
    assert not any(k.startswith("fx_") for k in plain)
    row, _, _ = pilot.run_pilot_cell(
        inputs, cell, params, lookahead_veto=veto_lookahead, solver="scipy", attribution=True
    )
    for name in FACTOR_NAMES:
        assert np.isfinite(row[f"fx_{name}_exposure_mean"])
        assert np.isfinite(row[f"fx_{name}_explained_annual"])
    parts = sum(row[f"fx_{name}_explained_annual"] for name in FACTOR_NAMES)
    assert parts + row["fx_unexplained_annual"] == pytest.approx(row["active_return_annual"])
    assert row["net_ir"] == pytest.approx(plain["net_ir"], abs=1e-12)  # the run is unchanged


# --- HANDOFF task 91: the diagnostic arms --------------------------------------------------


def test_the_diag_grid_is_task_91_as_data():
    cells = pilot.diag_cells()
    assert len(cells) == 14
    assert len({c.key() for c in cells}) == 14
    assert not any(c.baseline for c in cells)
    assert {c.seed for c in cells} == {pilot.DIAG_SEED}
    for expression in pilot.AXIS_OF_EXPRESSION:
        mine = [c for c in cells if c.expression == expression]
        assert [c.ic for c in mine if c.zero_scores] == [0.0]
        sized = [c for c in mine if not c.zero_scores and not c.frictionless]
        assert sorted(c.prior_multiplier for c in sized) == [1.0, 2.0, 4.0, 8.0]
        assert {c.ic for c in sized} == {pilot.DIAG_IC}
        assert sorted(c.ic for c in mine if c.frictionless) == [0.0, pilot.DIAG_IC]
    assert pilot.PilotCell("directional", 0.0, 0, zero_scores=True).key().endswith("_noview")
    assert (
        pilot.PilotCell("directional", 0.35, 0, frictionless=True).key().endswith("_frictionless")
    )


@pytest.fixture(scope="module")
def diag_runs(pilot_inputs):
    inputs, params, _ = pilot_inputs
    out = {}
    arms = {
        "x1": pilot.PilotCell("cross_sectional", 0.35, 0),
        "x2": pilot.PilotCell("cross_sectional", 0.35, 0, 2.0),
        "noview": pilot.PilotCell("cross_sectional", 0.0, 0, zero_scores=True),
        "frictionless": pilot.PilotCell("cross_sectional", 0.35, 0, frictionless=True),
    }
    for name, cell in arms.items():
        keep = {}
        row, rule, path = pilot.run_pilot_cell(
            inputs, cell, params, lookahead_veto=veto_lookahead, solver="scipy", keep=keep
        )
        out[name] = (row, rule, path, keep)
    return out, params


@pytest.mark.slow
def test_the_no_view_book_has_no_view_and_no_alpha(diag_runs):
    runs, _ = diag_runs
    row, rule, _, _ = runs["noview"]
    assert float(rule.scores.abs().to_numpy().max()) == 0.0
    assert float(rule.z.abs().to_numpy().max()) == 0.0
    assert float(rule.views.fillna(0.0).abs().to_numpy().max()) == 0.0
    alpha = rule.alpha().fillna(0.0)
    assert float(alpha.abs().to_numpy().max()) == 0.0
    assert row["zero_scores"] and row["status"] == "ok"


@pytest.mark.slow
def test_the_multiplier_arm_scales_every_view(diag_runs):
    runs, params = diag_runs
    one, two = runs["x1"][1], runs["x2"][1]
    assert runs["x2"][0]["ic_prior"] == pytest.approx(
        2 * params.require("constraints.views.ic_prior")
    )
    # the same plant: the z-scores are identical and the views are exactly twice
    pd.testing.assert_frame_equal(one.z, two.z)
    pd.testing.assert_frame_equal(2.0 * one.views, two.views)
    # the first solve's alpha does not depend on the book, so it is exactly twice
    first = min(one._alpha_rows)
    pd.testing.assert_series_equal(2.0 * one._alpha_rows[first], two._alpha_rows[first])


@pytest.mark.slow
def test_the_frictionless_switch_turns_off_the_spread_and_the_shadow(diag_runs):
    runs, _ = diag_runs
    row, rule, _, keep = runs["frictionless"]
    hold = list(rule.u.holdable)
    assert float(keep["costs"].half_spread_vector(hold).abs().max()) == 0.0
    assert rule.shadow_coeff == 0.0
    diag = pd.DataFrame(rule.diagnostics)
    assert float(diag["shadow_bps"].abs().max()) == 0.0
    assert row["frictionless"] and np.isfinite(row["gross_ir"])
    # the live arm pays a spread; the frictionless one does not
    assert float(runs["x1"][3]["costs"].half_spread_vector(hold).max()) > 0.0


@pytest.mark.slow
def test_one_date_by_hand_matches_the_rule(diag_runs):
    runs, params = diag_runs
    rule = runs["x1"][1]
    dates = sorted(rule.books)
    date = dates[len(dates) // 2]
    check = pilot.hand_check(rule, date, params)
    assert check["max_gap_z"] < 1e-12
    assert check["max_gap_view"] < 1e-12
    assert check["max_gap_alpha"] < 1e-12
    # and without the library: v = ic_prior / sqrt(h) * sigma * (z - mean z)
    z = rule.z.loc[date]
    scale = params.require("constraints.views.ic_prior") / np.sqrt(13)
    hand = scale * rule.sigma.loc[date] * (z - z[z.notna()].mean())
    np.testing.assert_allclose(
        rule.views.loc[date].fillna(0.0).to_numpy(), hand.fillna(0.0).to_numpy(), atol=1e-15
    )


@pytest.mark.slow
def test_the_arithmetic_table_is_derived_from_the_alpha_and_the_costs(diag_runs):
    runs, _ = diag_runs
    _, rule, _, keep = runs["x1"]
    table = pilot.alpha_arithmetic(rule, keep["costs"])
    assert len(table) == len(rule._alpha_rows)
    date = sorted(rule._alpha_rows)[3]
    top = float(rule._alpha_rows[date].abs().max())
    assert float(table.loc[date, "max_abs_alpha_annual_bp"]) == pytest.approx(top * 52 / 1e-4)
    rt = 2 * float(table.loc[date, "half_spread_bp"]) + 2 * float(
        table.loc[date, "shadow_marginal_bp"]
    )
    assert float(table.loc[date, "round_trip_bp"]) == pytest.approx(rt)


# --- HANDOFF task 92: the trading cost's horizon (evidence for decisions/proposed/0070) -----


def test_the_horizon_grid_is_task_92_as_data():
    cells = pilot.horizon_cells()
    assert len(cells) == 16
    assert len({c.key() for c in cells}) == 16
    assert {c.seed for c in cells} == {pilot.DIAG_SEED}
    assert {c.horizon for c in cells} == {13}
    assert {c.prior_multiplier for c in cells} == {1.0}
    for expression in pilot.AXIS_OF_EXPRESSION:
        mine = [c for c in cells if c.expression == expression]
        default = [c for c in mine if c.arm == "default"]
        assert [(c.ic, c.baseline) for c in default] == [(pilot.DIAG_IC, False)]
        arm_a = sorted((c.ic, c.baseline) for c in mine if c.arm == "A")
        assert arm_a == [(0.0, False), (0.0, True), (0.35, False), (0.35, True)]
        assert [(c.ic, c.baseline) for c in mine if c.arm == "B"] == [(pilot.DIAG_IC, False)]
        arm_c = sorted((c.ic, c.baseline) for c in mine if c.arm == "C")
        assert arm_c == [(0.0, False), (0.35, False)]
    # every switch is off by default
    plain = pilot.PilotCell("directional", 0.35, 0)
    assert not (plain.amortise or plain.amortise_shadow or plain.start_noview)
    assert plain.arm == "default" and plain.key() == "duration-dir_ic0.35_h13_s0"


class _FlatCosts:
    """A stand-in cost model: 10bp everywhere, and one attribute the wrapper must pass on."""

    spread_multiplier = 1.0

    def half_spread(self, instrument):
        return 10e-4

    def half_spread_vector(self, instruments):
        return pd.Series({i: 10e-4 for i in instruments}, dtype="float64")


def test_the_amortised_cost_model_divides_only_the_half_spread():
    base = _FlatCosts()
    amortised = pilot.AmortisedCosts(base, 13)
    np.testing.assert_allclose(amortised.half_spread_vector(["A", "B"]).to_numpy(), 10e-4 / 13)
    assert amortised.half_spread("A") == pytest.approx(10e-4 / 13)
    assert amortised.spread_multiplier == 1.0  # everything else is the wrapped model's
    assert base.half_spread_vector(["A"]).iloc[0] == 10e-4  # the wrapped model is untouched
    with pytest.raises(ValueError):
        pilot.AmortisedCosts(base, 0)


@pytest.fixture(scope="module")
def horizon_runs(pilot_inputs):
    inputs, params, _ = pilot_inputs
    import signal_lab.audit.pilot as pilot_module

    out = {}
    arms = {
        "default": pilot.PilotCell(
            "cross_sectional", 0.35, 0, amortise=False, amortise_shadow=False, start_noview=False
        ),
        "A": pilot.PilotCell("cross_sectional", 0.35, 0, amortise=True),
        "B": pilot.PilotCell("cross_sectional", 0.35, 0, amortise=True, amortise_shadow=True),
        "C": pilot.PilotCell("cross_sectional", 0.35, 0, start_noview=True),
    }
    real = pilot_module.run_walk_forward
    for name, cell in arms.items():
        seen = {}

        def capture(*args, _seen=seen, **kwargs):
            _seen["cost_model"] = kwargs["cost_model"]
            return real(*args, **kwargs)

        pilot_module.run_walk_forward = capture
        try:
            keep = {}
            row, rule, path = pilot.run_pilot_cell(
                inputs, cell, params, lookahead_veto=veto_lookahead, solver="scipy", keep=keep
            )
        finally:
            pilot_module.run_walk_forward = real
        out[name] = (row, rule, path, keep, seen["cost_model"])
    return out, params


@pytest.mark.slow
def test_the_solve_sees_the_amortised_cost_and_the_engine_the_full_one(horizon_runs):
    runs, _ = horizon_runs
    row, rule, _, keep, engine_costs = runs["A"]
    hold = list(rule.u.holdable)
    full = keep["costs"].half_spread_vector(hold)
    assert float(full.max()) > 0.0
    assert isinstance(rule.costs, pilot.AmortisedCosts)
    np.testing.assert_allclose(rule.costs.half_spread_vector(hold).to_numpy(), full / 13)
    assert engine_costs is keep["costs"]
    assert not isinstance(engine_costs, pilot.AmortisedCosts)
    assert row["amortise"] and not row["amortise_shadow"] and row["status"] == "ok"
    # the shadow term is the params' in (A)
    assert rule.shadow_coeff == runs["default"][1].shadow_coeff
    # the default arm hands the same model to the solve and to the engine
    d_rule, d_engine = runs["default"][1], runs["default"][4]
    assert d_rule.costs is d_engine is runs["default"][3]["costs"]


@pytest.mark.slow
def test_the_shadow_arm_divides_the_coefficient_in_the_solve(horizon_runs):
    runs, params = horizon_runs
    row, rule, _, _, engine_costs = runs["B"]
    coeff = float(params.get("constraints.turnover.penalty.coefficient", 0) or 0)
    assert coeff > 0
    assert rule.shadow_coeff == pytest.approx(coeff / 13)
    assert isinstance(rule.costs, pilot.AmortisedCosts)
    assert not isinstance(engine_costs, pilot.AmortisedCosts)
    assert row["amortise_shadow"]


@pytest.mark.slow
def test_the_first_book_arm_starts_from_the_no_view_book(horizon_runs, diag_runs):
    runs, _ = horizon_runs
    _, rule_c, path_c, _, _ = runs["C"]
    _, rule_nv, _, _ = diag_runs[0]["noview"]
    first = min(rule_c.books)
    assert first == min(rule_nv.books)
    pd.testing.assert_series_equal(
        rule_c.books[first]["weights"], rule_nv.books[first]["weights"], check_names=False
    )
    assert float(rule_c._alpha_rows[first].abs().max()) == 0.0
    second = sorted(rule_c._alpha_rows)[1]
    assert float(rule_c._alpha_rows[second].abs().max()) > 0.0  # the view from the next date
    report = pilot.first_book_report(rule_c, path_c)
    assert report["first_book_traded_notional"] == pytest.approx(
        float(rule_nv.books[first]["weights"].abs().sum())
    )
    assert all(np.isfinite(v) for k, v in report.items() if k != "first_last_active_weight_corr")


@pytest.mark.slow
def test_the_defaults_reproduce_the_task_91_row(horizon_runs, diag_runs):
    runs, _ = horizon_runs
    row = runs["default"][0]
    task91 = diag_runs[0]["x1"][0]
    for field in ("net_ir", "gross_ir", "transfer", "turnover_annual", "te_ex_ante_mean"):
        np.testing.assert_equal(row[field], task91[field], err_msg=field)  # exact, NaN == NaN
    assert runs["default"][0]["key"] == task91["key"]
    pd.testing.assert_frame_equal(runs["default"][2].weights, diag_runs[0]["x1"][2].weights)


# --- HANDOFF task 93: decisions/0070 built as the default --------------------------------


def test_the_0070_grid_is_the_plain_defaults_and_the_recorded_grids_keep_theirs():
    cells = pilot.cells_0070()
    assert len(cells) == 8 and len({c.key() for c in cells}) == 8
    assert not any(c.legacy_objective for c in cells)
    for expression in pilot.AXIS_OF_EXPRESSION:
        mine = sorted((c.ic, c.baseline) for c in cells if c.expression == expression)
        assert mine == [(0.0, False), (0.0, True), (0.35, False), (0.35, True)]
    for grid in (
        pilot.pilot_cells(pilot.PILOT_GRID),
        pilot.pilot_cells(pilot.PILOT_SMOKE_GRID),
        pilot.diag_cells(),
        pilot.horizon_cells(),
    ):
        assert all(c.legacy_objective for c in grid)


@pytest.mark.slow
@pytest.mark.parametrize("shadow_form", ["trailing", "created"])
def test_the_solve_sees_the_half_spread_over_h_and_the_shadow_is_unchanged(
    small_universe, monkeypatch, shadow_form
):
    """(a) and (e): the cost vector the solve is handed, with and without a view horizon."""
    import signal_lab.portfolio.rebalance as rebalance_module
    from signal_lab.audit.ladder import audit_cost_model

    universe, params = small_universe
    costs = audit_cost_model(universe, params)
    seen: list[dict] = []
    real = rebalance_module.solve

    def capture(alpha, cov, w0, cost, spec, **kw):
        seen.append({"cost": cost.copy(), "quad": kw.get("shadow_quadratic")})
        return real(alpha, cov, w0, cost, spec, **kw)

    monkeypatch.setattr(rebalance_module, "solve", capture)
    out = {}
    for h in (None, H):
        rule = rebalance_module.RebalanceStep(
            universe, costs, params, "scipy", shadow_form=shadow_form, vol_halflife=None,
            vol_overlay="per_series", shadow_coeff=40.0, per_rebalance_cap=None,
            turnover_cap=None, cost_horizon=h,
        )  # fmt: skip
        rule.turnover_log = [0.05] * 60  # a trailing year past the shadow's start
        seen.clear()
        drifted = None
        for date in universe.audit_dates()[:2]:
            cov = universe.covariance(date, None, "per_series")
            hold = [i for i in universe.holdable if i in cov.ids]
            drifted = rule.step(date, pd.Series(0.0, index=hold), drifted)
        out[h] = list(seen)
    half = costs.half_spread_vector(out[None][1]["cost"].index)
    assert float(out[H][0]["cost"].abs().max()) == 0.0  # the first book is built free
    plain, amortised = out[None][1], out[H][1]
    np.testing.assert_allclose((plain["cost"] - half).to_numpy(), (amortised["cost"] - half / H))
    if shadow_form == "trailing":
        assert float((plain["cost"] - half).min()) > 0.0  # the linear shadow is in, undivided
    else:
        assert plain["quad"] == amortised["quad"] and plain["quad"][0] > 0.0
        np.testing.assert_allclose(amortised["cost"].to_numpy(), (half / H).to_numpy())


@pytest.fixture(scope="module")
def runs_0070(pilot_inputs):
    inputs, params, _ = pilot_inputs
    import signal_lab.audit.pilot as pilot_module

    arms = {
        "new": pilot.PilotCell("cross_sectional", 0.35, 0),
        "switches": pilot.PilotCell("cross_sectional", 0.35, 0, amortise=True, start_noview=True),
        "legacy": pilot.PilotCell("cross_sectional", 0.35, 0, legacy=True),
        "noview": pilot.PilotCell("cross_sectional", 0.0, 0, zero_scores=True),
        "noview_legacy": pilot.PilotCell("cross_sectional", 0.0, 0, zero_scores=True, legacy=True),
    }
    out = {}
    real = pilot_module.run_walk_forward
    for name, cell in arms.items():
        seen = {}

        def capture(*args, _seen=seen, **kwargs):
            _seen["cost_model"] = kwargs["cost_model"]
            return real(*args, **kwargs)

        pilot_module.run_walk_forward = capture
        try:
            keep = {}
            row, rule, path = pilot.run_pilot_cell(
                inputs, cell, params, lookahead_veto=veto_lookahead, solver="scipy", keep=keep
            )
        finally:
            pilot_module.run_walk_forward = real
        out[name] = (row, rule, path, keep, seen["cost_model"])
    return out


@pytest.mark.slow
def test_the_default_rule_amortises_in_the_solve_and_the_engine_charges_in_full(runs_0070):
    row, rule, _, keep, engine_costs = runs_0070["new"]
    assert rule.cost_horizon == rule.h == H and rule.first_book_from_no_view
    assert rule.costs is engine_costs is keep["costs"]  # no wrapper: the engine's model is whole
    assert not isinstance(engine_costs, pilot.AmortisedCosts)
    assert row["legacy"] is False and row["status"] == "ok"
    legacy = runs_0070["legacy"][1]
    assert legacy.cost_horizon is None and not legacy.first_book_from_no_view


@pytest.mark.slow
def test_the_default_first_book_is_the_no_view_book_and_the_view_enters_next(runs_0070):
    _, rule, path, _, _ = runs_0070["new"]
    _, rule_nv, path_nv, _, _ = runs_0070["noview_legacy"]
    first = min(rule.books)
    pd.testing.assert_series_equal(
        rule.books[first]["weights"], rule_nv.books[first]["weights"], check_names=False
    )
    assert float(rule._alpha_rows[first].abs().max()) == 0.0
    second = sorted(rule._alpha_rows)[1]
    assert float(rule._alpha_rows[second].abs().max()) > 0.0
    assert len(path.turnover) == len(path_nv.turnover)  # no row for the first date, as before
    # the legacy rule's first book carries the view
    legacy = runs_0070["legacy"][1]
    assert float(legacy._alpha_rows[min(legacy._alpha_rows)].abs().max()) > 0.0


@pytest.mark.slow
def test_the_no_view_run_is_unchanged(runs_0070):
    a, b = runs_0070["noview"], runs_0070["noview_legacy"]
    assert a[1].cost_horizon is None  # a rule with no view keeps a divisor of 1
    pd.testing.assert_frame_equal(a[2].weights, b[2].weights)
    for field in ("net_ir", "gross_ir", "transfer", "turnover_annual", "te_ex_ante_mean"):
        np.testing.assert_equal(a[0][field], b[0][field], err_msg=field)


@pytest.mark.slow
def test_the_defaults_reproduce_task_92s_switches_together_exactly(runs_0070):
    new, old = runs_0070["new"], runs_0070["switches"]
    assert isinstance(old[1].costs, pilot.AmortisedCosts) and isinstance(
        old[1], pilot.FromNoViewRule
    )
    pd.testing.assert_frame_equal(new[2].weights, old[2].weights)
    for field in ("net_ir", "gross_ir", "transfer", "turnover_annual", "te_ex_ante_mean"):
        np.testing.assert_equal(new[0][field], old[0][field], err_msg=field)


def test_a_baseline_twin_is_the_same_arms():
    rows = [
        {"expression": "d", "ic": 0.35, "seed": 0, "ic_prior_multiplier": 1.0, "baseline": b}
        | {"amortise": a, "amortise_shadow": False, "start_noview": False, "net_ir": ir}
        for a, b, ir in [
            (False, False, 0.1),
            (False, True, 0.0),
            (True, False, 0.5),
            (True, True, 0.2),
        ]
    ]
    rows.append(
        {"expression": "d", "ic": 0.35, "seed": 0, "ic_prior_multiplier": 1.0, "baseline": False}
        | {"amortise": True, "amortise_shadow": True, "start_noview": False, "net_ir": 0.7}
    )
    table = pilot.with_excess(pd.DataFrame(rows))
    assert table["net_ir_excess"].iloc[0] == pytest.approx(0.1)
    assert table["net_ir_excess"].iloc[2] == pytest.approx(0.3)
    assert np.isnan(table["net_ir_excess"].iloc[4])  # (B) has no twin


# --- HANDOFF task 100: the acceptance grid, and the step 1 check's arithmetic ---


def test_the_acceptance_grid_is_region_on_fresh_seeds_each_run_paired():
    """Task 100 step 2 (decisions/0074): the acceptance grid as data."""
    cells = pilot.accept_cells()
    assert pilot.PILOT_ACCEPT_GRID == "phase2-pilot-accept"
    assert len(cells) == 150 and len({c.key() for c in cells}) == 150
    assert not any(c.legacy or c.legacy_objective for c in cells)  # no legacy argument
    assert not any(c.zero_scores or c.frictionless for c in cells)
    assert {c.expression for c in cells} == {"cross_sectional"}
    assert {c.ic for c in cells} == set(pilot.PILOT_ICS)
    assert {c.horizon for c in cells} == {13} and {c.prior_multiplier for c in cells} == {1.0}
    assert {c.seed for c in cells} == set(range(15, 30))  # seeds 15 to 29 only
    for a, b in zip(cells[::2], cells[1::2], strict=True):  # each live run followed by its twin
        assert not a.baseline and b.baseline
        assert (a.expression, a.ic, a.seed) == (b.expression, b.ic, b.seed)
    # seed-major: a shorter list of seeds is a prefix of the full one (the timing rule)
    assert [c.seed for c in cells[:10]] == [15] * 10
    short = pilot.accept_cells(tuple(range(15, 18)))
    assert len(short) == 30 and [c.key() for c in short] == [c.key() for c in cells[:30]]


def _accept_table(seeds=(0, 1, 2), twin_ir=0.2, expression="cross_sectional", slope=0.8):
    """A small synthetic pilot table: the twin's net IR fixed, the live run's the twin's plus
    `slope` x IC plus a per-seed offset (-0.01, 0, +0.01, ...), so the excess is known exactly."""
    rows = []
    for j, seed in enumerate(seeds):
        offset = 0.01 * (j - 1)
        for ic in pilot.PILOT_ICS:
            base = {"expression": expression, "ic": ic, "seed": seed, "ic_prior_multiplier": 1.0}
            rows.append({**base, "baseline": False, "net_ir": twin_ir + slope * ic + offset})
            rows.append({**base, "baseline": True, "net_ir": twin_ir})
    return pd.DataFrame(rows)


def test_the_acceptance_check_arithmetic_on_a_small_table():
    """Task 100 step 1: slope, t, gap and the (b1) count, against numpy on a table built by hand."""
    probe = _probe()
    live = probe.live_pairs(_accept_table())
    assert len(live) == 15 and live["net_ir_excess"].notna().all()
    got = probe.a2_b1(live, target=0.30)
    x, y = live["ic"].to_numpy(float), live["net_ir_excess"].to_numpy(float)
    coef = np.polyfit(x, y, 1)
    assert got["slope"] == pytest.approx(coef[0], abs=1e-12)
    assert got["slope"] == pytest.approx(0.8, abs=1e-12)  # the offsets are orthogonal to IC
    resid = y - np.polyval(coef, x)
    se = np.sqrt((resid**2).sum() / (len(x) - 2) / ((x - x.mean()) ** 2).sum())
    assert got["t"] == pytest.approx(coef[0] / se, rel=1e-9)
    assert got["gap"] == pytest.approx(0.8 * 0.35, abs=1e-12)
    # IC 0 runs: excess is the offset (-0.01, 0, +0.01); net IR 0.2 + offset < 0.30: no (b1)
    assert (got["b1_n"], got["b1_count"]) == (3, 0)
    # with the twins at 0.30, only the IC 0 run with a positive offset passes both halves
    high = probe.a2_b1(probe.live_pairs(_accept_table(twin_ir=0.30)), target=0.30)
    assert (high["b1_n"], high["b1_count"]) == (3, 1)
    assert high["b1_share"] == pytest.approx(1 / 3)
    # the check splits by expression and pools the null grid's IC 0 rows only
    grid = pd.concat([_accept_table(), _accept_table(expression="directional")])
    null = pd.concat(
        [_accept_table(seeds=(5, 6), twin_ir=0.30), _accept_table((5, 6), 0.30, "directional")]
    )
    check = probe.accept_check(grid.reset_index(drop=True), null.reset_index(drop=True), 0.30)
    for expression in ("cross_sectional", "directional"):
        assert check[expression]["grid"]["n"] == 15
        assert check[expression]["pooled"]["n"] == 17  # two IC 0 runs added
        assert check[expression]["pooled"]["b1_n"] == 5
        assert check[expression]["grid"]["slope"] == pytest.approx(0.8, abs=1e-12)


# --- HANDOFF task 101: the owner's (a3) grid, and its pooled report ---


def test_the_a3_grid_brings_duration_directional_to_twenty_seeds_each_run_paired():
    """Task 101 step 1 (the grid as data): 130 cells, keys unique, paired, the seed and IC set."""
    cells = pilot.a3_cells()
    assert pilot.PILOT_A3_GRID == "phase2-pilot-a3"
    assert len(cells) == 130 and len({c.key() for c in cells}) == 130
    assert not any(c.legacy or c.legacy_objective for c in cells)  # no legacy argument
    assert not any(c.zero_scores or c.frictionless for c in cells)
    assert {c.expression for c in cells} == {"directional"}
    assert {c.horizon for c in cells} == {13} and {c.prior_multiplier for c in cells} == {1.0}
    for a, b in zip(cells[::2], cells[1::2], strict=True):  # each live run followed by its twin
        assert not a.baseline and b.baseline
        assert (a.expression, a.ic, a.seed) == (b.expression, b.ic, b.seed)
    live = [c for c in cells if not c.baseline]
    got = {(c.ic, c.seed) for c in live}
    want = {(ic, s) for ic in pilot.PILOT_ICS[1:] for s in range(5, 20)}
    want |= {(0.0, s) for s in range(15, 20)}
    assert got == want and len(live) == 65
    seeds = [c.seed for c in cells]
    assert seeds == sorted(seeds)  # seed-major
    # with task 94's seeds 0 to 4 and task 99's IC 0 seeds 5 to 14, every IC has seeds 0 to 19
    task94 = {(ic, s) for ic in pilot.PILOT_ICS for s in range(5)}
    task99 = {(0.0, s) for s in range(5, 15)}
    assert not (got & task94) and not (got & task99)
    union = got | task94 | task99
    assert union == {(ic, s) for ic in pilot.PILOT_ICS for s in range(20)}


def _a3_source(seeds, ics, expression="directional", twin_ir=0.2, slope=0.5, extra=False):
    rows = []
    for seed in seeds:
        for ic in ics:
            cell = pilot.PilotCell(expression, ic, seed)
            base = {
                "expression": expression,
                "ic": ic,
                "seed": seed,
                "ic_prior_multiplier": 1.0,
                "realised_ic_by_column": ic,
                "lookahead_passed": True,
                "seconds": 1.0,
            }
            rows.append(
                {**base, "key": cell.key(), "baseline": False, "net_ir": twin_ir + slope * ic}
            )
            rows.append(
                {**base, "key": cell.key() + "_baseline", "baseline": True, "net_ir": twin_ir}
            )
    if extra:  # rows the pooling must leave out: a prior arm, a zero-score run, the other axis
        rows.append({**rows[0], "key": "p", "ic_prior_multiplier": 2.0, "net_ir": 9.0})
        rows.append({**rows[0], "key": "z", "zero_scores": True, "net_ir": 9.0})
        rows.append({**rows[0], "key": "x", "expression": "cross_sectional", "net_ir": 9.0})
    return pd.DataFrame(rows)


def test_the_a3_report_pools_three_runs_each_excess_inside_its_own_run():
    """Task 101 step 3: the pooling keeps duration directional at x1 without zero-score rows,
    takes each excess against the twin of its own run, and refuses a key in two runs."""
    probe = _probe()
    sources = {
        "A-94": _a3_source(range(5), pilot.PILOT_ICS, twin_ir=0.1, extra=True),
        "A-99": _a3_source(range(5, 15), (0.0,), twin_ir=0.3),
        "A-a3": pd.concat(
            [
                _a3_source(range(5, 20), pilot.PILOT_ICS[1:], twin_ir=0.2),
                _a3_source(range(15, 20), (0.0,), twin_ir=0.4),
            ],
            ignore_index=True,
        ),
    }
    pooled = probe.a3_pool(sources)
    assert {"p", "z", "x"}.isdisjoint(set(pooled["key"]))
    summary, md = probe.a3_report(pooled, 0.30, "A-a3")
    assert summary["n_pairs"] == probe.A3_PAIRS == 100
    assert {k: v["pairs"] for k, v in summary["sources"].items()} == {
        "A-94": 25,
        "A-99": 10,
        "A-a3": 65,
    }
    assert set(summary["pairs_by_ic"].values()) == {20}
    assert summary["slope"] == pytest.approx(0.5, abs=1e-12)  # each excess is 0.5 x IC exactly
    assert summary["gap"] == pytest.approx(0.5 * 0.35, abs=1e-12)
    # IC 0's excess is 0 in every run: no (b1) pass however high the twin
    assert (summary["b1_n"], summary["b1_count"]) == (20, 0)
    assert md[0].startswith("# Task 101 step 3") and any("## The bars" in line for line in md)
    with pytest.raises(ValueError, match="two sources"):
        probe.a3_pool({"one": sources["A-99"], "two": sources["A-99"]})
