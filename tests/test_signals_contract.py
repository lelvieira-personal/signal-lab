"""
The module contract and the wiring (decisions/0077 Q1 to Q3 and Q5, HANDOFF task 109): what
`build_weight_rule` and `run_experiment` do with a signal module's output.

Synthetic universe (`audit.universe.synthetic_universe`, through `test_phase2_rule`'s
`small_universe`) and the pilot tests' hand-built exposure stub. The planted module is handed
through `modules=`, never registered in `REGISTRY`. No vendor data, no store.
"""

# ruff: noqa: F811  (the fixtures of test_phase2_rule are imported by name, as test_phase2_pilot does)
from __future__ import annotations

import copy
import dataclasses
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_phase2_pilot import PilotStub  # noqa: E402
from test_phase2_rule import small_universe  # noqa: E402, F401

from signal_lab.audit import pilot  # noqa: E402
from signal_lab.audit.axis_signals import plant_axis_signal  # noqa: E402
from signal_lab.harness import experiment as ex  # noqa: E402
from signal_lab.harness import phase2_inputs as p2  # noqa: E402
from signal_lab.harness.hypotheses import Hypothesis  # noqa: E402

# the unpatched function, kept before `wired_inputs` points the identity at the synthetic universe
REAL_EXPECTED_IDENTITY = p2.expected_identity
from signal_lab.loaders.base import ReturnPanel  # noqa: E402
from signal_lab.loaders.holdout import HoldoutViolation  # noqa: E402
from signal_lab.measurement.factors import FACTOR_NAMES  # noqa: E402
from signal_lab.signals import REGISTRY, SignalScores, SignalSpec  # noqa: E402
from vetoes.rules import veto_lookahead  # noqa: E402

SIGNAL = "planted_test_signal"


class EngineStub(PilotStub):
    """`PilotStub`, callable as the engine's exposure rule (the six factor columns at `t`)."""

    def __call__(self, date):
        return self.at(date)[list(FACTOR_NAMES)]


def hypothesis(**overrides) -> Hypothesis:
    base = Hypothesis(
        id="H-TEST-0000",
        family="test",
        signal=SIGNAL,
        direction="positive",
        target_axis="region",
        rationale="a planted test signal",
        horizon_weeks="13",
        expected_expression="cross_sectional",
        proposed_by="agent",
        provenance="novel",
        data_required=[],
    )
    return dataclasses.replace(base, **overrides)


@pytest.fixture(scope="module")
def wired_inputs(small_universe):
    universe, params = small_universe
    stub = EngineStub(universe.holdable, set(universe.cash))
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
    # HANDOFF task 111: handed inputs must carry what `run_experiment` would build. Here that is
    # the synthetic universe, so the identity is pointed at it for this module's runs; the real
    # identity is tested on its own below (`REAL_EXPECTED_IDENTITY`).
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            p2, "expected_identity", lambda _params: (inputs.snapshot_id, inputs.params_hash)
        )
        yield inputs, params


def planted_scores(inputs, params, ic=0.35, seed=0) -> pd.DataFrame:
    return plant_axis_signal(inputs.region_factor, ic, 13, seed, "cross_sectional", params).score


def module_of(
    scores: pd.DataFrame,
    observations: pd.DataFrame | None = None,
    pending=None,
    notes: dict | None = None,
):
    def build(_hypothesis, _inputs, dates):
        obs = observations
        if obs is None:
            stacked = scores.stack().index.to_frame(index=False)
            stacked.columns = ["date", "series_id"]
            obs = pd.DataFrame(
                {
                    "series_id": "planted:" + stacked["series_id"].astype(str),
                    "period_end": stacked["date"].to_numpy(),
                    "knowledge_date": stacked["date"].to_numpy(),
                    "used_on_date": stacked["date"].to_numpy(),
                }
            )
        return SignalScores(scores=scores, observation_usage=obs, notes=dict(notes or {}))

    return {SIGNAL: SignalSpec(build=build, pending_owner=pending)}


def a_view_date(rule) -> pd.Timestamp:
    nonzero = rule.views.abs().sum(axis=1)
    return pd.Timestamp(nonzero[nonzero > 0].index[-1])


# --- the contract ------------------------------------------------------------------------------


# The modules the owner has ruled (decisions/0077, owner ruling of 2026-12-07 08:44 ET; HANDOFF
# task 116). Explicit on purpose: a module joins this list only when its ruling is transcribed.
OWNER_RULED_MODULES = (
    "multi_horizon_price_trend_1_3_12m",  # H-2026-0009, items 1 (a) and 2 (b)
    "growth_surprise_vs_trend_3m",  # H-2026-0001, items 1 (a) and 4 (a)
)


def test_the_registry_is_the_experiments_and_every_entry_is_ruled_or_pending():
    """A `REGISTRY` entry runs only if the owner ruled it; any other waits on the owner
    (decisions/0077, addendum of 2026-12-05 and owner ruling of 2026-12-07)."""
    assert ex.SIGNAL_MODULES is REGISTRY
    assert REGISTRY
    for name, spec in REGISTRY.items():
        if spec.pending_owner is None:
            assert name in OWNER_RULED_MODULES, name
        else:
            assert isinstance(spec.pending_owner, str) and spec.pending_owner.strip(), name


def test_a_module_returning_a_holdout_date_is_refused(wired_inputs):
    inputs, params = wired_inputs
    scores = planted_scores(inputs, params)
    late = scores.iloc[[-1]].copy()
    late.index = pd.DatetimeIndex([pd.Timestamp("2020-01-03")])
    with pytest.raises(HoldoutViolation):
        ex.build_weight_rule(
            hypothesis(), None, params, inputs=inputs, modules=module_of(pd.concat([scores, late]))
        )


def test_the_rule_not_the_module_standardises(wired_inputs):
    """A module's own scaling cannot reach the alpha: the views of s and of 7.5 s are equal."""
    inputs, params = wired_inputs
    scores = planted_scores(inputs, params)
    plain = ex.build_weight_rule(
        hypothesis(), None, params, inputs=inputs, modules=module_of(scores)
    )
    scaled = ex.build_weight_rule(
        hypothesis(), None, params, inputs=inputs, modules=module_of(scores * 7.5)
    )
    assert np.nansum(plain.views.abs().to_numpy()) > 0
    pd.testing.assert_frame_equal(plain.views, scaled.views, rtol=1e-12, atol=1e-15)


def test_a_negative_hypothesis_reverses_the_alpha(wired_inputs):
    inputs, params = wired_inputs
    modules = module_of(planted_scores(inputs, params))
    pos = ex.build_weight_rule(hypothesis(), None, params, inputs=inputs, modules=modules)
    neg = ex.build_weight_rule(
        hypothesis(direction="negative"), None, params, inputs=inputs, modules=modules
    )
    date = a_view_date(pos)
    a_pos, a_neg = pos.alpha_at(date), neg.alpha_at(date)
    assert a_pos.abs().sum() > 0
    np.testing.assert_allclose(a_neg.to_numpy(), -a_pos.to_numpy(), rtol=1e-12, atol=1e-15)


def test_pending_owner_is_refused_with_its_text(wired_inputs):
    inputs, params = wired_inputs
    text = "decisions/0077 For the owner items 1 and 2"
    modules = module_of(planted_scores(inputs, params), pending=text)
    with pytest.raises(ex.SignalModuleMissing, match=text):
        ex.resolve_signal_module(hypothesis(), modules)
    with pytest.raises(ex.SignalModuleMissing, match=text):
        ex.build_weight_rule(hypothesis(), None, params, inputs=inputs, modules=modules)


def test_both_is_refused_as_two_tests(wired_inputs):
    inputs, params = wired_inputs
    modules = module_of(planted_scores(inputs, params))
    with pytest.raises(ValueError, match="two tests"):
        ex.build_weight_rule(
            hypothesis(expected_expression="both"), None, params, inputs=inputs, modules=modules
        )


def test_the_wired_rule_is_on_the_0070_defaults_with_the_hypothesis(wired_inputs):
    inputs, params = wired_inputs
    rule = ex.build_weight_rule(
        hypothesis(), None, params, inputs=inputs, modules=module_of(planted_scores(inputs, params))
    )
    assert rule.hypothesis_id == "H-TEST-0000"
    assert rule.cost_horizon == rule.h  # amortise_costs=True (decisions/0070)
    assert rule.first_book_from_no_view  # free_first_book=False (decisions/0070)
    assert list(rule.sigma.columns) == list(rule.scores.columns)


def test_no_inputs_builds_them_from_params(wired_inputs, monkeypatch):
    """`inputs=None`: the run builds its own `Phase2Inputs` from params (decisions/0077 Q2 and
    its addendum of 2026-12-04, HANDOFF task 111), through `build_phase2_inputs` only."""
    inputs, params = wired_inputs
    calls = []

    def build(p):
        calls.append(p)
        return inputs

    monkeypatch.setattr(p2, "build_phase2_inputs", build)
    rule = ex.build_weight_rule(
        hypothesis(), None, params, modules=module_of(planted_scores(inputs, params))
    )
    assert calls == [params]
    handed = ex.build_weight_rule(
        hypothesis(), None, params, inputs=inputs, modules=module_of(planted_scores(inputs, params))
    )
    pd.testing.assert_frame_equal(rule.views, handed.views)
    assert len(calls) == 1  # handed inputs are checked, never rebuilt


def test_a_blocked_hypothesis_never_builds_inputs(wired_inputs, monkeypatch):
    inputs, params = wired_inputs

    def build(_p):
        raise AssertionError("built inputs for a blocked hypothesis")

    monkeypatch.setattr(p2, "build_phase2_inputs", build)
    modules = module_of(planted_scores(inputs, params), pending="decisions/0077 item 4")
    with pytest.raises(ex.SignalModuleMissing):
        ex.build_weight_rule(hypothesis(), None, params, modules=modules)
    with pytest.raises(ValueError, match="two tests"):
        ex.build_weight_rule(
            hypothesis(expected_expression="both"),
            None,
            params,
            modules=module_of(planted_scores(inputs, params)),
        )


@pytest.mark.parametrize(
    "field, value",
    [("snapshot_id", "bloomberg-v0"), ("params_hash", "0" * 64), ("snapshot_id", None)],
)
def test_handed_inputs_that_are_not_the_runs_own_are_refused(wired_inputs, field, value):
    inputs, params = wired_inputs
    other = dataclasses.replace(inputs, **{field: value})
    with pytest.raises(ValueError, match="do not match what run_experiment would build"):
        ex.build_weight_rule(
            hypothesis(),
            None,
            params,
            inputs=other,
            modules=module_of(planted_scores(inputs, params)),
        )


def test_build_inputs_records_its_snapshot_and_params(wired_inputs):
    inputs, params = wired_inputs
    assert inputs.snapshot_id == inputs.universe.panel.snapshot_id
    assert inputs.params_hash == params.params_hash


def test_the_expected_identity_is_the_bloomberg_loaders_default_and_the_params_hash(params):
    import inspect

    from signal_lab.loaders.bloomberg import BloombergLoader

    default = inspect.signature(BloombergLoader.load_returns).parameters["snapshot_id"].default
    assert p2.PHASE2_SNAPSHOT_ID == default
    assert REAL_EXPECTED_IDENTITY(params) == (default, params.params_hash)


def test_run_measurement_reexports_the_moved_loader():
    """`scripts/run_measurement.py` imports the loader from `harness`, unchanged (HANDOFF 111)."""
    sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "scripts")]
    import run_measurement as RM

    from signal_lab.harness import factor_inputs as fi

    assert RM.load_inputs is fi.load_inputs
    assert RM.read_baa10y is fi.read_baa10y
    assert RM.LOADER_REPORT is fi.LOADER_REPORT
    assert (RM.FACTOR_SETS, RM.ESTIMATION_STARTS, RM.BAA10Y_ROLE) == (
        fi.FACTOR_SETS,
        fi.ESTIMATION_STARTS,
        fi.BAA10Y_ROLE,
    )


def test_a_caller_panel_from_another_snapshot_is_refused(wired_inputs):
    inputs, params = wired_inputs
    own = inputs.universe.panel
    other = ReturnPanel(
        levels=own.levels,
        returns=own.returns,
        meta=own.meta,
        snapshot_id=f"{own.snapshot_id}-other",
        source=own.source,
    )
    with pytest.raises(ValueError, match="snapshot"):
        ex.run_experiment(
            hypothesis(),
            None,
            other,
            None,
            params,
            inputs=inputs,
            modules=module_of(planted_scores(inputs, params)),
        )


# --- an honest planted run through run_experiment ----------------------------------------------


@pytest.fixture(scope="module")
def honest_run(wired_inputs):
    inputs, params = wired_inputs
    result = ex.run_experiment(
        hypothesis(),
        None,
        None,
        None,
        params,
        inputs=inputs,
        modules=module_of(planted_scores(inputs, params)),
        run_id="R-test-wiring",
    )
    return result, params


@pytest.mark.slow
def test_lookahead_passes_on_an_honest_planted_run(honest_run):
    result, params = honest_run
    obs = result.run_context.observation_usage
    assert obs["series_id"].astype(str).str.startswith("planted:").any()
    assert (
        result.run_context.parameter_usage["parameter"]
        .astype(str)
        .str.startswith("zscore_H-TEST-0000")
        .any()
    )
    verdict = veto_lookahead(result.run_context, params)
    assert verdict.passed, verdict.detail


@pytest.mark.slow
def test_lookahead_fails_on_one_observation_read_early(honest_run):
    result, params = honest_run
    ctx = copy.copy(result.run_context)
    used = pd.Timestamp(result.run_context.observation_usage["used_on_date"].iloc[0])
    early = pd.DataFrame(
        {
            "series_id": ["planted:early"],
            "period_end": [used],
            "knowledge_date": [used + pd.Timedelta(days=7)],
            "used_on_date": [used],
        }
    )
    ctx.observation_usage = pd.concat(
        [result.run_context.observation_usage, early], ignore_index=True
    )
    assert not veto_lookahead(ctx, params).passed


@pytest.mark.slow
def test_the_reports_are_artifacts_and_metrics(honest_run):
    result, _ = honest_run
    for name in ("active_exposure", "tracking_variance", "transfer_by_view"):
        assert isinstance(result.artifacts[name], pd.DataFrame) and len(result.artifacts[name])
    for name in ("transfer", "equity_tracking_variance_share"):
        assert name in result.metrics
    assert np.isfinite(result.path.information_ratio())


# --- a module's refusal and a thin signal (decisions/proposed/0083 (d) 1 to 3, HANDOFF task 126) --


def raising_module(exc: BaseException):
    def build(_hypothesis, _inputs, _dates):
        raise exc

    return {SIGNAL: SignalSpec(build=build)}


def _cycle(tmp_path, monkeypatch, wired, modules, ready, blocked=()):
    """
    `nightly_cycle.main` on a synthetic snapshot, with triage handing it `ready` and `blocked`,
    the planted module in the registry for this test only, and the run's `Phase2Inputs` the
    synthetic universe's (so nothing is built from params, and no loader is called).
    """
    import types

    scripts = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import nightly_cycle as cycle

    import signal_lab.params as params_module
    from signal_lab.harness.hypotheses import HypothesisRegistry
    from signal_lab.harness.snapshot import build_snapshot

    inputs, params = wired
    build_snapshot("plant-v1", "synthetic", params, snapshots_dir=tmp_path)
    triaged = {
        "ready": list(ready),
        "blocked": [
            (h, types.SimpleNamespace(missing=["SYN_ABSENT"]), Path(f"{h.id}.yaml"))
            for h in blocked
        ],
        "rejected": [],
    }
    monkeypatch.setattr(params_module, "get_params", lambda: params)
    monkeypatch.setattr(HypothesisRegistry, "triage", lambda self, ids: triaged)
    monkeypatch.setattr(ex, "resolve_phase2_inputs", lambda _inputs, _params: inputs)
    for name, spec in modules.items():
        monkeypatch.setitem(ex.SIGNAL_MODULES, name, spec)
    db = tmp_path / "runs.db"
    argv = ["--snapshot", "plant-v1", "--db", str(db), "--snapshots-dir", str(tmp_path)]
    argv += ["--requests-dir", str(tmp_path / "requests")]
    return cycle.main(argv)


def _rows_for(db, hypothesis_id):
    from signal_lab.results.store import ResultsStore

    store = ResultsStore(db, db.parent / "artifacts")
    runs = store.list_runs()
    runs = runs[runs["hypothesis_id"] == hypothesis_id] if len(runs) else runs
    return runs, store.transitions(hypothesis_id)


@pytest.mark.parametrize(
    "exc", [ValueError("bug"), KeyError("bug")], ids=["ValueError", "KeyError"]
)
def test_a_coding_error_is_never_recorded_as_a_data_condition(
    wired_inputs, tmp_path, monkeypatch, exc
):
    """T1: the cycle re-raises the module's own exception and records nothing for it."""
    h = hypothesis(id="H-TEST-0001")
    with pytest.raises(type(exc)) as raised:
        _cycle(tmp_path, monkeypatch, wired_inputs, raising_module(exc), ready=[h])
    assert raised.value is exc
    runs, transitions = _rows_for(tmp_path / "runs.db", h.id)
    assert len(runs) == 0, "no runs row, of any blocked:* status, for a module that raised"
    assert len(transitions) == 0


def test_a_holdout_violation_from_a_module_propagates(wired_inputs, tmp_path, monkeypatch):
    """T2: `HoldoutViolation` is never caught by the cycle (0083 (d) 2)."""
    h = hypothesis(id="H-TEST-0002")
    exc = HoldoutViolation("planted: a date on or after HOLDOUT_START")
    with pytest.raises(HoldoutViolation) as raised:
        _cycle(tmp_path, monkeypatch, wired_inputs, raising_module(exc), ready=[h])
    assert raised.value is exc
    runs, transitions = _rows_for(tmp_path / "runs.db", h.id)
    assert len(runs) == 0 and len(transitions) == 0


def test_blocked_data_rows_survive_a_loud_stop_in_the_ready_loop(
    wired_inputs, tmp_path, monkeypatch
):
    """T4: triage's `blocked:data` rows are written before the ready loop, so a stop keeps them."""
    ready = hypothesis(id="H-TEST-0003")
    parked = hypothesis(id="H-TEST-0004", family="parked")
    with pytest.raises(ValueError, match="bug"):
        _cycle(
            tmp_path,
            monkeypatch,
            wired_inputs,
            raising_module(ValueError("bug")),
            ready=[ready],
            blocked=[parked],
        )
    runs, _ = _rows_for(tmp_path / "runs.db", parked.id)
    assert list(runs["status"]) == ["blocked:data"]
    # 0083 (d) 4c, owner ruling of 2026-12-22 (HANDOFF task 128): "data", not "coverage".
    assert list(runs["killed_by"]) == ["data"]
    assert list(runs["family"]) == ["parked"]
    assert len(_rows_for(tmp_path / "runs.db", ready.id)[0]) == 0


def test_notes_are_flattened_to_counts():
    frame = ex.notes_frame({"dates": 10, "lost": {"A": {"stale": 2, "short": 0}, "B": 1}})
    assert list(frame.columns) == ["count"]
    expected = {"dates": 10, "lost.A.stale": 2, "lost.A.short": 0, "lost.B": 1}
    assert frame["count"].to_dict() == expected
    assert list(ex.notes_frame({}).columns) == ["count"]
    with pytest.raises(ValueError, match="counts only"):
        ex.notes_frame({"why": "stale"})


@pytest.mark.slow
def test_a_signal_nan_in_every_cell_completes_with_zero_views(wired_inputs):
    """T3: decisions/proposed/0083 (a), the unverified line: a scores frame all NaN completes."""
    inputs, params = wired_inputs
    empty = planted_scores(inputs, params) * np.nan
    notes = {"dates": len(empty), "dates_scored_by_group": {str(g): 0 for g in empty.columns}}
    modules = module_of(empty, notes=notes)
    rule = ex.build_weight_rule(hypothesis(), None, params, inputs=inputs, modules=modules)
    # a missing score is z = 0, so every view is zero where sigma is known; where sigma is NaN
    # (its warm-up) the view is NaN for any signal, an honest planted one included
    # (`alpha.cross_sectional_views`: v = scale * sigma * zc)
    honest = ex.build_weight_rule(
        hypothesis(), None, params, inputs=inputs, modules=module_of(planted_scores(inputs, params))
    )
    assert rule.views.isna().equals(honest.views.isna())
    known = rule.views.notna().to_numpy()
    assert known.any() and (rule.views.to_numpy()[known] == 0.0).all()
    result = ex.run_experiment(
        hypothesis(), None, None, None, params, inputs=inputs, modules=modules, run_id="R-test-nan"
    )
    assert result.status == "completed"
    counts = result.artifacts["notes"]["count"].to_dict()
    assert counts["dates"] == len(empty)
    assert all(counts[f"dates_scored_by_group.{g}"] == 0 for g in empty.columns)
    assert "notes" not in result.metrics


@pytest.mark.slow
def test_a_burn_in_of_52_nan_dates_completes(wired_inputs):
    """T6: NaN on the first 52 dates (a burn-in) is not a refusal."""
    inputs, params = wired_inputs
    scores = planted_scores(inputs, params).copy()
    scores.iloc[:52] = np.nan
    notes = {"dates": len(scores), "dates_in_burn_in": 52}
    result = ex.run_experiment(
        hypothesis(),
        None,
        None,
        None,
        params,
        inputs=inputs,
        modules=module_of(scores, notes=notes),
        run_id="R-test-burn-in",
    )
    assert result.status == "completed"
    assert result.artifacts["notes"]["count"].to_dict() == notes
