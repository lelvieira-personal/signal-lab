"""
The run inputs of a phase-2 run, moved out of the planted-signal pilot (`audit/pilot.py`) so a
registered run uses the universe, costs and inputs the pilot accepted (decisions/0077 Q2,
HANDOFF task 107). The move changes no behaviour: `audit.pilot` imports every name below and the
four reference cells of `A-20261120-171852` reproduce through it (`scripts/m7_gate.py`).

* **`RowedUniverse`**: the audit universe with decisions/0059 C's holdable set, an instrument is
  holdable at `t` only if it has a row in `ExposureMap.at(t)`.
* **`build_inputs`** (`Phase2Inputs`): once per universe, the rowed sets, the scalar overlay of
  decisions/0042, the duration factor (minus the weekly change in the 10y real yield) and the
  view regions' relative factors (`alpha.relative_factor`: the equal-weighted `region_view`
  members with a row at `t`, less `NDUEACWF`), and their `sigma` times the overlay.
* **`factor_covariance`**: the six factors' trailing covariance, `ddof=0`, times the overlay
  squared, which the tracking-variance report reads.
* **`phase2_run_setup`**: the universe (`bloomberg_universe` in a `RowedUniverse`), the cost model
  (`audit_cost_model`, multiplier 1) and the settings `run_pilot_cell` resolves for a default cell:
  the shadow form and coefficient, the overlay, the per-session cap, the rebalance day, the cash
  instrument and the solver, on the decisions/0070 defaults.
* **`clip_panel`**: the engine's panel to the last score date (HANDOFF task 109: what
  `harness.experiment.run_experiment` runs a phase-2 hypothesis on).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from signal_lab.audit.ladder import (
    AuditCell,
    AuditUniverse,
    audit_cost_model,
    resolve_shadow_form,
    resolve_vol_overlay,
)
from signal_lab.characteristics.exposures import VIEW_REGIONS, ExposureMatrixMissing
from signal_lab.harness.costs import CostModel
from signal_lab.loaders.base import ReturnPanel
from signal_lab.params import Params
from signal_lab.portfolio import alpha as alpha_mod
from signal_lab.portfolio.covariance import ledoit_wolf, volatility_scalar

BENCHMARK_EQUITY = "NDUEACWF"
# The cell the settings are resolved for. `resolve_vol_overlay` and `resolve_shadow_form` read
# neither its IC, its horizon nor its seed; 13 is the pilot's horizon (`audit.pilot.PILOT_HORIZON`).
SETTINGS_HORIZON = 13


class RowedUniverse:
    """
    The audit universe with decisions/0059 C's holdable set: `holdable` is the audit's, less the
    instruments with no exposure row at the date of the last `covariance` call (the rebalance
    step always asks for the covariance before it reads `holdable`). Everything else, the
    covariance cache included, is the wrapped universe's.
    """

    def __init__(self, universe: AuditUniverse, rowed: dict[pd.Timestamp, frozenset[str]]):
        self._u = universe
        self._rowed = rowed
        self._date: pd.Timestamp | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self._u, name)

    def covariance(self, date, vol_halflife=None, vol_overlay="per_series"):
        self._date = pd.Timestamp(date)
        return self._u.covariance(date, vol_halflife, vol_overlay)

    @property
    def holdable(self) -> list[str]:
        if self._date is None:
            return list(self._u.holdable)
        rows = self._rowed.get(self._date, frozenset())
        return [h for h in self._u.holdable if h in rows]


@dataclass
class Phase2Inputs:
    """Everything a phase-2 run needs that does not depend on the run."""

    universe: AuditUniverse
    exposures: Any
    factors: pd.DataFrame  # the six weekly factors, the store's factor set, full history
    overlay: pd.Series  # the scalar overlay by universe date (NaN before a full window)
    rowed: dict[pd.Timestamp, frozenset[str]]
    duration_factor: pd.DataFrame  # one column, "duration"
    region_factor: pd.DataFrame  # one column per view region
    duration_sigma: pd.Series
    region_sigma: pd.DataFrame
    notes: dict[str, Any] = field(default_factory=dict)
    # what the inputs were built from (HANDOFF task 111, decisions/0077 addendum of 2026-12-04):
    # `run_experiment` refuses handed inputs unless both equal what it would build itself
    snapshot_id: str | None = None
    params_hash: str | None = None


def clear_usage(exposures: Any) -> pd.DataFrame:
    """The exposure map's usage log so far, then emptied so one run's rows stay one run's."""
    usage = exposures.usage()
    log = getattr(exposures, "_usage", None)
    if isinstance(log, list):
        log.clear()
    return usage


def overlay_scalars(universe: AuditUniverse, params: Params) -> pd.Series:
    """
    The scalar overlay `s(t)` the solver's covariance carries at each universe date
    (`trailing_covariance`'s `scalar` branch: the window, the live-at-start and 90% rules, the
    Ledoit-Wolf matrix, `volatility_scalar`), NaN where the window is short. Refused unless
    params' overlay is the scalar form (decisions/0042).
    """
    halflife, form = resolve_vol_overlay(AuditCell(0.0, SETTINGS_HORIZON, 0), params)
    if halflife is None or form != "scalar":
        raise ValueError(f"the pilot expects the scalar overlay of decisions/0042, got {form!r}")
    weekly = universe.weekly[universe.holdable]
    out = pd.Series(np.nan, index=weekly.index, dtype=float)
    for i, date in enumerate(weekly.index):
        if i + 1 < universe.window:
            continue
        history = weekly.iloc[i + 1 - universe.window : i + 1]
        present = history.notna()
        keep = history.columns[present.iloc[0] & (present.mean(axis=0) >= 0.9)]
        if len(keep) == 0:
            continue
        block = history[keep].fillna(0.0)
        out[date] = volatility_scalar(ledoit_wolf(block), block, halflife)
    return out


def rowed_sets(
    universe: AuditUniverse, exposures: Any
) -> tuple[dict[pd.Timestamp, frozenset[str]], dict[pd.Timestamp, pd.DataFrame]]:
    """
    Per universe date, the instruments with a row in `exposures.at(t)` (empty where the map has
    no week) and the region cells of that date; the map's usage log is emptied after.
    """
    rowed: dict[pd.Timestamp, frozenset[str]] = {}
    cells: dict[pd.Timestamp, pd.DataFrame] = {}
    for date in universe.weekly.index:
        try:
            region_cells = exposures.axis("region", date)
        except ExposureMatrixMissing:
            rowed[pd.Timestamp(date)] = frozenset()
            continue
        rowed[pd.Timestamp(date)] = frozenset(map(str, exposures.at(date).index))
        cells[pd.Timestamp(date)] = region_cells
    clear_usage(exposures)
    return rowed, cells


def build_inputs(
    universe: AuditUniverse,
    exposures: Any,
    factors: pd.DataFrame,
    params: Params,
    benchmark_equity: str = BENCHMARK_EQUITY,
    overlay: pd.Series | None = None,
) -> Phase2Inputs:
    """The truths' factors, their `sigma`, the overlay and the rowed sets, once per universe."""
    dates = universe.weekly.index
    rowed, cells = rowed_sets(universe, exposures)

    if benchmark_equity not in universe.weekly.columns:
        raise ValueError(f"the universe's weekly frame has no {benchmark_equity!r} column")
    members = {r: set() for r in VIEW_REGIONS}
    for frame in cells.values():
        for region in VIEW_REGIONS:
            if region in frame.columns:
                members[region] |= set(frame.index[frame[region] > 0].astype(str))
    every = sorted(set().union(*members.values()) & set(universe.weekly.columns))
    presence = pd.DataFrame(
        {s: [s in rowed.get(pd.Timestamp(d), frozenset()) for d in dates] for s in every},
        index=dates,
    )
    masked = universe.weekly[every].where(presence) if every else pd.DataFrame(index=dates)
    masked = masked.join(universe.weekly[[benchmark_equity]])
    region_factor = pd.DataFrame(
        {
            r: alpha_mod.relative_factor(masked, sorted(members[r] & set(every)), benchmark_equity)
            for r in VIEW_REGIONS
            if members[r] & set(every)
        },
        index=dates,
    )

    if overlay is None:
        overlay = overlay_scalars(universe, params)
    overlay = overlay.reindex(dates)
    duration = (-factors["real_yield"]).rename("duration")
    duration_factor = duration.reindex(dates).to_frame()
    unscaled = alpha_mod.factor_sigma(factors, "duration", params).reindex(dates)
    duration_sigma = (unscaled * overlay).rename("duration")
    region_sigma = pd.DataFrame(
        {r: alpha_mod.relative_sigma(region_factor[r], params) * overlay for r in region_factor},
        index=dates,
    )
    notes = {
        "dates": len(dates),
        "dates_without_duration_factor": int(duration_factor["duration"].isna().sum()),
        "region_members": {r: len(members[r] & set(every)) for r in VIEW_REGIONS},
        "dates_without_rows": int(sum(1 for d in dates if not rowed[pd.Timestamp(d)])),
    }
    return Phase2Inputs(
        universe=universe,
        exposures=exposures,
        factors=factors,
        overlay=overlay,
        rowed=rowed,
        duration_factor=duration_factor,
        region_factor=region_factor,
        duration_sigma=duration_sigma,
        region_sigma=region_sigma,
        notes=notes,
        snapshot_id=str(universe.panel.snapshot_id),
        params_hash=str(params.params_hash),
    )


# --- a registered run builds its own inputs (HANDOFF task 111, decisions/0077 addendum of
# 2026-12-04) ------------------------------------------------------------------------------------

# The snapshot a phase-2 run's universe is built from: `bloomberg_universe` calls
# `BloombergLoader.load_returns()` with its default id (a label, not a content hash). A test pins
# this constant to that default.
PHASE2_SNAPSHOT_ID = "bloomberg-v1"


def expected_identity(params: Params) -> tuple[str, str]:
    """The `(snapshot_id, params_hash)` that `build_phase2_inputs(params)` would carry, read
    without building them."""
    return PHASE2_SNAPSHOT_ID, str(params.params_hash)


def build_phase2_inputs(params: Params) -> Phase2Inputs:
    """
    A phase-2 run's inputs from params, as `scripts/m7_gate.py` built them for task 109's gate:
    `bloomberg_universe`, the `ExposureMap` of the store `params/` names, and the six weekly
    factors of `harness.factor_inputs.load_inputs` on that store's factor set and estimation
    start (its manifest), then `build_inputs`.
    """
    from signal_lab.audit.universe import bloomberg_universe
    from signal_lab.characteristics.exposures import ExposureMap
    from signal_lab.harness.factor_inputs import load_inputs

    universe = bloomberg_universe(params)
    exposures = ExposureMap.from_params(params)
    manifest = exposures.store.manifest
    factor_set = str(manifest.get("factor_set", "huber6"))
    estimation_start = str(manifest.get("estimation_start", "dev_start"))
    _, _, ff, _, _ = load_inputs(params, factor_set, estimation_start)
    inputs = build_inputs(universe, exposures, ff.frame, params)
    if (inputs.snapshot_id, inputs.params_hash) != expected_identity(params):
        raise ValueError(
            f"the built inputs are ({inputs.snapshot_id!r}, {inputs.params_hash!r}); "
            f"expected_identity says {expected_identity(params)!r}"
        )
    return inputs


def check_handed_inputs(inputs: Phase2Inputs, params: Params) -> None:
    """Refuse handed inputs whose snapshot or params hash is not what the run would build."""
    want_snapshot, want_hash = expected_identity(params)
    got_snapshot = getattr(inputs, "snapshot_id", None)
    got_hash = getattr(inputs, "params_hash", None)
    if got_snapshot != want_snapshot or got_hash != want_hash:
        raise ValueError(
            "the handed phase-2 inputs do not match what run_experiment would build: snapshot "
            f"{got_snapshot!r} (want {want_snapshot!r}), params hash "
            f"{str(got_hash)[:16]!r} (want {want_hash[:16]!r})"
        )


def factor_covariance(inputs: Phase2Inputs, date: pd.Timestamp, params: Params) -> pd.DataFrame:
    """The six factors' trailing covariance at `date`, ddof=0, times the overlay squared."""
    window = int(params.require("audit.covariance.window_periods"))
    history = inputs.factors.loc[inputs.factors.index <= pd.Timestamp(date)].tail(window).dropna()
    if len(history) < 2:
        raise ValueError(f"no factor history at {pd.Timestamp(date).date()}")
    x = history.to_numpy(float)
    x = x - x.mean(axis=0)
    cov = pd.DataFrame(x.T @ x / len(x), index=history.columns, columns=history.columns)
    s = float(inputs.overlay.get(pd.Timestamp(date), np.nan))
    return cov * (s * s if np.isfinite(s) else 1.0)


def clip_panel(panel: ReturnPanel, last: pd.Timestamp) -> ReturnPanel:
    """The panel to `last` inclusive (`audit.pilot._clip_panel`: the rule refuses a date with no
    score, so the engine's panel ends at the last score date)."""
    return ReturnPanel(
        levels=panel.levels.loc[panel.levels.index <= last],
        returns=panel.returns.loc[panel.returns.index <= last],
        meta=panel.meta,
        splices=panel.splices,
        snapshot_id=panel.snapshot_id,
        source=panel.source,
    )


@dataclass(frozen=True)
class Phase2RunSetup:
    """What a phase-2 run is built with, resolved from params as for a default pilot cell."""

    universe: RowedUniverse
    costs: CostModel
    benchmark: pd.Series
    solver: str
    shadow_form: str
    shadow_coeff: float
    vol_halflife: float | None
    vol_overlay: str
    per_rebalance_cap: float | None
    rebalance_day: str
    cash_instrument: str | None
    turnover_cap: float | None = None
    # decisions/0070: the solve sees the half-spread over the view's horizon and the run starts
    # from the no-view book
    amortise_costs: bool = True
    free_first_book: bool = False


def phase2_run_setup(
    params: Params,
    universe: AuditUniverse | None = None,
    exposures: Any = None,
    rowed: dict[pd.Timestamp, frozenset[str]] | None = None,
) -> Phase2RunSetup:
    """
    The universe, the cost model and the settings of a phase-2 run, exactly as
    `audit.pilot.run_pilot_cell` resolves them for a default cell (IC_prior x1, no diagnostic
    arm). `universe` defaults to `audit.universe.bloomberg_universe(params)`; the rowed sets to
    those of `exposures`, itself defaulting to the store `params/` names (`ExposureMap`).
    """
    if universe is None:
        from signal_lab.audit.universe import bloomberg_universe

        universe = bloomberg_universe(params)
    if rowed is None:
        if exposures is None:
            from signal_lab.characteristics.exposures import ExposureMap

            exposures = ExposureMap.from_params(params)
        rowed, _ = rowed_sets(universe, exposures)
    default_per = params.get("audit.per_rebalance_cap_default", None)
    default_per = None if default_per is None else float(default_per)
    cell = AuditCell(0.0, SETTINGS_HORIZON, 0, per_rebalance_cap=default_per)
    vol_halflife, vol_overlay = resolve_vol_overlay(cell, params)
    return Phase2RunSetup(
        universe=RowedUniverse(universe, rowed),
        costs=audit_cost_model(universe, params),
        benchmark=universe.benchmark_weekly,
        solver=str(params.get("audit.solver", "auto")),
        shadow_form=resolve_shadow_form(cell, params),
        shadow_coeff=float(params.get("constraints.turnover.penalty.coefficient", 0) or 0),
        vol_halflife=vol_halflife,
        vol_overlay=vol_overlay,
        per_rebalance_cap=default_per,
        rebalance_day=str(params.get("audit.rebalance_day", "FRI")),
        cash_instrument=universe.cash[0] if len(universe.cash) == 1 else None,
    )
