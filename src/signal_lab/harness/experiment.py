"""
`run_experiment()` — the only sanctioned way to run anything.

SUBSTRATE section 2: "Run experiments through `run_experiment()` and only
through it." So it lives here rather than inside a script, and every caller
goes through it.

The chain, and what is missing from each link:

    hypothesis
      -> signal module      the contract is `signals/` (decisions/0077 Q1); `REGISTRY` is
                            empty until a real module lands (M7-3).
      -> exposure matrix    BUILT (decisions/0049, 0050, 0055): the `ExposureMap` of the
                            store `params/` names.
      -> optimiser          BUILT: `portfolio.phase2.Phase2Rule` (decisions/0059 C, 0070),
                            wired by `build_weight_rule` on the pilot's universe, costs and
                            inputs (`harness.phase2_inputs`, decisions/0077 Q2; HANDOFF 109).
      -> weight rule
      -> walk-forward engine   PHASE 1, BUILT AND VALIDATED
      -> RunContext -> vetoes -> store

Phase 1 finished the last three links. The first three raise precise, separate
errors rather than one vague "not implemented", because "blocked: no signal
module for real_policy_rate_change_3m" tells the owner what to build next and
"blocked: no engine" told them nothing they did not already know.

`validate_pipeline()` runs a planted synthetic path through the built part of
the chain end to end. It exists to prove the plumbing, and its runs are tagged
`status='validation'` and excluded from the leaderboard, because a run that
tests the harness is not a result about markets.
"""

from __future__ import annotations

import numbers
from dataclasses import dataclass
from typing import Any

import pandas as pd

from signal_lab.harness.conviction import entropy_conviction  # noqa: F401  (phase 2 objective)
from signal_lab.harness.costs import CostModel
from signal_lab.harness.engine import (
    PortfolioPath,
    constant_exposures,
    run_walk_forward,
    to_run_context,
)
from signal_lab.harness.hypotheses import Hypothesis
from signal_lab.harness.run_context import RunContext
from signal_lab.harness.snapshot import Snapshot
from signal_lab.loaders.base import ReturnPanel
from signal_lab.loaders.holdout import enforce_holdout
from signal_lab.params import Params, get_params
from signal_lab.signals import REGISTRY, SignalInputs, SignalScores, SignalSpec


class ExperimentBlocked(Exception):
    """A link in the chain is missing. The `status` attribute says which."""

    status = "blocked:unknown"


class SignalModuleMissing(ExperimentBlocked):
    """No signal module implements this hypothesis. Phase 3."""

    status = "blocked:no_signal_module"


class ExposureMatrixMissing(ExperimentBlocked):
    """No characteristic map for this run: no store, a wrong one, or no week for the date."""

    status = "blocked:no_exposure_matrix"


class OptimiserMissing(ExperimentBlocked):
    """No exposure-space solver for this hypothesis (a measurement, or an axis with no `sigma`)."""

    status = "blocked:no_optimiser"


# decisions/0077 Q1 (HANDOFF task 109): the registry of `signals/`, keyed by the hypothesis
# `signal` field. Empty until a real module is registered (M7-3); SUBSTRATE section 5.6 keeps the
# search shut until the macro block lands in any case.
SIGNAL_MODULES: dict[str, SignalSpec] = REGISTRY

# the hypothesis's `direction`, applied to the module's scores once, before the rule (Q1)
DIRECTION_SIGN = {"positive": 1.0, "negative": -1.0}
BOTH_MESSAGE = (
    "expected_expression 'both' is two tests (decisions/0059 item 2): register one hypothesis "
    "per expression"
)


@dataclass
class ExperimentResult:
    """What a completed run produced, before any veto has looked at it."""

    run_context: RunContext
    path: PortfolioPath
    metrics: dict[str, float]
    artifacts: dict[str, pd.DataFrame]
    status: str = "completed"


def resolve_signal_module(hypothesis: Hypothesis, modules: dict[str, Any] | None = None):
    """
    The module that implements this hypothesis: a signal, or for a measurement
    hypothesis an estimator. Named by kind so the digest reads correctly --
    "no estimator implements conviction_..." rather than calling it a signal.

    `modules` replaces the registry (tests and `scripts/m7_gate.py` register a planted module
    there, never in `REGISTRY`). A spec whose `pending_owner` is set is refused, quoting it: the
    module is built on the record's default and waits for the owner's ruling (decisions/0077 Q5).
    """
    registry = SIGNAL_MODULES if modules is None else modules
    module = registry.get(hypothesis.signal)
    if module is None:
        what = "estimator" if hypothesis.is_measurement else "signal module"
        raise SignalModuleMissing(
            f"no {what} implements {hypothesis.signal!r} (family {hypothesis.family}); "
            f"the Implementer role writes it in phase 3"
        )
    pending = getattr(module, "pending_owner", None)
    if pending:
        raise SignalModuleMissing(
            f"the module for {hypothesis.signal!r} waits on the owner: {pending}"
        )
    return module


def resolve_exposures(snapshot: Snapshot | None, params: Params | None = None, root=None):
    """
    The characteristic map as of each date (decisions/0015, 0050, 0055): an `ExposureMap` built
    from the store that `data.characteristics` in `params/` names, which is also the engine's
    ExposureRule. `root` is the folder holding the stores (tests pass a temp one).

    `snapshot` is not used yet. Tying a store to the returns a snapshot holds is not designed.

    Raises rather than returning an identity matrix. A silent identity would make every
    exposure equal its weight, the risk decomposition would report pure idiosyncratic risk, and
    nothing would look broken. It raises when the store is absent, when its hash is not the one
    `params/` names, and (from the map) when a date has no store week within six days.
    """
    from signal_lab.characteristics.exposures import ExposureMap

    return ExposureMap.from_params(params, root)


@dataclass
class _Phase2Build:
    rule: Any  # portfolio.phase2.Phase2Rule
    setup: Any  # harness.phase2_inputs.Phase2RunSetup
    signal: SignalScores
    scores: pd.DataFrame  # the module's scores times the direction sign
    inputs: Any  # harness.phase2_inputs.Phase2Inputs, handed and checked, or built here


def resolve_phase2_inputs(inputs: Any, params: Params):
    """
    The run's `Phase2Inputs` (decisions/0077 Q2 and its addendum of 2026-12-04, HANDOFF task
    111): built from params (`harness.phase2_inputs.build_phase2_inputs`) when none are handed;
    handed inputs are refused with a `ValueError` unless their `snapshot_id` and params hash are
    the ones the run would build (`check_handed_inputs`), so the cycle may build once and reuse.
    """
    from signal_lab.harness import phase2_inputs as p2

    if inputs is None:
        return p2.build_phase2_inputs(params)
    p2.check_handed_inputs(inputs, params)
    return inputs


def _sigma_for(hypothesis: Hypothesis, inputs: Any, scores: pd.DataFrame):
    """`sigma` on the scores' dates and columns, as `run_pilot_cell` reindexes it (Q2)."""
    axis = hypothesis.target_axis
    if axis == "region":
        return inputs.region_sigma.reindex(index=scores.index, columns=scores.columns)
    if axis == "duration":
        return inputs.duration_sigma.reindex(scores.index)
    raise OptimiserMissing(
        f"the phase-2 inputs carry a sigma for the duration and region axes only, not {axis!r}"
    )


def _phase2_build(
    hypothesis: Hypothesis,
    snapshot: Snapshot | None,
    params: Params,
    inputs: Any,
    modules: dict[str, Any] | None,
    signal_inputs: SignalInputs | None,
) -> _Phase2Build:
    spec = resolve_signal_module(hypothesis, modules)
    if hypothesis.is_measurement:
        raise OptimiserMissing(
            f"{hypothesis.id} is a measurement hypothesis: it produces no portfolio (decisions/0016)"
        )
    if hypothesis.expected_expression == "both":
        raise ValueError(BOTH_MESSAGE)
    if hypothesis.direction not in DIRECTION_SIGN:
        raise ValueError(
            f"{hypothesis.id}: direction must be one of {tuple(DIRECTION_SIGN)}, "
            f"got {hypothesis.direction!r}"
        )
    # after every refusal above, so a blocked hypothesis never pays for (or reads) the build
    inputs = resolve_phase2_inputs(inputs, params)

    # lazy: characteristics.exposures imports this module
    from signal_lab.harness.phase2_inputs import clear_usage, phase2_run_setup
    from signal_lab.portfolio.phase2 import Phase2Rule

    setup = phase2_run_setup(params, universe=inputs.universe, rowed=inputs.rowed)
    universe = inputs.universe
    dates = pd.DatetimeIndex(universe.dates)
    enforce_holdout(dates, params, "signal module dates")
    # decisions/0077, delegated ruling of 2026-12-19 (HANDOFF task 119): built from params when
    # none are handed, only the fields the module reads; handed ones checked, never rebuilt
    from signal_lab.harness.signal_inputs import resolve_signal_inputs

    handed = resolve_signal_inputs(hypothesis.signal, signal_inputs, params, universe, dates)
    signal = spec.build(hypothesis, handed, dates)
    if not isinstance(signal, SignalScores) or not isinstance(signal.scores, pd.DataFrame):
        raise ValueError(f"the module for {hypothesis.signal!r} must return SignalScores")
    enforce_holdout(signal.scores.index, params, f"signal module {hypothesis.signal!r} scores")
    # the direction, once (decisions/0077 Q1): a view always points where the hypothesis predicts
    scores = signal.scores * DIRECTION_SIGN[hypothesis.direction]
    sigma = _sigma_for(hypothesis, inputs, scores)

    presence = None
    if hypothesis.scope:
        holdable = list(universe.holdable)
        presence = pd.DataFrame(
            {
                h: [h in inputs.rowed.get(pd.Timestamp(d), frozenset()) for d in scores.index]
                for h in holdable
            },
            index=scores.index,
        )

    clear_usage(inputs.exposures)
    rule = Phase2Rule(
        setup.universe,
        setup.costs,
        params,
        setup.solver,
        scores=scores,
        sigma=sigma,
        exposures=inputs.exposures,
        axis=hypothesis.target_axis,
        expression=hypothesis.expected_expression,
        horizon=hypothesis.horizon_range(),
        group_by=hypothesis.group_by,
        scope=hypothesis.scope,
        presence=presence,
        hypothesis_id=hypothesis.id,
        shadow_form=setup.shadow_form,
        vol_halflife=setup.vol_halflife,
        vol_overlay=setup.vol_overlay,
        shadow_coeff=setup.shadow_coeff,
        per_rebalance_cap=setup.per_rebalance_cap,
        turnover_cap=setup.turnover_cap,
        amortise_costs=setup.amortise_costs,
        free_first_book=setup.free_first_book,
    )
    return _Phase2Build(rule=rule, setup=setup, signal=signal, scores=scores, inputs=inputs)


def build_weight_rule(
    hypothesis: Hypothesis,
    snapshot: Snapshot | None,
    params: Params,
    inputs: Any = None,
    modules: dict[str, Any] | None = None,
    signal_inputs: SignalInputs | None = None,
):
    """
    Signal -> views in exposure space -> long-only weights (decisions/0077 Q1 and Q2).

    Resolves the module (from `modules` when given), refuses `both`, calls the module on the
    universe's rebalance dates, refuses a returned date on or after HOLDOUT_START, applies the
    direction sign once, reindexes `sigma` to the scores' columns and returns a `Phase2Rule` on
    the decisions/0070 defaults, built with `phase2_run_setup`'s universe, costs and settings.
    `inputs` is the run's `Phase2Inputs`: built from params when `None`, else checked
    (`resolve_phase2_inputs`). `signal_inputs` is the module's `SignalInputs`: built from params
    when `None`, only the fields the module reads, else checked
    (`harness.signal_inputs.resolve_signal_inputs`, HANDOFF task 119).
    """
    return _phase2_build(hypothesis, snapshot, params, inputs, modules, signal_inputs).rule


def _observations(rule_usage: pd.DataFrame) -> pd.DataFrame:
    """The score observations the rule read, knowledge date = score date (`audit.pilot`'s)."""
    scores = rule_usage[rule_usage["parameter"].astype(str).str.startswith("zscore")]
    return pd.DataFrame(
        {
            "series_id": scores["instrument"].astype(str).to_numpy(),
            "period_end": scores["fitted_through"].to_numpy(),
            "knowledge_date": scores["fitted_through"].to_numpy(),
            "used_on_date": scores["used_on_date"].to_numpy(),
        }
    )


def _flatten_notes(notes: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """`SignalScores.notes` as `key -> count`, a nested dict's keys joined with `.`."""
    flat: dict[str, Any] = {}
    for key, value in notes.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            flat.update(_flatten_notes(value, f"{name}."))
            continue
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            raise ValueError(
                f"SignalScores.notes holds counts only (signals/__init__.py); {name!r} is "
                f"{type(value).__name__}"
            )
        flat[name] = value
    return flat


def notes_frame(notes: dict[str, Any]) -> pd.DataFrame:
    """
    The module's `notes` as an artifact (decisions/proposed/0083 (d) 3, delegated ruling of
    2026-12-22, HANDOFF task 126): one column, `count`, indexed by the flattened key. Counts only;
    no metric is made from it.
    """
    flat = _flatten_notes(notes or {})
    counts = pd.Series(
        list(flat.values()),
        index=pd.Index(list(flat), name="key", dtype=object),
        dtype=None if flat else "int64",
        name="count",
    )
    return counts.to_frame()


def _concat(frames: list[pd.DataFrame]) -> pd.DataFrame:
    kept = [f for f in frames if f is not None and len(f)]
    if not kept:
        return frames[0].iloc[0:0].copy()
    return pd.concat(kept, ignore_index=True)


def run_experiment(
    hypothesis: Hypothesis,
    snapshot: Snapshot,
    panel: ReturnPanel | None,
    benchmark: pd.Series | None,
    params: Params | None = None,
    seed: int = 0,
    *,
    inputs: Any = None,
    modules: dict[str, Any] | None = None,
    signal_inputs: SignalInputs | None = None,
    run_id: str | None = None,
) -> ExperimentResult:
    """
    Run one pre-registered hypothesis. The only sanctioned entry point.

    Raises an `ExperimentBlocked` subclass while any link is missing, and the
    caller records `exc.status` so the digest names the actual obstacle.

    `inputs=None` builds the run's `Phase2Inputs` from params; handed inputs must match that
    build's `snapshot_id` and params hash (`resolve_phase2_inputs`, HANDOFF task 111).
    `signal_inputs=None` builds the module's `SignalInputs` from params, only the fields it reads;
    handed ones must match that build's sources and params hash, else `SignalInputsMismatch`
    (`harness.signal_inputs`, HANDOFF task 119). A phase-2 hypothesis (decisions/0077 Q2 and Q3) runs on the universe of `inputs`: the engine
    on `universe.engine_panel()` clipped to the last score date, `universe.benchmark_weekly` as
    the benchmark, the `ExposureMap` as the exposure rule, and the rebalance day and cash
    instrument as `audit.pilot.run_pilot_cell` passes them. A caller `panel` is kept for the
    cycle's signature and refused when its `snapshot_id` is not the universe's; `benchmark` is
    not read. The run context carries the rule's, the exposure map's and the module's usage rows;
    the artifacts and metrics carry the reports of decisions/0059 E.
    """
    params = params or get_params()
    built = _phase2_build(hypothesis, snapshot, params, inputs, modules, signal_inputs)
    from signal_lab.harness.phase2_inputs import clear_usage, clip_panel, factor_covariance

    inputs = built.inputs
    universe = inputs.universe
    engine_panel = universe.engine_panel()
    if panel is not None and panel.snapshot_id != engine_panel.snapshot_id:
        raise ValueError(
            f"the caller's panel is snapshot {panel.snapshot_id!r}, the run's universe is "
            f"{engine_panel.snapshot_id!r}: a phase-2 run uses the universe's panel only"
        )
    rule, setup = built.rule, built.setup
    run_panel = clip_panel(engine_panel, pd.Timestamp(built.scores.index[-1]))
    path = run_walk_forward(
        run_panel,
        rule,
        setup.benchmark,
        inputs.exposures,
        cost_model=setup.costs,
        params=params,
        rebalance_day=setup.rebalance_day,
        cash_instrument=setup.cash_instrument,
    )
    if len(universe.cash) > 1:
        path.cash_weights = path.weights.reindex(columns=universe.cash).fillna(0.0).sum(axis=1)

    result = _package(path, run_panel, params, run_id=run_id or f"R-{hypothesis.id}", seed=seed)

    # decisions/0077 Q3: the usage rows the vetoes read
    rule_usage = rule.parameter_usage()
    solved = set(rule.books)
    loadings = clear_usage(inputs.exposures)
    loadings = loadings[pd.to_datetime(loadings["used_on_date"]).isin(solved)]
    result.run_context.parameter_usage = _concat(
        [rule_usage, loadings, built.signal.parameter_usage]
    )
    result.run_context.observation_usage = _concat(
        [_observations(rule_usage), built.signal.observation_usage]
    )

    # decisions/0077 Q3: the reports of decisions/0059 E, frames as artifacts, scalars as metrics
    reports = rule.reports(lambda d: factor_covariance(inputs, d, params))
    tv = reports["tracking_variance"]
    result.artifacts["active_exposure"] = reports["active_exposure"]
    result.artifacts["tracking_variance"] = tv
    by_view = reports.get("transfer_by_view")
    if by_view is None:
        # a cross-sectional rule has one transfer across its views (portfolio.reports)
        by_view = pd.Series({"cross_section": reports["transfer"]}, dtype=float)
    result.artifacts["transfer_by_view"] = by_view.rename("transfer").to_frame()
    result.metrics["transfer"] = float(reports["transfer"])
    result.metrics["equity_tracking_variance_share"] = (
        float(tv["equity"].mean()) if "equity" in tv.columns else float("nan")
    )
    # decisions/proposed/0083 (d) 3: why a signal was thin, kept as counts, not as a metric
    result.artifacts["notes"] = notes_frame(built.signal.notes)
    return result


def attach_parameter_usage(result: ExperimentResult, exposure_rule) -> ExperimentResult:
    """
    Hand the exposure rule's usage log to the run context. The lookahead veto's second half
    (decisions/0055) reads what the loadings were fitted on. A constant matrix keeps no log and
    leaves `parameter_usage` unset, so `lookahead` fails on a missing input as it did.
    """
    usage = getattr(exposure_rule, "usage", None)
    if callable(usage):
        result.run_context.parameter_usage = usage()
    return result


def validate_pipeline(
    panel: ReturnPanel,
    run_id: str,
    params: Params | None = None,
    target_ir: float = 0.5,
    target_te: float = 0.04,
    seed: int = 777,
) -> ExperimentResult:
    """
    Drive the built half of the chain end to end on a planted synthetic path.

    Proves the plumbing -- engine, costs, veto inputs, metrics, artifacts --
    without a signal module or an optimiser. Tagged `validation` so it can never
    reach the leaderboard: it is a statement about the harness, not about
    markets, and the planted IR was put there on purpose.
    """
    from signal_lab.loaders.synthetic import plant_weight_path

    params = params or get_params()
    weight_rule, benchmark, truth = plant_weight_path(
        panel, target_ir=target_ir, target_te=target_te, seed=seed
    )
    ids = weight_rule(panel.returns.index[0], panel).index
    exposures = constant_exposures(pd.DataFrame(0.0, index=ids, columns=["f0"]))

    path = run_walk_forward(
        panel, weight_rule, benchmark, exposures, cost_model=CostModel(params), params=params
    )
    result = _package(path, panel, params, run_id=run_id, seed=seed, status="validation")
    result.metrics["planted_ir"] = truth.target_ir
    result.metrics["planted_max_drawdown"] = truth.target_max_drawdown * 100
    result.metrics["ir_recovery_error"] = abs(path.information_ratio() - truth.target_ir)
    return result


def _package(
    path: PortfolioPath,
    panel: ReturnPanel,
    params: Params,
    run_id: str,
    seed: int,
    status: str = "completed",
) -> ExperimentResult:
    """Turn a completed path into veto inputs, metrics and artifacts."""
    ctx = to_run_context(path, run_id, panel)
    ctx.seed = seed

    summary = path.summary()
    metrics = {k: float(v) for k, v in summary.items() if pd.notna(v)}

    artifacts = {
        "weights": path.weights,
        "active_returns": path.active_returns.to_frame("active_return"),
        "net_returns": path.net_returns.to_frame("net_return"),
        "turnover": pd.DataFrame(
            {"traded_notional": path.turnover, "one_way": path.turnover_one_way}
        ),
        "cost_drag": path.cost_drag.to_frame("cost_drag"),
        "exposures": path.exposures,
        "active_drawdown": path.active_drawdown().to_frame("active_drawdown"),
    }
    te = path.tracking_error().dropna()
    if not te.empty:
        artifacts["tracking_error"] = te.to_frame("trailing_3y_te")

    return ExperimentResult(
        run_context=ctx, path=path, metrics=metrics, artifacts=artifacts, status=status
    )
