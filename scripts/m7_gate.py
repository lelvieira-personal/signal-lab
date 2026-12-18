"""
M7's reproduction gate (decisions/0077 Q5): the four cells of the pilot's acceptance run
(`results/audit/A-20261120-171852`, decisions/0074), seed 15, region cross-sectional, IC 0.35 and
IC 0, each with its block-shuffled baseline twin, must reproduce their recorded `net_ir` to 1e-9.

`--part extract` (HANDOFF task 107, M7-1): the four cells through `audit.pilot.run_pilot_cell` on
the run inputs moved into `harness.phase2_inputs`. Planted data only; nothing is written to the
leaderboard store. Writes `results/m7/gate_extract.md` and `.json`: the four values, their gaps,
the seconds, the load before and after, and the settings `phase2_run_setup` resolves.

`--part wiring` (HANDOFF task 109, M7-2): the same four cells through `harness.experiment.
run_experiment`, a planted module (defined here, handed through `modules=`, never in `REGISTRY`)
returning `plant_axis_signal`'s score under a stand-in hypothesis `H-TEST-0000` (region,
cross-sectional, 13 weeks, positive). Writes `results/m7/gate_wiring.md` and `.json`.

`--part wiring --self-built-inputs` (HANDOFF task 111, M7-2b): the same, with `run_experiment`
called with `inputs=None`, so it builds its own `Phase2Inputs` from params
(`harness.phase2_inputs.build_phase2_inputs`). Writes `results/m7/gate_wiring_self_built.md`
and `.json`.

Run through `make m7-gate ARGS="--part extract"` or `ARGS="--part wiring"` (one thread,
decisions/0048 and 0078).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import _bootstrap

THREADS = _bootstrap.require_one_thread()

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from signal_lab.audit import pilot  # noqa: E402
from signal_lab.harness.phase2_inputs import phase2_run_setup  # noqa: E402

OUT_DIR = Path("results/m7")
REFERENCE_RUN = "A-20261120-171852"  # the acceptance run (decisions/0074)
REFERENCE_CSV = Path("results/audit") / REFERENCE_RUN / "cells.csv"
TOL = 1e-9
GATE_SEED = 15
GATE_ICS = (0.35, 0.0)


def gate_cells() -> list[pilot.PilotCell]:
    """The four cells: region cross-sectional, seed 15, IC 0.35 and 0, each with its twin."""
    return [
        pilot.PilotCell(pilot.ACCEPT_EXPRESSION, ic, GATE_SEED, baseline=baseline)
        for ic in GATE_ICS
        for baseline in (False, True)
    ]


def loadavg() -> str:
    try:
        return Path("/proc/loadavg").read_text().strip()
    except OSError:
        return "n/a"


def reference_net_irs(path: Path = REFERENCE_CSV) -> dict[str, float]:
    """The recorded `net_ir` of each gate cell; a key absent or not unique is refused."""
    cells = pd.read_csv(path)
    out: dict[str, float] = {}
    for cell in gate_cells():
        hit = cells.loc[cells["key"] == cell.key(), "net_ir"]
        if len(hit) != 1:
            raise SystemExit(f"m7-gate: {cell.key()} is not exactly once in {path}")
        out[cell.key()] = float(hit.iloc[0])
    return out


def verdict(rows: list[dict[str, Any]], tol: float = TOL) -> bool:
    """Every cell within `tol` of its reference, and lookahead passed on every cell."""
    return all(
        np.isfinite(r["gap"]) and r["gap"] <= tol and bool(r["lookahead_passed"]) for r in rows
    )


def _inputs(params):
    """The inputs as `run_experiment` builds them itself (HANDOFF task 111: the code that was
    here, `bloomberg` universe, the params' store and its factor set, moved into
    `harness.phase2_inputs.build_phase2_inputs`)."""
    from signal_lab.harness.phase2_inputs import build_phase2_inputs

    return build_phase2_inputs(params)


# The modules the owner has ruled, so their `REGISTRY` entries carry no `pending_owner`
# (decisions/0077, owner ruling of 2026-12-07 08:44 ET; HANDOFF task 116). Explicit on purpose.
OWNER_RULED_MODULES = (
    "multi_horizon_price_trend_1_3_12m",  # H-2026-0009, items 1 (a) and 2 (b)
    "growth_surprise_vs_trend_3m",  # H-2026-0001, items 1 (a) and 4 (a)
)


def registry_pending_or_ruled() -> bool:
    """Every `REGISTRY` entry either carries a non-empty `pending_owner` or is on the owner's
    ruled list (decisions/0077, addendum of 2026-12-05 and owner ruling of 2026-12-07; HANDOFF
    task 111 revision note 1 (b), task 116)."""
    from signal_lab.harness.experiment import SIGNAL_MODULES

    def ok(name, spec) -> bool:
        pending = getattr(spec, "pending_owner", None)
        if pending is None:
            return name in OWNER_RULED_MODULES
        return isinstance(pending, str) and bool(pending.strip())

    return all(ok(name, spec) for name, spec in SIGNAL_MODULES.items())


def _setup_summary(setup) -> dict[str, Any]:
    return {
        "universe": type(setup.universe).__name__,
        "costs": type(setup.costs).__name__,
        "spread_multiplier": float(setup.costs.spread_multiplier),
        "solver": setup.solver,
        "shadow_form": setup.shadow_form,
        "shadow_coeff": setup.shadow_coeff,
        "vol_halflife": setup.vol_halflife,
        "vol_overlay": setup.vol_overlay,
        "per_rebalance_cap": setup.per_rebalance_cap,
        "turnover_cap": setup.turnover_cap,
        "rebalance_day": setup.rebalance_day,
        "cash_instrument": setup.cash_instrument,
        "amortise_costs": setup.amortise_costs,
        "free_first_book": setup.free_first_book,
    }


def _markdown(doc: dict[str, Any]) -> str:
    lines = [
        "# M7-1 gate: the extraction (HANDOFF task 107, decisions/0077 Q2 and Q5)",
        "",
        f"The four cells of `{REFERENCE_RUN}` (decisions/0074) through `audit.pilot.run_pilot_cell` "
        "on the run inputs moved into `harness.phase2_inputs`. Planted data only; nothing in the "
        "leaderboard store.",
        "",
        f"**Verdict: {'PASS' if doc['passed'] else 'FAIL'}** (tolerance {doc['tolerance']:g} on "
        "`net_ir`, lookahead on every cell).",
        "",
        "| cell | net_ir | reference | gap | lookahead | seconds |",
        "|---|---|---|---|---|---|",
    ]
    for r in doc["cells"]:
        lines.append(
            f"| `{r['key']}` | {r['net_ir']:.12f} | {r['reference']:.12f} | {r['gap']:.3g} | "
            f"{'passed' if r['lookahead_passed'] else 'FAILED'} | {r['seconds']:.1f} |"
        )
    lines += [
        "",
        f"- Inputs built in {doc['inputs_seconds']:.1f} s; total {doc['total_seconds']:.1f} s.",
        f"- Load before: `{doc['load_before']}`; after: `{doc['load_after']}`.",
        f"- Thread settings: `{doc['threads']}`.",
        f"- `phase2_run_setup` resolves: `{json.dumps(doc['setup'])}`.",
        "",
    ]
    return "\n".join(lines)


def extract(params, out: Path) -> int:
    refs = reference_net_irs()
    from vetoes.rules import veto_lookahead

    started = time.time()
    load_before = loadavg()
    print(f"m7-gate: building the inputs (load {load_before})", flush=True)
    inputs = _inputs(params)
    inputs_seconds = time.time() - started
    setup = phase2_run_setup(params, universe=inputs.universe, rowed=inputs.rowed)
    rows: list[dict[str, Any]] = []
    for cell in gate_cells():
        row, _, _ = pilot.run_pilot_cell(inputs, cell, params, lookahead_veto=veto_lookahead)
        ref = refs[cell.key()]
        gap = abs(float(row["net_ir"]) - ref)
        rows.append(
            {
                "key": cell.key(),
                "net_ir": float(row["net_ir"]),
                "reference": ref,
                "gap": gap,
                "lookahead_passed": bool(row["lookahead_passed"]),
                "lookahead_detail": str(row["lookahead_detail"]),
                "seconds": float(row["seconds"]),
            }
        )
        print(
            f"m7-gate: {cell.key()} net_ir {row['net_ir']:.12f} ref {ref:.12f} gap {gap:.3g} "
            f"lookahead {row['lookahead_passed']} {row['seconds']:.1f}s",
            flush=True,
        )
    doc = {
        "part": "extract",
        "reference_run": REFERENCE_RUN,
        "tolerance": TOL,
        "passed": verdict(rows),
        "cells": rows,
        "inputs_seconds": inputs_seconds,
        "total_seconds": time.time() - started,
        "load_before": load_before,
        "load_after": loadavg(),
        "threads": THREADS,
        "setup": _setup_summary(setup),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "gate_extract.json").write_text(json.dumps(doc, indent=2) + "\n")
    (out / "gate_extract.md").write_text(_markdown(doc))
    print(
        f"m7-gate: {'PASS' if doc['passed'] else 'FAIL'}; wrote {out}/gate_extract.md", flush=True
    )
    return 0 if doc["passed"] else 1


# --- --part wiring (HANDOFF task 109, M7-2) ----------------------------------------------------

WIRING_ARTIFACTS = ("active_exposure", "tracking_variance", "transfer_by_view")
WIRING_METRICS = ("transfer", "equity_tracking_variance_share")
PLANTED_SIGNAL = "planted_axis_signal_m7_gate"


def stand_in_hypothesis():
    """`H-TEST-0000`: region, cross-sectional, 13 weeks, positive. Never registered or stored."""
    from signal_lab.harness.hypotheses import Hypothesis

    return Hypothesis(
        id="H-TEST-0000",
        family="test",
        signal=PLANTED_SIGNAL,
        direction="positive",
        target_axis="region",
        rationale="M7-2's reproduction gate: the pilot's planted region score (decisions/0077 Q5).",
        horizon_weeks="13",
        expected_expression="cross_sectional",
        proposed_by="agent",
        provenance="novel",
        data_required=[],
    )


def planted_modules(inputs, cell, params) -> dict[str, Any]:
    """
    The planted module for one cell, keyed by the stand-in's `signal`, for `modules=` only (never
    `REGISTRY`): `plant_axis_signal`'s score on the region factor, as `run_pilot_cell` plants it,
    returned as the module's raw `scores`, with one observation row per score (known on its date).
    """
    from signal_lab.audit.axis_signals import plant_axis_signal
    from signal_lab.signals import SignalScores, SignalSpec

    def build(hypothesis, signal_inputs, dates):
        plant = plant_axis_signal(
            inputs.region_factor,
            cell.ic,
            cell.horizon,
            cell.seed,
            cell.expression,
            params,
            cell.baseline,
        )
        scores = plant.score
        stacked = scores.stack().index.to_frame(index=False)
        stacked.columns = ["date", "series_id"]
        observations = pd.DataFrame(
            {
                "series_id": "planted:" + stacked["series_id"].astype(str),
                "period_end": stacked["date"].to_numpy(),
                "knowledge_date": stacked["date"].to_numpy(),
                "used_on_date": stacked["date"].to_numpy(),
            }
        )
        return SignalScores(
            scores=scores,
            observation_usage=observations,
            groups={str(c): str(c) for c in scores.columns},
            notes={"score_rows": int(len(scores)), "observation_rows": int(len(observations))},
        )

    return {PLANTED_SIGNAL: SignalSpec(build=build, groups=tuple(map(str, inputs.region_factor)))}


def wiring(params, out: Path, self_built: bool = False) -> int:
    """
    `self_built` (`--self-built-inputs`, HANDOFF task 111): `run_experiment` is called with
    `inputs=None` and builds its own `Phase2Inputs` for each cell. The planted module still needs
    the region factor to plant on, so the gate builds one set for the module only; the run never
    sees it.
    """
    refs = reference_net_irs()
    from signal_lab.harness.experiment import run_experiment
    from vetoes.rules import veto_lookahead

    started = time.time()
    load_before = loadavg()
    print(f"m7-gate: building the inputs (load {load_before})", flush=True)
    inputs = _inputs(params)
    inputs_seconds = time.time() - started
    hypothesis = stand_in_hypothesis()
    rows: list[dict[str, Any]] = []
    for cell in gate_cells():
        t0 = time.time()
        result = run_experiment(
            hypothesis,
            None,
            None,
            None,
            params,
            seed=cell.seed,
            inputs=None if self_built else inputs,
            modules=planted_modules(inputs, cell, params),
            run_id=cell.key(),
        )
        verdict_ = veto_lookahead(result.run_context, params)
        obs = result.run_context.observation_usage
        planted_rows = int(obs["series_id"].astype(str).str.startswith("planted:").sum())
        net_ir = float(result.path.information_ratio())
        ref = refs[cell.key()]
        gap = abs(net_ir - ref)
        row = {
            "key": cell.key(),
            "net_ir": net_ir,
            "reference": ref,
            "gap": gap,
            "lookahead_passed": bool(verdict_.passed) and planted_rows > 0,
            "lookahead_detail": str(verdict_.detail),
            "module_observation_rows": planted_rows,
            "artifacts_present": all(
                a in result.artifacts and len(result.artifacts[a]) for a in WIRING_ARTIFACTS
            ),
            "metrics_present": all(m in result.metrics for m in WIRING_METRICS),
            "transfer": float(result.metrics.get("transfer", float("nan"))),
            "equity_tracking_variance_share": float(
                result.metrics.get("equity_tracking_variance_share", float("nan"))
            ),
            "seconds": time.time() - t0,
        }
        rows.append(row)
        print(
            f"m7-gate: {cell.key()} net_ir {net_ir:.12f} ref {ref:.12f} gap {gap:.3g} "
            f"lookahead {verdict_.passed} module rows {planted_rows} "
            f"artifacts {row['artifacts_present']} metrics {row['metrics_present']} "
            f"{row['seconds']:.1f}s",
            flush=True,
        )
    pending_or_ruled = registry_pending_or_ruled()
    passed = (
        verdict(rows)
        and all(r["artifacts_present"] and r["metrics_present"] for r in rows)
        and pending_or_ruled
    )
    doc = {
        "part": "wiring",
        "inputs": "self-built by run_experiment" if self_built else "handed by the gate",
        "reference_run": REFERENCE_RUN,
        "tolerance": TOL,
        "passed": passed,
        "hypothesis": {
            "id": hypothesis.id,
            "signal": hypothesis.signal,
            "target_axis": hypothesis.target_axis,
            "expected_expression": hypothesis.expected_expression,
            "horizon_weeks": hypothesis.horizon_weeks,
            "direction": hypothesis.direction,
        },
        "registry_pending_or_ruled_after": pending_or_ruled,
        "cells": rows,
        "inputs_seconds": inputs_seconds,
        "total_seconds": time.time() - started,
        "load_before": load_before,
        "load_after": loadavg(),
        "threads": THREADS,
    }
    out.mkdir(parents=True, exist_ok=True)
    # the self-built run keeps task 109's record (`gate_wiring.*`) as it was
    stem = "gate_wiring_self_built" if self_built else "gate_wiring"
    (out / f"{stem}.json").write_text(json.dumps(doc, indent=2) + "\n")
    (out / f"{stem}.md").write_text(_wiring_markdown(doc))
    print(f"m7-gate: {'PASS' if passed else 'FAIL'}; wrote {out}/{stem}.md", flush=True)
    return 0 if passed else 1


def _wiring_markdown(doc: dict[str, Any]) -> str:
    lines = [
        "# M7-2 gate: the wiring (HANDOFF task 109, decisions/0077 Q1 to Q3 and Q5)",
        "",
        f"The four cells of `{REFERENCE_RUN}` (decisions/0074) through `run_experiment`, the "
        f"planted module registered through `modules=` (never `REGISTRY`) under the stand-in "
        f"`{doc['hypothesis']['id']}` (region, cross-sectional, 13 weeks, positive). Planted data "
        "only; nothing in the leaderboard store.",
        "",
        f"**Verdict: {'PASS' if doc['passed'] else 'FAIL'}** (tolerance {doc['tolerance']:g} on "
        "net IR; `veto_lookahead` on every cell with the module's observation rows present; the "
        "three artifacts and two metrics present; every `REGISTRY` entry behind `pending_owner` "
        "or ruled by the owner).",
        "",
        f"- Inputs: {doc['inputs']} (HANDOFF task 111: `--self-built-inputs` calls "
        "`run_experiment(inputs=None)`).",
        "",
        "| cell | net IR | reference | gap | lookahead | module rows | artifacts | metrics | "
        "transfer | equity TV share | seconds |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in doc["cells"]:
        lines.append(
            f"| `{r['key']}` | {r['net_ir']:.12f} | {r['reference']:.12f} | {r['gap']:.3g} | "
            f"{'passed' if r['lookahead_passed'] else 'FAILED'} | {r['module_observation_rows']} | "
            f"{r['artifacts_present']} | {r['metrics_present']} | {r['transfer']:.4f} | "
            f"{r['equity_tracking_variance_share']:.4f} | {r['seconds']:.1f} |"
        )
    lines += [
        "",
        f"- Inputs built in {doc['inputs_seconds']:.1f} s; total {doc['total_seconds']:.1f} s.",
        f"- Load before: `{doc['load_before']}`; after: `{doc['load_after']}`.",
        f"- Thread settings: `{doc['threads']}`.",
        "",
    ]
    return "\n".join(lines)


# --- --part timing (HANDOFF task 111 step 3): a diagnostic, no fix ------------------------------

TIMING_CELL = pilot.PilotCell(pilot.ACCEPT_EXPRESSION, 0.35, GATE_SEED, baseline=False)
TIMING_CATEGORIES = (
    "inputs",
    "rule_scores_and_build",
    "rule_solves",
    "engine",
    "exposure_map",
    "reports_and_artifacts",
    "other",
)


class CategoryTimer:
    """
    Exclusive wall time by category: a wrapped call's time, less the time of wrapped calls inside
    it, goes to its category (an `ExposureMap` call inside a solve counts as `exposure_map`, not
    as `rule_solves`). What no wrapper covers is `other`.
    """

    def __init__(self) -> None:
        self.totals = dict.fromkeys(TIMING_CATEGORIES, 0.0)
        self.calls = dict.fromkeys(TIMING_CATEGORIES, 0)
        self._stack: list[list[float]] = []
        self._undo: list[tuple[Any, str, Any]] = []

    def wrap(self, owner: Any, name: str, category: str) -> None:
        import functools

        original = owner.__dict__[name] if isinstance(owner, type) else getattr(owner, name)
        timer = self

        @functools.wraps(original)
        def timed(*args, **kwargs):
            frame = [time.perf_counter(), 0.0]
            timer._stack.append(frame)
            try:
                return original(*args, **kwargs)
            finally:
                timer._stack.pop()
                elapsed = time.perf_counter() - frame[0]
                timer.totals[category] += elapsed - frame[1]
                timer.calls[category] += 1
                if timer._stack:
                    timer._stack[-1][1] += elapsed

        setattr(owner, name, timed)
        self._undo.append((owner, name, original))

    def restore(self) -> None:
        for owner, name, original in reversed(self._undo):
            setattr(owner, name, original)
        self._undo.clear()

    def reset(self) -> None:
        self.totals = dict.fromkeys(TIMING_CATEGORIES, 0.0)
        self.calls = dict.fromkeys(TIMING_CATEGORIES, 0)


def _instrument(timer: CategoryTimer) -> None:
    from signal_lab.audit import axis_signals
    from signal_lab.characteristics.exposures import ExposureMap
    from signal_lab.harness import experiment as ex
    from signal_lab.harness import phase2_inputs as p2
    from signal_lab.portfolio.phase2 import Phase2Rule

    for name in ("at", "axis", "__call__"):
        timer.wrap(ExposureMap, name, "exposure_map")
    timer.wrap(Phase2Rule, "__call__", "rule_solves")
    timer.wrap(Phase2Rule, "__init__", "rule_scores_and_build")
    timer.wrap(axis_signals, "plant_axis_signal", "rule_scores_and_build")
    timer.wrap(pilot, "plant_axis_signal", "rule_scores_and_build")
    timer.wrap(p2, "phase2_run_setup", "rule_scores_and_build")
    timer.wrap(ex, "run_walk_forward", "engine")
    timer.wrap(pilot, "run_walk_forward", "engine")
    for name in ("reports", "parameter_usage"):
        timer.wrap(Phase2Rule, name, "reports_and_artifacts")
    timer.wrap(ex, "_package", "reports_and_artifacts")
    timer.wrap(p2, "build_phase2_inputs", "inputs")


def _split(timer: CategoryTimer, total: float) -> dict[str, Any]:
    covered = sum(v for k, v in timer.totals.items() if k != "other")
    seconds = dict(timer.totals)
    seconds["other"] = total - covered
    return {"total": total, "seconds": seconds, "calls": dict(timer.calls)}


def timing(params, out: Path) -> int:
    import cProfile
    import io
    import pstats

    from signal_lab.harness.experiment import run_experiment
    from vetoes.rules import veto_lookahead

    started = time.time()
    load_before = loadavg()
    hypothesis = stand_in_hypothesis()
    cell = TIMING_CELL
    ref = reference_net_irs()[cell.key()]
    timer = CategoryTimer()
    _instrument(timer)
    runs: dict[str, Any] = {}
    try:
        # the inputs once, as the gate builds them (`run_experiment` would build the same)
        t0 = time.perf_counter()
        inputs = _inputs(params)
        inputs_seconds = time.perf_counter() - t0
        print(f"m7-gate timing: inputs {inputs_seconds:.1f}s", flush=True)

        def experiment_run():
            return run_experiment(
                hypothesis,
                None,
                None,
                None,
                params,
                seed=cell.seed,
                inputs=inputs,
                modules=planted_modules(inputs, cell, params),
                run_id=cell.key(),
            )

        def pilot_run():
            return pilot.run_pilot_cell(inputs, cell, params, lookahead_veto=veto_lookahead)

        # experiment first (the universe's covariance cache cold), the pilot, the experiment again
        for label, fn in (
            ("run_experiment_first", experiment_run),
            ("run_pilot_cell", pilot_run),
            ("run_experiment_second", experiment_run),
        ):
            timer.reset()
            t0 = time.perf_counter()
            got = fn()
            total = time.perf_counter() - t0
            net_ir = (
                float(got[0]["net_ir"])
                if isinstance(got, tuple)
                else float(got.path.information_ratio())
            )
            runs[label] = {**_split(timer, total), "net_ir": net_ir, "gap": abs(net_ir - ref)}
            print(
                f"m7-gate timing: {label} {total:.1f}s gap {abs(net_ir - ref):.3g} "
                + " ".join(f"{k} {v:.1f}" for k, v in runs[label]["seconds"].items()),
                flush=True,
            )
    finally:
        timer.restore()

    # the profile, on its own run, with no wrapper in the way
    profiler = cProfile.Profile()
    t0 = time.perf_counter()
    profiler.enable()
    profiled = experiment_run()
    profiler.disable()
    profiled_seconds = time.perf_counter() - t0
    stats = pstats.Stats(profiler, stream=io.StringIO())
    top = []
    for (filename, line, func), (_cc, nc, tt, ct, _callers) in sorted(
        stats.stats.items(), key=lambda kv: kv[1][3], reverse=True
    )[:25]:
        here = filename.replace(str(Path.cwd()) + "/", "")
        top.append(
            {"function": f"{here}:{line}({func})", "calls": nc, "tottime": tt, "cumtime": ct}
        )
    doc = {
        "part": "timing",
        "cell": cell.key(),
        "reference": ref,
        "inputs_seconds": inputs_seconds,
        "runs": runs,
        "profiled_run_seconds": profiled_seconds,
        "profiled_run_gap": abs(float(profiled.path.information_ratio()) - ref),
        "profile_top25_cumulative": top,
        "categories": list(TIMING_CATEGORIES),
        "total_seconds": time.time() - started,
        "load_before": load_before,
        "load_after": loadavg(),
        "threads": THREADS,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "timing.json").write_text(json.dumps(doc, indent=2) + "\n")
    (out / "timing.md").write_text(_timing_markdown(doc))
    print(f"m7-gate timing: wrote {out}/timing.md", flush=True)
    return 0


def _timing_markdown(doc: dict[str, Any]) -> str:
    labels = list(doc["runs"])
    lines = [
        "# M7-2b timing: `run_experiment` against `run_pilot_cell` (HANDOFF task 111 step 3)",
        "",
        f"One cell, `{doc['cell']}`, in one process at one thread (`{doc['threads']}`). A "
        "diagnostic: nothing is fixed here. Exclusive wall seconds by category (a wrapped call's "
        "time less the wrapped calls inside it; `other` is what no wrapper covers). The inputs "
        f"were built once, in {doc['inputs_seconds']:.1f} s, and handed to every run.",
        "",
        "| category | " + " | ".join(f"`{x}`" for x in labels) + " |",
        "|---|" + "---|" * len(labels),
    ]
    for cat in doc["categories"]:
        lines.append(
            f"| {cat} | "
            + " | ".join(
                f"{doc['runs'][x]['seconds'][cat]:.1f} ({doc['runs'][x]['calls'][cat]})"
                for x in labels
            )
            + " |"
        )
    lines.append(
        "| **total** | " + " | ".join(f"**{doc['runs'][x]['total']:.1f}**" for x in labels) + " |"
    )
    gaps = " | ".join(f"{doc['runs'][x]['gap']:.3g}" for x in labels)
    lines.append(f"| gap to reference | {gaps} |")
    lines += [
        "",
        "Seconds (calls). `run_experiment_first` ran before the pilot and `run_experiment_second` "
        "after it, so the universe's covariance cache is cold only in the first.",
        "",
        f"## cProfile of a further `run_experiment` run ({doc['profiled_run_seconds']:.1f} s under "
        f"the profiler; gap {doc['profiled_run_gap']:.3g}), top 25 by cumulative time",
        "",
        "| function | calls | tottime | cumtime |",
        "|---|---|---|---|",
    ]
    for r in doc["profile_top25_cumulative"]:
        lines.append(
            f"| `{r['function']}` | {r['calls']} | {r['tottime']:.1f} | {r['cumtime']:.1f} |"
        )
    lines += [
        "",
        f"- Total {doc['total_seconds']:.1f} s. Load before: `{doc['load_before']}`; after: "
        f"`{doc['load_after']}`.",
        "",
        "## Where the extra seconds go",
        "",
        "(written by hand from the table above; see the receipt of HANDOFF task 111)",
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--part", choices=("extract", "wiring", "timing"), required=True)
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument(
        "--self-built-inputs",
        action="store_true",
        help="--part wiring only: run_experiment builds its own Phase2Inputs (HANDOFF task 111)",
    )
    args = ap.parse_args(argv)
    if args.self_built_inputs and args.part != "wiring":
        ap.error("--self-built-inputs goes with --part wiring")

    from signal_lab.params import get_params

    if args.part == "wiring":
        return wiring(get_params(), Path(args.out), self_built=args.self_built_inputs)
    if args.part == "timing":
        return timing(get_params(), Path(args.out))
    return extract(get_params(), Path(args.out))


if __name__ == "__main__":
    sys.exit(main())
