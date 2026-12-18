"""
signals: one module per family (SUBSTRATE section 15), and the contract every module keeps
(decisions/0077 Q1, HANDOFF task 109).

A signal module is a function, one per registered hypothesis `signal` name:

    build(hypothesis, inputs: SignalInputs, dates: pd.DatetimeIndex) -> SignalScores

* **Handed, never loaded.** `SignalInputs` carries what the run already holds: `macro` (the
  `VintagePanel` of the macro snapshot, read only through `as_of` / `usage_log`), `prices` (the
  universe's weekly total-return levels, Bloomberg, development window), `fred` (the FRED frame
  the lab loads) and `params`. A module reads no file and calls no loader or API, so the run's
  snapshot hash covers everything it read (`data.yaml jpmaqs.live_api_during_run: forbidden`).
* **Dated by knowledge.** `dates` are the engine's rebalance dates. The score at `t` uses only
  observations knowable at `t` (`macro.as_of(t)`; a close on or before `t`). No forward fill; a
  component with no knowable value is NaN; a JPMaQS component whose latest knowable
  `period_end` is more than 100 days before `t` is NaN at `t`.
* **Raw, as named.** The module returns the signal as its name says. It does not build `z`,
  demean, winsorise or scale by `sigma` or `IC_prior` (the rule does that, in one place,
  decisions/0059 B), and it does not apply the hypothesis's direction (the wiring does, once).
* **Never the holdout.** The wiring refuses a returned date on or after HOLDOUT_START
  (`loaders.holdout.enforce_holdout`, no bypass).
* **What it read, said.** `observation_usage` lists every observation read
  (`series_id, period_end, knowledge_date, used_on_date`, the columns
  `RunContext.observation_usage` takes); `parameter_usage` lists anything the module fitted, in
  `characteristics.exposures.USAGE_COLUMNS`.

`REGISTRY` maps a hypothesis's `signal` to its `SignalSpec`; `harness.experiment.SIGNAL_MODULES`
is this dict. It holds the trend (H-2026-0009) and growth (H-2026-0001) modules (M7-3, HANDOFF
task 110), built behind `pending_owner` and cleared by HANDOFF task 116 under the owner's ruling
of 2026-12-07 (decisions/0077: items 1 (a), 2 (b) and 4 (a), the forms built). A planted test
module is registered only in tests and in `scripts/m7_gate.py`, through
`build_weight_rule(modules=...)`. A spec with `pending_owner` set is still refused by
`resolve_signal_module`, quoting the text, so a later module can wait on the owner the same way
(decisions/0077, addendum of 2026-12-05). Clearing the lock does not open the search: a module
handed no data raises its `ValueError`, and M8 is the owner's release.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

OBSERVATION_COLUMNS = ("series_id", "period_end", "knowledge_date", "used_on_date")
# characteristics.exposures.USAGE_COLUMNS, restated so this package imports nothing of the
# harness (harness.experiment imports this module)
PARAMETER_COLUMNS = ("instrument", "parameter", "store_week", "fitted_through", "used_on_date")


def empty_observations() -> pd.DataFrame:
    return pd.DataFrame(columns=list(OBSERVATION_COLUMNS))


def empty_parameters() -> pd.DataFrame:
    return pd.DataFrame(columns=list(PARAMETER_COLUMNS))


@dataclass
class SignalInputs:
    """What a module is handed (decisions/0077 Q1): the run's own data, never a loader."""

    params: Any
    macro: Any = None  # VintagePanel; read through `as_of` / `usage_log` only
    prices: pd.DataFrame | None = None  # weekly total-return levels, dates by tickers
    fred: pd.DataFrame | None = None


@dataclass
class SignalScores:
    """What a module returns: raw scores (dates by groups, NaN where none) and what it read."""

    scores: pd.DataFrame
    observation_usage: pd.DataFrame = field(default_factory=empty_observations)
    parameter_usage: pd.DataFrame = field(default_factory=empty_parameters)
    groups: dict[str, str] = field(default_factory=dict)  # column -> the group it is
    notes: dict[str, Any] = field(default_factory=dict)  # counts only


@dataclass(frozen=True)
class SignalSpec:
    """A registered module: the function, the axis's groups, and the owner's open item if any."""

    build: Callable[[Any, SignalInputs, pd.DatetimeIndex], SignalScores]
    groups: tuple[str, ...] = ()
    pending_owner: str | None = None


REGISTRY: dict[str, SignalSpec] = {}


def _register() -> None:
    """The real modules (HANDOFF task 110). Both ruled by the owner on 2026-12-07 (decisions/0077,
    items 1 (a), 2 (b) and 4 (a)), so neither carries `pending_owner` (HANDOFF task 116)."""
    from signal_lab.signals import growth, trend

    REGISTRY[trend.SIGNAL] = SignalSpec(
        build=trend.multi_horizon_price_trend_1_3_12m,
        groups=trend.GROUPS,
        pending_owner=None,
    )
    REGISTRY[growth.SIGNAL] = SignalSpec(
        build=growth.growth_surprise_vs_trend_3m,
        groups=growth.GROUPS,
        pending_owner=None,
    )


_register()
