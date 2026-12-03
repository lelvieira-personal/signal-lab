"""
The phase-2 run inputs moved out of the pilot into `harness.phase2_inputs` (HANDOFF task 107,
decisions/0077 Q2): the move changes no frame, and `phase2_run_setup` resolves the settings
`audit.pilot.run_pilot_cell` resolves for a default cell.

Synthetic universe (`audit.universe.synthetic_universe`, through `test_phase2_rule`'s
`small_universe`) and the pilot tests' hand-built exposure stub. No vendor data, no store.

The fingerprints below were taken from `audit.pilot` before the move (HEAD `500c46a`); the pilot's
names are now the moved objects, so the same calls must give the same bytes.
"""

# ruff: noqa: F811  (the fixtures of test_phase2_rule are imported by name, as test_phase2_pilot does)
from __future__ import annotations

import dataclasses
import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_phase2_pilot import PilotStub  # noqa: E402
from test_phase2_rule import small_universe  # noqa: E402, F401

from signal_lab.audit import pilot  # noqa: E402
from signal_lab.harness import phase2_inputs as p2  # noqa: E402
from signal_lab.harness.costs import CostModel  # noqa: E402
from signal_lab.measurement.factors import FACTOR_NAMES  # noqa: E402
from vetoes.rules import veto_lookahead  # noqa: E402


def fingerprint(obj) -> str:
    """sha256 over a frame's or series' index, columns and float bytes (NaN included)."""
    h = hashlib.sha256()
    if isinstance(obj, pd.Series):
        obj = obj.to_frame()
    h.update(np.asarray(pd.DatetimeIndex(obj.index).asi8).tobytes())
    h.update("|".join(map(str, obj.columns)).encode())
    h.update(np.ascontiguousarray(obj.to_numpy(dtype=float)).tobytes())
    return h.hexdigest()


def rowed_fingerprint(rowed) -> str:
    h = hashlib.sha256()
    for date in sorted(rowed):
        h.update(str(pd.Timestamp(date).value).encode())
        h.update("|".join(sorted(rowed[date])).encode())
    return h.hexdigest()


@pytest.fixture(scope="module")
def overlay_params(small_universe, params):
    """`small_universe`'s params with the scalar overlay of decisions/0042 put back."""
    _, slim = small_universe
    audit = dict(slim.audit)
    audit["covariance"] = {
        **dict(slim.audit["covariance"]),
        "vol_overlay": dict(params.audit["covariance"]["vol_overlay"]),
    }
    return dataclasses.replace(slim, audit=audit)


@pytest.fixture(scope="module")
def moved_inputs(small_universe, overlay_params):
    universe, _ = small_universe
    stub = PilotStub(universe.holdable, set(universe.cash))
    index = universe.weekly.index
    rng = np.random.default_rng(11)
    factors = pd.DataFrame(
        rng.normal(scale=0.002, size=(len(index), len(FACTOR_NAMES))),
        index=index,
        columns=list(FACTOR_NAMES),
    )
    inputs = pilot.build_inputs(universe, stub, factors, overlay_params, benchmark_equity="SYN_EQ")
    return inputs, overlay_params, stub


def test_the_pilot_names_are_the_moved_objects():
    assert pilot.RowedUniverse is p2.RowedUniverse
    assert pilot.overlay_scalars is p2.overlay_scalars
    assert pilot.factor_covariance is p2.factor_covariance
    assert pilot.build_inputs is p2.build_inputs
    assert pilot.clear_usage is p2.clear_usage
    assert pilot.PilotInputs is p2.Phase2Inputs
    assert pilot.BENCHMARK_EQUITY == p2.BENCHMARK_EQUITY == "NDUEACWF"


# taken from `audit.pilot` at HEAD 500c46a, before the move
PINS: dict[str, str] = {
    "rowed": "4b80caeb9f55f80c73e6e1a67f2b268e23c2c60be9e3f3e38496735ede31bffc",
    "overlay": "2e4bde93840fcb565f605f1fb987ea16d3ce5c7f7e0bfabc70eb22256ec4ba76",
    "duration_factor": "3073893cdb61a06008bdc0bbc2df33b5e4062edf3cb92a80ee8994817056c1f4",
    "region_factor": "412810f828f4bf669b17ad3e50d8cbc66e601949828500584e3af354ba753e37",
    "duration_sigma": "b1a69ea1851f99e684b484be0c30d0c933c2ca7a4d48ac9d6a0815dfeb34392e",
    "region_sigma": "33187c384560c8412349da93ba811cdefcd8f5df0dad9f562096cb19b8d3e05e",
    "factor_covariance": "966fe3e7aa7d4b638897406aee3a7f17bf6b8aaba7487ff7e3964289ac1f848c",
    "holdable": "SYN000|SYN001|SYN002|SYN004|SYN005|SYN006|SYN007|SYN008|SYN009|SYN010|SYN012|SYN013",
    "notes": "[('dates', 207), ('dates_without_duration_factor', 0), ('dates_without_rows', 0), "
    "('region_members', {'US': 4, 'Developed Europe': 0, 'Japan': 4, 'APAC ex-Japan': 0, "
    "'Canada': 0, 'EM': 0})]",
}


def _fingerprints(inputs, params) -> dict[str, str]:
    dates = inputs.universe.audit_dates()
    covs = pd.concat(
        [p2.factor_covariance(inputs, d, params).stack() for d in (dates[10], dates[30], dates[-1])]
    )
    rowed = p2.RowedUniverse(inputs.universe, inputs.rowed)
    rowed.covariance(dates[5])
    return {
        "rowed": rowed_fingerprint(inputs.rowed),
        "overlay": fingerprint(inputs.overlay),
        "duration_factor": fingerprint(inputs.duration_factor),
        "region_factor": fingerprint(inputs.region_factor),
        "duration_sigma": fingerprint(inputs.duration_sigma),
        "region_sigma": fingerprint(inputs.region_sigma),
        "factor_covariance": hashlib.sha256(covs.to_numpy(float).tobytes()).hexdigest(),
        "holdable": "|".join(rowed.holdable),
        "notes": repr(sorted(inputs.notes.items())),
    }


def test_the_moved_functions_return_the_same_frames_as_before(moved_inputs):
    inputs, params, _ = moved_inputs
    got = _fingerprints(inputs, params)
    assert np.isfinite(inputs.overlay.dropna()).all() and inputs.overlay.notna().any()
    assert got == PINS


@pytest.mark.parametrize("expression", ["directional", "cross_sectional"])
def test_phase2_run_setup_resolves_what_run_pilot_cell_resolves(
    moved_inputs, expression, monkeypatch
):
    inputs, params, stub = moved_inputs
    seen: dict = {}

    class Stop(Exception):
        pass

    real_rule = pilot.Phase2Rule

    def record_rule(universe, costs, run_params, solver, **kwargs):
        seen["rule"] = dict(universe=universe, costs=costs, solver=solver, **kwargs)
        return real_rule(universe, costs, run_params, solver, **kwargs)

    def record_engine(panel, rule, benchmark, exposure_rule, **kwargs):
        seen["engine"] = dict(benchmark=benchmark, **kwargs)
        raise Stop

    monkeypatch.setattr(pilot, "Phase2Rule", record_rule)
    monkeypatch.setattr(pilot, "run_walk_forward", record_engine)
    cell = pilot.PilotCell(expression, 0.35, 0)  # a default cell
    with pytest.raises(Stop):
        pilot.run_pilot_cell(inputs, cell, params, lookahead_veto=veto_lookahead)

    setup = p2.phase2_run_setup(params, universe=inputs.universe, rowed=inputs.rowed)
    rule, engine = seen["rule"], seen["engine"]
    assert isinstance(setup.universe, p2.RowedUniverse)
    assert setup.universe._u is rule["universe"]._u is inputs.universe
    assert setup.universe._rowed is rule["universe"]._rowed
    assert setup.solver == rule["solver"]
    for name in (
        "shadow_form",
        "vol_halflife",
        "vol_overlay",
        "shadow_coeff",
        "per_rebalance_cap",
        "turnover_cap",
        "amortise_costs",
        "free_first_book",
    ):
        assert getattr(setup, name) == rule[name], name
    assert setup.amortise_costs is True and setup.free_first_book is False  # decisions/0070
    assert setup.rebalance_day == engine["rebalance_day"]
    assert setup.cash_instrument == engine["cash_instrument"]
    assert setup.benchmark is engine["benchmark"]
    assert engine["cost_model"] is rule["costs"]  # a default cell's solve sees the engine's model
    assert isinstance(setup.costs, CostModel) and type(setup.costs) is type(rule["costs"])
    assert setup.costs.spread_multiplier == rule["costs"].spread_multiplier == 1.0
    assert setup.costs.buckets == rule["costs"].buckets
    ids = list(inputs.universe.holdable)
    pd.testing.assert_series_equal(
        setup.costs.half_spread_vector(ids), rule["costs"].half_spread_vector(ids)
    )


def test_phase2_run_setup_builds_the_rowed_sets_from_the_exposures(moved_inputs):
    inputs, params, stub = moved_inputs
    setup = p2.phase2_run_setup(params, universe=inputs.universe, exposures=stub)
    assert setup.universe._rowed == inputs.rowed
    assert setup.universe._u is inputs.universe


def _m7_gate():
    scripts = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import m7_gate

    return m7_gate


def test_the_gate_runs_the_four_named_cells():
    keys = [c.key() for c in _m7_gate().gate_cells()]
    assert keys == [
        "region-xs_ic0.35_h13_s15",
        "region-xs_ic0.35_h13_s15_baseline",
        "region-xs_ic0.00_h13_s15",
        "region-xs_ic0.00_h13_s15_baseline",
    ]


def test_the_gate_fails_on_a_gap_above_1e9_or_a_lookahead_failure():
    gate = _m7_gate()
    ok = {"gap": 0.0, "lookahead_passed": True}
    assert gate.verdict([ok, {**ok, "gap": 1e-9}])
    assert not gate.verdict([ok, {**ok, "gap": 2e-9}])
    assert not gate.verdict([ok, {**ok, "gap": float("nan")}])
    assert not gate.verdict([ok, {**ok, "lookahead_passed": False}])
