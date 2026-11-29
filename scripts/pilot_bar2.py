#!/usr/bin/env python3
"""
The (b1) measurement under the full bar 2, part 1 (HANDOFF task 102; decisions/0072, owner
rulings of 2026-11-17): the timing probe, and the functions the measurement (task 103) uses.
The design is `results/pilot_bar2/design.md`. Planted data only; no verdict, nothing in the
results store.

A null draw `d` of seed `s` is the pilot's IC 0 baseline run with its block shuffle drawn from
`pilot.null_shuffle_rng(s, d)` instead of the twin's `baseline_rng(s)`. `run_pilot_cell` is
called unchanged: for the length of one run, `pilot.plant_axis_signal` is wrapped so that a
baseline plant receives that stream (`draw_stream`); everything else is passed through. With no
draw the run is the twin's own. The solve is wrapped the same way, only to time it.

The statistic of one IC 0 run is `t = net_ir(live) - net_ir(twin)`; its null row `d` is
`net_ir(draw d) - net_ir(twin)`; each run is its own one-test search, so `gate` runs at
`small_search_g` (decisions/0045), with params' `vetoes.multiple_testing` as they are.

    python scripts/pilot_bar2.py --part probe     # make pilot-bar2 ARGS="--part probe"

`--part probe` (task 102 revision note 1, decisions/0075): duration directional, planted IC 0,
h 13, `IC_prior` x1, the 0070 defaults, in order: (a) seed 5's twin, which must reproduce task
99's post-97 net IR (`A-20261115-105504`) to 1e-9; (b) seed 0's twin, which must reproduce the
last probe's +0.488827034701 to 1e-9 (determinism on the current code); exit 4 and nothing else
if either fails; then (c) seed 0's draws 0 to 3. Task 94's pre-97 seed 0 value is reported
beside, with its gap. Writes `results/pilot_bar2/probe.md` and `probe.json`.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import _bootstrap

THREADS = _bootstrap.require_one_thread()

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from signal_lab.audit import pilot  # noqa: E402
from signal_lab.portfolio import rebalance as rebalance_mod  # noqa: E402
from signal_lab.stats.multiple_testing import gate  # noqa: E402

OUT_DIR = Path("results/pilot_bar2")
AUDIT_DIR = Path("results/audit")
TASK94_RUN = "A-20261114-030208"  # pre-97 (decisions/0075): reported beside, not a reference
TASK99_RUN = "A-20261115-105504"  # post-97: the reproduction reference for seed 5
REPRO_TOL = 1e-9
PROBE_EXPRESSION = "directional"
PROBE_SEED = 0
REF_SEED = 5
# Seed 0's twin on the current code, the stopped probe of 2026-11-29 (d0119bd); decisions/0075 (c)
SEED0_DETERMINISM_REF = 0.488827034701
PROBE_DRAWS = (0, 1, 2, 3)
MEASURE_SEEDS = 15  # seeds 0 to 14, the IC 0 runs (b1) is judged on (decisions/0072)


def draw_stream(seed: int, draw: int | None) -> np.random.Generator | None:
    """The permutation stream of null draw `draw` of `seed`; None is the twin's own."""
    return None if draw is None else pilot.null_shuffle_rng(seed, draw)


@contextlib.contextmanager
def shuffled_baseline(rng: np.random.Generator | None) -> Iterator[None]:
    """For the block, a baseline plant made through `pilot.plant_axis_signal` draws its shuffle
    from `rng` (None: unchanged). A live plant, and every other argument, pass through."""
    if rng is None:
        yield
        return
    real = pilot.plant_axis_signal

    def plant(*args: Any, **kwargs: Any):
        baseline = kwargs.get("baseline", args[6] if len(args) > 6 else False)
        if baseline:
            kwargs["shuffle_rng"] = rng
        return real(*args, **kwargs)

    pilot.plant_axis_signal = plant
    try:
        yield
    finally:
        pilot.plant_axis_signal = real


@contextlib.contextmanager
def timed_solves() -> Iterator[dict[str, float]]:
    """Seconds and count of `portfolio.rebalance.solve` calls inside the block (measured only)."""
    real = rebalance_mod.solve
    rec = {"n_solves": 0, "solve_seconds": 0.0}

    def solve(*args: Any, **kwargs: Any):
        t0 = time.perf_counter()
        try:
            return real(*args, **kwargs)
        finally:
            rec["solve_seconds"] += time.perf_counter() - t0
            rec["n_solves"] += 1

    rebalance_mod.solve = solve
    try:
        yield rec
    finally:
        rebalance_mod.solve = real


def run_draw(inputs, params, lookahead_veto, expression: str, seed: int, draw: int | None):
    """One IC 0 baseline run at the 0070 defaults: the twin (`draw` None) or null draw `draw`."""
    cell = pilot.PilotCell(expression, 0.0, seed, baseline=True)
    load_start = loadavg()
    with shuffled_baseline(draw_stream(seed, draw)), timed_solves() as rec:
        row, _, _ = pilot.run_pilot_cell(inputs, cell, params, lookahead_veto=lookahead_veto)
    row = dict(row)
    row.update(
        draw=-1 if draw is None else int(draw),
        n_solves=rec["n_solves"],
        solve_seconds=rec["solve_seconds"],
        load_start=load_start,
        load_end=loadavg(),
    )
    return row


def null_rows(draw_net_irs, twin_net_ir: float) -> np.ndarray:
    """A run's `T0` column, (k, 1): each draw's net IR less the grid's twin's (design (i))."""
    x = np.asarray(draw_net_irs, dtype=float).reshape(-1, 1)
    return x - float(twin_net_ir)


def bar2_verdict(live_net_ir: float, twin_net_ir: float, draw_net_irs, params) -> dict[str, Any]:
    """One IC 0 run as its own one-test search (design (ii)): the excess, the gate on it, and
    whether the run is a false pass of bar 1 and the full bar 2."""
    excess = float(live_net_ir) - float(twin_net_ir)
    result = gate(np.asarray([excess]), null_rows(draw_net_irs, twin_net_ir), params)
    target = float(params.require("audit.target_net_ir"))
    rejected = bool(result["rejected"][0])
    return {
        "net_ir": float(live_net_ir),
        "net_ir_excess": excess,
        "gate_g": int(result["g"]),
        "gate_n_shuffles": int(result["n_shuffles"]),
        "gate_p_adjusted": float(result["p_adjusted"][0]),
        "gate_rejected": rejected,
        "bar1": float(live_net_ir) >= target,
        "false_pass": float(live_net_ir) >= target and excess > 0 and rejected,
    }


def loadavg() -> str:
    try:
        return Path("/proc/loadavg").read_text().strip()
    except OSError:
        return "n/a"


def _inputs(params):
    import run_measurement as RM

    from signal_lab.audit.universe import get_universe
    from signal_lab.characteristics.exposures import ExposureMap

    universe = get_universe("bloomberg", params)
    exposures = ExposureMap.from_params(params)
    manifest = exposures.store.manifest
    factor_set = str(manifest.get("factor_set", "huber6"))
    estimation_start = str(manifest.get("estimation_start", "dev_start"))
    _, _, ff, _, _ = RM.load_inputs(params, factor_set, estimation_start)
    return pilot.build_inputs(universe, exposures, ff.frame, params)


def recorded_net_ir(run_id: str, key: str) -> float:
    """The net IR a recorded audit run wrote for `key` (NaN if absent or not unique)."""
    cells = pd.read_csv(AUDIT_DIR / run_id / "cells.csv")
    recorded = cells.loc[cells["key"] == key, "net_ir"]
    return float(recorded.iloc[0]) if len(recorded) == 1 else float("nan")


def _line(row: dict[str, Any], twin: float | None) -> str:
    label = row.get("label") or ("twin" if row["draw"] < 0 else f"draw {row['draw']}")
    excess = "" if twin is None or row["draw"] < 0 else f"{row['net_ir'] - twin:+.6f}"
    return (
        f"| {label} | {row['seconds']:.1f} | {row['solve_seconds']:.1f} | {row['n_solves']} | "
        f"{row['net_ir']:+.10f} | {excess} | {row['realised_ic_by_column']:+.4f} | "
        f"{'ok' if row['lookahead_passed'] else 'FAIL'} | {row['load_start'].split()[0]} -> "
        f"{row['load_end'].split()[0]} |"
    )


def probe(params, out: Path) -> int:
    from vetoes.rules import veto_lookahead

    started = time.time()
    print(f"pilot-bar2: building the pilot's inputs (load {loadavg()})", flush=True)
    inputs = _inputs(params)
    prep = time.time() - started
    print(f"  inputs ready in {prep:.0f} s", flush=True)
    load_before = loadavg()
    key = pilot.PilotCell(PROBE_EXPRESSION, 0.0, PROBE_SEED, baseline=True).key()
    ref_key = pilot.PilotCell(PROBE_EXPRESSION, 0.0, REF_SEED, baseline=True).key()
    want94 = recorded_net_ir(TASK94_RUN, key)
    want99 = recorded_net_ir(TASK99_RUN, ref_key)

    # (a) seed 5's twin against task 99's post-97 value
    ref = run_draw(inputs, params, veto_lookahead, PROBE_EXPRESSION, REF_SEED, None)
    gap_a = abs(float(ref["net_ir"]) - want99)
    ok_a = bool(np.isfinite(gap_a) and gap_a <= REPRO_TOL)
    print(
        f"  (a) twin {ref_key}: net IR {ref['net_ir']:+.12f}, task 99 {want99:+.12f}, gap "
        f"{gap_a:.2e} ({'reproduced' if ok_a else 'NOT reproduced'}); {ref['seconds']:.0f} s",
        flush=True,
    )
    rows = []
    gap = float("nan")
    reproduced = False
    twin = None
    if ok_a:
        # (b) seed 0's twin against the last probe's value (determinism)
        rows = [run_draw(inputs, params, veto_lookahead, PROBE_EXPRESSION, PROBE_SEED, None)]
        twin = rows[0]
        gap = abs(float(twin["net_ir"]) - SEED0_DETERMINISM_REF)
        reproduced = bool(gap <= REPRO_TOL)
        print(
            f"  (b) twin {key}: net IR {twin['net_ir']:+.12f}, last probe "
            f"{SEED0_DETERMINISM_REF:+.12f}, gap {gap:.2e} "
            f"({'reproduced' if reproduced else 'NOT reproduced'}); {twin['seconds']:.0f} s",
            flush=True,
        )
    if reproduced:
        for d in PROBE_DRAWS:
            row = run_draw(inputs, params, veto_lookahead, PROBE_EXPRESSION, PROBE_SEED, d)
            rows.append(row)
            print(
                f"  draw {d}: net IR {row['net_ir']:+.10f}, excess over twin "
                f"{row['net_ir'] - twin['net_ir']:+.6f}, lookahead "
                f"{'ok' if row['lookahead_passed'] else 'FAIL'}, {row['seconds']:.0f} s",
                flush=True,
            )
    ref["label"] = f"(a) twin, seed {REF_SEED}"
    if twin is not None:
        twin["label"] = f"(b) twin, seed {PROBE_SEED}"
    for r in rows:
        r.setdefault("label", f"(c) draw {r['draw']}, seed {PROBE_SEED}")
    all_runs = [ref, *rows]
    draws = [r for r in rows if r["draw"] >= 0]
    twin_ir = float(twin["net_ir"]) if twin is not None else float("nan")
    lookahead_all = all(bool(r["lookahead_passed"]) for r in all_runs)
    k = int(params.require("vetoes.multiple_testing")["min_shuffles"])
    timed = all_runs
    mean_s = float(np.mean([r["seconds"] for r in timed]))
    solve_share = float(
        np.sum([r["solve_seconds"] for r in timed]) / np.sum([r["seconds"] for r in timed])
    )
    n_draws = MEASURE_SEEDS * k
    extrapolation = {
        "seconds_per_run_mean": mean_s,
        "runs_timed": len(timed),
        "solve_share_of_run": solve_share,
        "draws": n_draws,
        "hours_draws": mean_s * n_draws / 3600.0,
        "hours_draws_at_281s": 281.0 * n_draws / 3600.0,
        "hours_saving_iii": 0.0,
    }
    gap94 = abs(twin_ir - want94)
    load_after = loadavg()
    summary = {
        "task": "HANDOFF task 102 (revision note 1, decisions/0075)",
        "threads": THREADS,
        "prep_seconds": round(prep, 1),
        "load_before": load_before,
        "load_after": load_after,
        "ref_key": ref_key,
        "task99_run": TASK99_RUN,
        "task99_net_ir": want99,
        "ref_net_ir": float(ref["net_ir"]),
        "ref_gap": gap_a,
        "ref_reproduced": ok_a,
        "key": key,
        "seed0_determinism_ref": SEED0_DETERMINISM_REF,
        "twin_net_ir": twin_ir,
        "twin_gap": gap,
        "reproduced": reproduced,
        "task94_run_pre97": TASK94_RUN,
        "task94_net_ir_pre97": want94,
        "gap_to_task94_pre97": gap94,
        "lookahead_passed_all": lookahead_all,
        "runs": [
            {
                c: r[c]
                for c in (
                    "label",
                    "draw",
                    "net_ir",
                    "realised_ic_by_column",
                    "seconds",
                    "solve_seconds",
                    "n_solves",
                    "n_rebalances",
                    "lookahead_passed",
                    "load_start",
                    "load_end",
                )
            }
            for r in all_runs
        ],
        "excess_over_twin": [float(r["net_ir"]) - twin_ir for r in draws],
        "extrapolation": extrapolation,
        "seconds": round(time.time() - started, 1),
    }
    verdict_a = "reproduced" if ok_a else "NOT reproduced (nothing else was run)"
    if not ok_a:
        verdict_b = "not run"
    elif reproduced:
        verdict_b = "reproduced"
    else:
        verdict_b = "NOT reproduced (the draws were not run)"
    md = [
        "# The timing probe (HANDOFF task 102 step 2, revision note 1)",
        "",
        f"Duration directional, planted IC 0, h {pilot.PILOT_HORIZON}, `IC_prior` x1, the 0070 "
        "defaults; through `run_pilot_cell`; one thread. Draw d's shuffle is "
        f"`null_shuffle_rng({PROBE_SEED}, d)`; the twin's is `baseline_rng(seed)`. Planted data "
        "only; nothing in the results store. Design: `design.md`. Reference: `decisions/0075`.",
        "",
        f"- (a) Twin `{ref_key}`: net IR {float(ref['net_ir']):+.12f}; task 99 (`{TASK99_RUN}`, "
        f"post-97) {want99:+.12f}; gap {gap_a:.2e}, tolerance {REPRO_TOL:.0e}: **{verdict_a}**.",
        f"- (b) Twin `{key}`: net IR {twin_ir:+.12f}; the stopped probe of 2026-11-29 "
        f"{SEED0_DETERMINISM_REF:+.12f}; gap {gap:.2e}: **{verdict_b}**.",
        f"- Pre-97, for the record: task 94 (`{TASK94_RUN}`) seed {PROBE_SEED} twin "
        f"{want94:+.12f}; gap to (b) {gap94:.2e} (task 97's forced leg, `decisions/0075`).",
        "",
        "| run | seconds | in solves (s) | solves | net IR | excess over seed 0 twin | "
        "realised IC | lookahead | load 1-min |",
        "|---|---|---|---|---|---|---|---|---|",
        *[_line(r, twin_ir if r["draw"] >= 0 else None) for r in all_runs],
        "",
        f"Inputs prepared once in {prep:.0f} s. Load before {load_before}; after {load_after}. "
        f"Lookahead passed on every run: {'yes' if lookahead_all else 'NO'}.",
        "",
        "## Extrapolation",
        "",
        f"- Mean seconds a run (all {len(timed)} runs): {mean_s:.1f}; "
        f"{solve_share:.1%} of it inside `portfolio.rebalance.solve`.",
        f"- The full measurement: {MEASURE_SEEDS} IC 0 runs x {k} draws = {n_draws} runs: "
        f"**{extrapolation['hours_draws']:.1f} h** at this pace "
        f"({extrapolation['hours_draws_at_281s']:.1f} h at task 100's 281 s).",
        "- With (iii)'s saving: none exists (each draw is a full path-dependent solve), so the "
        "same.",
        "",
    ]
    out.mkdir(parents=True, exist_ok=True)
    (out / "probe.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    (out / "probe.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    print(f"pilot-bar2: wrote {out}/probe.md and probe.json in {summary['seconds']} s")
    if not (ok_a and reproduced):
        return 4
    return 0 if lookahead_all else 5


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--part", choices=("probe",), default="probe")
    args = ap.parse_args(argv)

    from signal_lab.params import get_params

    return probe(get_params(), Path(args.out))


if __name__ == "__main__":
    sys.exit(main())
