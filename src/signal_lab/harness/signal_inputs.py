"""
A registered run's `SignalInputs`, built from params when the caller gives none (decisions/0077,
delegated ruling of 2026-12-19; HANDOFF task 119), as `harness.phase2_inputs` builds the run's
`Phase2Inputs` (the ruling of 2026-12-04 (b), HANDOFF task 111).

* **Lazy, by the module's own reads.** `MODULE_READS` names, per registered `signal`, the fields of
  `SignalInputs` its module reads (`trend`: `prices`; `growth`: `macro`). Only those are built. A
  signal it does not name (the planted modules of the tests and of `scripts/m7_gate.py`, handed
  through `modules=`) is built nothing and no loader is called; it gets `params` alone, as before.
  A test pins that every `REGISTRY` entry is named here.
* **`macro`**: `JPMaQSLoader(params).load_macro_with_counts()`, the call `load_macro()` wraps and
  the one task 112's `scripts/m7_data_check.py` made: the newest raw pull, grade 3 excluded by the
  loader, its sha256 checked against the pull's manifest, its knowledge dates refused on or after
  HOLDOUT_START by the loader (and again here).
* **`prices`**: the weekly total-return levels on the run's rebalance dates, from the daily levels
  of the universe the run's `Phase2Inputs` hold (`universe.panel.levels`, Bloomberg, development
  window), read as task 112 read them: at each rebalance date `t`, a series' last daily level on
  or before `t` if it is at most `trend.MAX_LEVEL_AGE` (6 days) old, else NaN. A level is never
  carried further than that (no forward fill, SUBSTRATE section 2). Dates by tickers, every
  column of the panel.
* **`fred`**: None. No module reads it.

**The identity of built inputs.** `BuiltSignalInputs` records, per field built, a source id, plus
the params hash:
* `macro`: `jpmaqs:<snapshot label>:<pull id>:<sha256 of the raw pull file>`. This is a content
  hash, so a new pull (for example the owner's request of `decisions/proposed/0081`) changes it.
* `prices`: `<panel snapshot_id>:sha256:<hash of the weekly levels frame>`, a content hash of
  what is handed, taken when it is built.

Handed inputs are accepted only if their params hash and the source id of every field the module
reads equal what this module would give (`check_handed_signal_inputs`). Otherwise the run raises
`SignalInputsMismatch`, a `ValueError` and not an `ExperimentBlocked`, so no `blocked:` status is
added. Limits: the check compares the ids the handed object declares and does not re-hash its
frames, so an object altered after it was built passes. The macro id is read from the pull's
manifest without loading the pull, so it covers the raw file and not the loader's code; the
params hash covers the grade rule.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from signal_lab.loaders.holdout import enforce_holdout
from signal_lab.params import Params
from signal_lab.signals import SignalInputs, growth, trend

# which fields of `SignalInputs` each registered module reads (trend.py l. 69-74, growth.py l. 93-95)
MODULE_READS: dict[str, tuple[str, ...]] = {
    trend.SIGNAL: ("prices",),
    growth.SIGNAL: ("macro",),
}
FIELDS = ("macro", "prices", "fred")
# `JPMaQSLoader.load_macro`'s default label (a test pins it)
MACRO_SNAPSHOT_ID = "jpmaqs-v1"
# the age past which a level is not `t`'s close: the trend module's own rule (task 112 read it so)
MAX_LEVEL_AGE = trend.MAX_LEVEL_AGE


class SignalInputsMismatch(ValueError):
    """Handed `SignalInputs` that are not what `run_experiment` would build for this run."""


@dataclass
class BuiltSignalInputs(SignalInputs):
    """`SignalInputs` with what they were built from (HANDOFF task 119)."""

    sources: dict[str, str] = field(default_factory=dict)
    params_hash: str | None = None


def fields_read(signal: str) -> tuple[str, ...]:
    """The fields the module of `signal` reads; () for a signal `MODULE_READS` does not name."""
    return MODULE_READS.get(signal, ())


# --- the readers (tests monkeypatch these; none is reached for a module that reads nothing) -------


def _macro_id(pull_id: Any, sha256: Any) -> str:
    return f"jpmaqs:{MACRO_SNAPSHOT_ID}:{pull_id}:{sha256}"


def load_macro(params: Params) -> tuple[Any, str]:
    """The macro panel and its source id, as task 112 loaded it (the newest pull)."""
    from signal_lab.loaders.jpmaqs import JPMaQSLoader

    panel, counts = JPMaQSLoader(params).load_macro_with_counts(MACRO_SNAPSHOT_ID)
    return panel, _macro_id(counts.get("pull_id"), counts.get("raw_sha256"))


def macro_identity(params: Params) -> str:
    """The source id `load_macro` would give, read from the newest pull's manifest only."""
    from signal_lab.loaders.jpmaqs import PULL_MANIFEST_NAME, JPMaQSLoader, find_pull

    pull_dir = find_pull(JPMaQSLoader(params).raw_root)
    manifest = json.loads((pull_dir / PULL_MANIFEST_NAME).read_text(encoding="utf-8"))
    return _macro_id(pull_dir.name, manifest.get("sha256"))


def universe_levels(universe: Any) -> tuple[pd.DataFrame, str]:
    """The daily levels of the run's universe and their snapshot label."""
    return universe.panel.levels, str(universe.panel.snapshot_id)


# --- the build ----------------------------------------------------------------------------------


def weekly_levels(daily: pd.DataFrame, dates: pd.DatetimeIndex) -> pd.DataFrame:
    """Per column, the last level on or before each date if at most `MAX_LEVEL_AGE` old, else NaN."""
    dates = pd.DatetimeIndex(dates)
    out = {}
    for col in daily.columns:
        s = daily[col].dropna().sort_index()
        values = np.full(len(dates), np.nan)
        if len(s):
            idx = pd.DatetimeIndex(s.index)
            pos = idx.searchsorted(dates, side="right") - 1
            ok = pos >= 0
            safe = np.where(ok, pos, 0)
            ok &= np.asarray((dates - idx[safe]) <= MAX_LEVEL_AGE, dtype=bool)
            values = np.where(ok, s.to_numpy(dtype=float)[safe], np.nan)
        out[col] = values
    return pd.DataFrame(out, index=dates, columns=list(daily.columns), dtype=float)


def frame_sha256(frame: pd.DataFrame) -> str:
    """A content hash of a dates-by-columns float frame (columns, index, values; NaN as NaN)."""
    h = hashlib.sha256()
    h.update(",".join(map(str, frame.columns)).encode())
    h.update(np.ascontiguousarray(pd.DatetimeIndex(frame.index).asi8).tobytes())
    h.update(np.ascontiguousarray(frame.to_numpy(dtype=float)).tobytes())
    return h.hexdigest()


def build_prices(
    universe: Any, dates: pd.DatetimeIndex, params: Params
) -> tuple[pd.DataFrame, str]:
    daily, label = universe_levels(universe)
    dates = pd.DatetimeIndex(dates)
    enforce_holdout(dates, params, "signal inputs: price dates")
    daily = daily.loc[daily.index <= dates.max()] if len(dates) else daily.iloc[0:0]
    prices = weekly_levels(daily, dates)
    enforce_holdout(prices.index, params, "signal inputs: weekly levels")
    return prices, f"{label}:sha256:{frame_sha256(prices)}"


def build_signal_inputs(
    signal: str, params: Params, universe: Any, dates: pd.DatetimeIndex
) -> BuiltSignalInputs:
    """`SignalInputs` for one run of `signal`: only the fields its module reads."""
    reads = fields_read(signal)
    built = BuiltSignalInputs(params=params, params_hash=str(params.params_hash))
    if "macro" in reads:
        macro, source = load_macro(params)
        enforce_holdout(macro.frame["knowledge_date"], params, "signal inputs: macro knowledge")
        built.macro = macro
        built.sources["macro"] = source
    if "prices" in reads:
        built.prices, built.sources["prices"] = build_prices(universe, dates, params)
    return built


def expected_sources(
    signal: str, params: Params, universe: Any, dates: pd.DatetimeIndex
) -> dict[str, str]:
    """The source ids `build_signal_inputs` would record, without loading the macro panel."""
    reads = fields_read(signal)
    out: dict[str, str] = {}
    if "macro" in reads:
        out["macro"] = macro_identity(params)
    if "prices" in reads:
        out["prices"] = build_prices(universe, dates, params)[1]
    return out


def check_handed_signal_inputs(
    handed: Any, signal: str, params: Params, universe: Any, dates: pd.DatetimeIndex
) -> None:
    """Refuse handed inputs whose params hash, or the source of a field the module reads, differs."""
    want_hash = str(params.params_hash)
    got_hash = getattr(handed, "params_hash", None)
    if got_hash != want_hash:
        raise SignalInputsMismatch(
            "the handed signal inputs do not match what run_experiment would build: params hash "
            f"{str(got_hash)[:16]!r} (want {want_hash[:16]!r})"
        )
    reads = fields_read(signal)
    if not reads:
        return
    got = getattr(handed, "sources", None) or {}
    want = expected_sources(signal, params, universe, dates)
    for name in reads:
        if getattr(handed, name, None) is None or got.get(name) != want[name]:
            raise SignalInputsMismatch(
                "the handed signal inputs do not match what run_experiment would build: "
                f"{name} source {got.get(name)!r} (want {want[name]!r})"
            )


def resolve_signal_inputs(
    signal: str,
    handed: SignalInputs | None,
    params: Params,
    universe: Any,
    dates: pd.DatetimeIndex,
) -> SignalInputs:
    """Built from params when none are handed; handed ones checked, never rebuilt."""
    if handed is None:
        return build_signal_inputs(signal, params, universe, dates)
    check_handed_signal_inputs(handed, signal, params, universe, dates)
    return handed
