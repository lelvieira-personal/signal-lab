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

Part 2 (HANDOFF task 103, decisions/0076): the runs go to independent one-thread worker
processes (spawn context), keyed and resumable.

- A run key is `(expression, ic, h, seed, kind, d)`, `kind` in `live`, `twin`, `draw`, `d` the
  draw for a `draw` and None otherwise. Each run writes one JSON file under `runs/`, named
  one-to-one from its key, to a temporary name and renamed, so a killed run leaves no partial
  file. Each worker calls `require_one_thread()` and prepares the pilot's inputs once, in
  memory (no on-disk cache: the inputs are vendor-derived).
- `--part parallel-probe --workers N`: task 102's six runs (`probe.json`) plus seed 0's draws
  4 to N-3, N runs on N workers; each of the six must equal its serial value to 1e-9 and a draw
  an earlier batch ran must equal it too. `MemAvailable` and the load are sampled every 30 s
  and the batch stops under 4 GB. Run files go to a temporary directory, removed after; the
  report is `parallel_probe.md` and `.json` (one entry per N).
- `--part measure --workers N [--resume]`: the 1,510 runs of the design (seeds 0 to 14 x draws
  0 to 99, plus seeds 0 to 4's live and twin runs); `--resume` skips a key whose file exists,
  after checking its thread setting and lookahead.
- `--part report`: from the run files and task 99's recorded live and twin net IRs for seeds 5
  to 14, the gate's decision per IC 0 run, `measure.md` and `measure.json`; it refuses while
  any key is missing. No reading against (b1)'s 10% (the owner's).

Part 3 (HANDOFF task 105, decisions/0048): `--part thread-probe`, what a "one-thread" worker
runs. Batch S (1 worker: seed 0's twin, then seed 5's) and batch P (8 workers: seed 0's draws 0
to 7) through the same runner; the parent reads every worker's threads from `/proc` every 2 s
(name, state, CPU), each run records its process's CPU seconds, and each worker its pool
variables and `threadpoolctl.threadpool_info()` if it imports. Every net IR must equal its
reference (`probe.json`, `parallel_probe.json`) to 1e-9. Writes `thread_probe.md` and `.json`.
Task 108 (decisions/0078) adds `--out-name NAME` (the report's stem) and `--workers-p N` (batch
P's workers and draws 0 to N-1); draws 8 and up have no reference and are unchecked timings.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import contextlib
import json
import math
import multiprocessing as mp
import os
import re
import resource
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any, NamedTuple

import _bootstrap

THREADS = _bootstrap.require_one_thread()

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from signal_lab.audit import pilot  # noqa: E402
from signal_lab.portfolio import rebalance as rebalance_mod  # noqa: E402
from signal_lab.stats.multiple_testing import gate  # noqa: E402
from signal_lab.threads import THREAD_VARS  # noqa: E402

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


# --------------------------------------------------------------------------------------------
# Part 2 (HANDOFF task 103, decisions/0076): keyed, resumable, parallel one-thread runs
# --------------------------------------------------------------------------------------------

KINDS = ("live", "twin", "draw")
MEASURE_EXPRESSION = "directional"
LIVE_RERUN_SEEDS = tuple(range(5))  # seeds 0 to 4: live and twin re-run post-97 (decisions/0075)
RECORDED_SEEDS = tuple(range(5, MEASURE_SEEDS))  # seeds 5 to 14: task 99's post-97 values
SERIAL_SECONDS = 255.6  # task 102's mean serial run (probe.json), the gain's reference
WALL_TARGET_HOURS = 12.0  # decisions/0076: the extrapolated wall a worker count must meet
MEM_FLOOR_BYTES = 4 * 1024**3  # the batch stops under 4 GB of MemAvailable
SAMPLE_SECONDS = 30.0
RUNS_DIR = OUT_DIR / "runs"
SHORT = {"directional": "dir", "cross_sectional": "xs"}
LONG = {v: k for k, v in SHORT.items()}


class RunKey(NamedTuple):
    expression: str
    ic: float
    h: int
    seed: int
    kind: str
    d: int | None = None

    def check(self) -> RunKey:
        if self.expression not in SHORT:
            raise ValueError(f"unknown expression {self.expression!r}")
        if self.kind not in KINDS:
            raise ValueError(f"unknown kind {self.kind!r}")
        if (self.kind == "draw") != (self.d is not None):
            raise ValueError(f"a draw has a d and nothing else does: {self}")
        if self.d is not None and int(self.d) < 0:
            raise ValueError(f"a draw index is >= 0: {self}")
        if int(self.seed) < 0 or int(self.h) <= 0:
            raise ValueError(f"bad seed or horizon: {self}")
        if float(f"{float(self.ic):.2f}") != float(self.ic):
            raise ValueError(f"the ic must have at most two decimals: {self}")
        return self

    def name(self) -> str:
        """The run file's name, one-to-one with the key (`from_name` inverts it)."""
        self.check()
        stem = f"{SHORT[self.expression]}_ic{float(self.ic):.2f}_h{int(self.h)}_s{int(self.seed)}"
        stem += f"_{self.kind}"
        if self.d is not None:
            stem += f"_d{int(self.d)}"
        return stem + ".json"

    @classmethod
    def from_name(cls, name: str) -> RunKey:
        stem = name.removesuffix(".json")
        parts = stem.split("_")
        if len(parts) not in (5, 6) or not name.endswith(".json"):
            raise ValueError(f"not a run file name: {name!r}")
        expr, ic, h, seed, kind = parts[:5]
        d = int(parts[5].removeprefix("d")) if len(parts) == 6 else None
        key = cls(
            LONG[expr],
            float(ic.removeprefix("ic")),
            int(h.removeprefix("h")),
            int(seed.removeprefix("s")),
            kind,
            d,
        ).check()
        if key.name() != name:
            raise ValueError(f"not a canonical run file name: {name!r}")
        return key

    def as_dict(self) -> dict[str, Any]:
        return {
            "expression": self.expression,
            "ic": float(self.ic),
            "h": int(self.h),
            "seed": int(self.seed),
            "kind": self.kind,
            "d": None if self.d is None else int(self.d),
        }


def _key(seed: int, kind: str, d: int | None = None) -> RunKey:
    return RunKey(MEASURE_EXPRESSION, 0.0, pilot.PILOT_HORIZON, int(seed), kind, d).check()


def measure_keys(k: int = 100) -> list[RunKey]:
    """The design's runs: seeds 0 to 4's live and twin, then seeds 0 to 14 x draws 0 to k-1."""
    keys = [_key(s, kind) for s in LIVE_RERUN_SEEDS for kind in ("live", "twin")]
    keys += [_key(s, "draw", d) for s in range(MEASURE_SEEDS) for d in range(k)]
    return keys


def atomic_write_json(path: Path, doc: dict[str, Any]) -> None:
    """Write `doc` to a temporary name beside `path`, then rename: no partial file is left."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(doc, indent=2, default=_jsonable))
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _jsonable(x: Any) -> Any:
    if isinstance(x, np.generic):
        return x.item()
    return str(x)


def _meminfo_available() -> int | None:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except OSError:
        return None
    return None


def _peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0  # KB on Linux


# -- the worker ------------------------------------------------------------------------------

_WORKER: dict[str, Any] = {}


def worker_init(mode: str) -> None:
    """A worker's initializer: refuse anything but one thread, then prepare once (in memory)."""
    from signal_lab.threads import require_one_thread

    started = time.time()
    _WORKER.clear()
    _WORKER["threads"] = require_one_thread()
    _WORKER["mode"] = mode
    if mode == "pilot":
        from signal_lab.params import get_params
        from vetoes.rules import veto_lookahead

        params = get_params()
        _WORKER["params"] = params
        _WORKER["inputs"] = _inputs(params)
        _WORKER["veto"] = veto_lookahead
    elif mode != "standin":
        raise ValueError(f"unknown worker mode {mode!r}")
    _WORKER["init_seconds"] = time.time() - started


def standin_run(key: RunKey) -> dict[str, Any]:
    """A small deterministic stand-in for a pilot run (tests only; not the solver)."""
    kind = KINDS.index(key.kind)
    rng = np.random.default_rng([int(key.seed), 7, kind, 0 if key.d is None else int(key.d) + 1])
    x = rng.normal(size=(60, 8))
    y = x @ rng.normal(size=8) + rng.normal(scale=0.5, size=60)
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    return {
        "net_ir": float(beta.sum() / 10.0),
        "realised_ic": float(np.corrcoef(x[:, 0], y)[0, 1]),
        "lookahead_passed": True,
        "n_solves": 0,
        "solve_seconds": 0.0,
    }


def pilot_run(key: RunKey) -> dict[str, Any]:
    """One pilot run of `key` at the 0070 defaults, through `run_pilot_cell` unchanged."""
    if key.ic != 0.0 and key.kind != "live":
        raise ValueError("twins and draws are IC 0 baselines here")
    cell = pilot.PilotCell(
        key.expression, float(key.ic), int(key.seed), baseline=key.kind != "live"
    )
    if int(key.h) != cell.horizon:
        raise ValueError(f"the pilot runs at h {cell.horizon}, not {key.h}")
    stream = draw_stream(int(key.seed), key.d) if key.kind == "draw" else None
    with shuffled_baseline(stream), timed_solves() as rec:
        row, _, _ = pilot.run_pilot_cell(
            _WORKER["inputs"], cell, _WORKER["params"], lookahead_veto=_WORKER["veto"]
        )
    return {
        "net_ir": float(row["net_ir"]),
        "realised_ic": float(row["realised_ic_by_column"]),
        "lookahead_passed": bool(row["lookahead_passed"]),
        "n_solves": int(rec["n_solves"]),
        "solve_seconds": float(rec["solve_seconds"]),
        "cell_key": cell.key(),
    }


def worker_run(key: tuple, out_dir: str | None) -> dict[str, Any]:
    """Run `key` in this worker and, if `out_dir` is given, write its file atomically. A run
    that raises writes nothing."""
    key = RunKey(*key).check()
    fn: Callable[[RunKey], dict[str, Any]] = (
        pilot_run if _WORKER.get("mode") == "pilot" else standin_run
    )
    started = time.time()
    load_start = loadavg()
    result = fn(key)
    doc = {
        "key": key.as_dict(),
        "file": key.name(),
        **result,
        "seconds": time.time() - started,
        "threads": dict(_WORKER["threads"]),
        "pid": os.getpid(),
        "init_seconds": float(_WORKER.get("init_seconds", 0.0)),
        "peak_rss_mb": _peak_rss_mb(),
        "load_start": load_start,
        "load_end": loadavg(),
    }
    if out_dir is not None:
        atomic_write_json(Path(out_dir) / key.name(), doc)
    return doc


# -- the runner ------------------------------------------------------------------------------


class RunFileInvalid(RuntimeError):
    pass


def check_run_file(path: Path, key: RunKey) -> dict[str, Any]:
    """A kept run file: its key, one thread, lookahead passed. Anything else refuses."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if RunKey(**doc["key"]).check() != key:
        raise RunFileInvalid(f"{path.name}: its key is {doc['key']}, not {key}")
    bad = {k: v for k, v in doc.get("threads", {}).items() if str(v).strip() != "1"}
    # decisions/0078: every variable of THREAD_VARS (four since the solver's rayon pool joined the
    # guard), not a pinned count of three.
    if bad or len(doc.get("threads", {})) != len(THREAD_VARS):
        raise RunFileInvalid(f"{path.name}: not made at one thread ({doc.get('threads')})")
    if doc.get("lookahead_passed") is not True:
        raise RunFileInvalid(f"{path.name}: lookahead did not pass")
    if not np.isfinite(float(doc["net_ir"])):
        raise RunFileInvalid(f"{path.name}: net IR is not finite")
    return doc


def pending_keys(keys: Sequence[RunKey], out_dir: Path, resume: bool) -> list[RunKey]:
    """The keys still to run. Without `resume`, an existing file refuses (nothing is
    overwritten); with it, an existing file is checked and its key skipped."""
    todo = []
    for key in keys:
        path = out_dir / key.name()
        if not path.exists():
            todo.append(key)
            continue
        if not resume:
            raise FileExistsError(f"{path} exists: pass --resume to keep it and skip its key")
        check_run_file(path, key)
    return todo


class Sampler:
    """`MemAvailable` and the 1-minute load every `every` seconds, in a thread; trips under
    `floor` bytes."""

    def __init__(self, every: float = SAMPLE_SECONDS, floor: int = MEM_FLOOR_BYTES):
        self.every, self.floor = every, floor
        self.samples: list[dict[str, Any]] = []
        self.tripped = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._t0 = time.time()

    def sample(self) -> dict[str, Any]:
        mem = _meminfo_available()
        s = {
            "t": round(time.time() - self._t0, 1),
            "mem_available_gb": None if mem is None else mem / 1024**3,
            "load1": float(loadavg().split()[0]) if loadavg() != "n/a" else None,
        }
        self.samples.append(s)
        if mem is not None and mem < self.floor:
            self.tripped.set()
        return s

    def _loop(self) -> None:
        while not self._stop.wait(self.every):
            self.sample()

    def __enter__(self) -> Sampler:
        self.sample()
        self._thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        self.sample()

    def lowest_gb(self) -> float | None:
        vals = [s["mem_available_gb"] for s in self.samples if s["mem_available_gb"] is not None]
        return min(vals) if vals else None


class MemoryFloor(RuntimeError):
    pass


def run_keys(
    keys: Sequence[RunKey],
    out_dir: Path | None,
    workers: int,
    mode: str,
    sampler: Sampler | None = None,
    on_result: Callable[[dict[str, Any]], None] | None = None,
    run_fn: Callable[[tuple, str | None], dict[str, Any]] | None = None,
    on_pool: Callable[[cf.ProcessPoolExecutor], None] | None = None,
) -> list[dict[str, Any]]:
    """Run `keys` on `workers` spawned one-thread processes (0: a serial loop in this process,
    through the same initializer and run function). Results come back in key order. Stops
    (MemoryFloor) if the sampler trips; files already written are complete and kept.
    `run_fn` replaces `worker_run` (it must call it); `on_pool` is handed the pool once it
    exists (task 105's thread probe reads its worker pids)."""
    out = None if out_dir is None else str(out_dir)
    fn = worker_run if run_fn is None else run_fn
    results: dict[RunKey, dict[str, Any]] = {}
    if workers <= 0:
        worker_init(mode)
        for key in keys:
            if sampler is not None and sampler.tripped.is_set():
                raise MemoryFloor("MemAvailable fell under the floor")
            doc = fn(tuple(key), out)
            results[key] = doc
            if on_result:
                on_result(doc)
        return [results[k] for k in keys]
    ctx = mp.get_context("spawn")
    ex = cf.ProcessPoolExecutor(
        max_workers=workers, mp_context=ctx, initializer=worker_init, initargs=(mode,)
    )
    if on_pool is not None:
        on_pool(ex)
    try:
        futures = {ex.submit(fn, tuple(k), out): k for k in keys}
        pending = set(futures)
        while pending:
            done, pending = cf.wait(pending, timeout=5, return_when=cf.FIRST_COMPLETED)
            for f in done:
                doc = f.result()
                results[futures[f]] = doc
                if on_result:
                    on_result(doc)
            if sampler is not None and sampler.tripped.is_set():
                for p in list(getattr(ex, "_processes", {}).values()):
                    p.terminate()
                raise MemoryFloor("MemAvailable fell under the floor")
    finally:
        ex.shutdown(wait=True, cancel_futures=True)
    return [results[k] for k in keys]


# -- the parallel probe ----------------------------------------------------------------------


def _serial_reference(out: Path) -> dict[RunKey, float]:
    """Task 102's six serial net IRs, from `probe.json` (seed 5's twin, seed 0's twin and draws
    0 to 3)."""
    doc = json.loads((out / "probe.json").read_text(encoding="utf-8"))
    ref = {_key(REF_SEED, "twin"): float(doc["ref_net_ir"])}
    for r in doc["runs"]:
        if r["label"].startswith("(a)"):
            continue
        d = int(r["draw"])
        key = _key(PROBE_SEED, "twin") if d < 0 else _key(PROBE_SEED, "draw", d)
        ref[key] = float(r["net_ir"])
    if len(ref) != 6:
        raise ValueError(f"probe.json gives {len(ref)} serial values, not 6")
    return ref


def parallel_probe_keys(workers: int) -> list[RunKey]:
    """N runs for N workers: task 102's six, then seed 0's draws 4 to N-3."""
    if workers < 6:
        raise ValueError("the parallel probe needs at least 6 workers (the six serial runs)")
    keys = [_key(REF_SEED, "twin"), _key(PROBE_SEED, "twin")]
    keys += [_key(PROBE_SEED, "draw", d) for d in range(4)]
    keys += [_key(PROBE_SEED, "draw", d) for d in range(4, workers - 2)]
    return keys


def parallel_probe(out: Path, workers: int) -> int:
    serial = _serial_reference(out)
    report_path = out / "parallel_probe.json"
    doc = (
        json.loads(report_path.read_text(encoding="utf-8"))
        if report_path.exists()
        else {"task": "HANDOFF task 103 step 3 (decisions/0076)", "batches": {}}
    )
    earlier: dict[RunKey, float] = {}
    for n, b in doc["batches"].items():
        if int(n) == workers:
            continue
        for r in b["runs"]:
            earlier[RunKey(**r["key"])] = float(r["net_ir"])
    keys = parallel_probe_keys(workers)
    n_measure = len(measure_keys())
    print(
        f"pilot-bar2: parallel probe, {len(keys)} runs on {workers} workers (load {loadavg()})",
        flush=True,
    )
    load_before = loadavg()
    started = time.time()
    stop = None
    with tempfile.TemporaryDirectory(prefix="pilot_bar2_probe_") as tmp, Sampler() as sampler:
        try:
            docs = run_keys(
                keys,
                Path(tmp),
                workers,
                "pilot",
                sampler,
                on_result=lambda r: print(
                    f"  {r['file']}: net IR {r['net_ir']:+.12f}, {r['seconds']:.0f} s "
                    f"(solves {r['solve_seconds']:.0f} s), pid {r['pid']}",
                    flush=True,
                ),
            )
            written = sorted(p.name for p in Path(tmp).iterdir())
        except MemoryFloor:
            docs, written, stop = [], [], "memory"
    wall = time.time() - started
    load_after = loadavg()
    rows = []
    worst = 0.0
    for d in docs:
        key = RunKey(**d["key"])
        ref, src = serial.get(key), "probe.json (serial)"
        if ref is None and key in earlier:
            ref, src = earlier[key], "earlier batch"
        gap = None if ref is None else abs(float(d["net_ir"]) - ref)
        if gap is not None:
            worst = max(worst, gap)
        rows.append(
            {
                **d,
                "reference": ref,
                "reference_source": src if ref is not None else None,
                "gap": gap,
            }
        )
    lookahead_all = bool(docs) and all(bool(d["lookahead_passed"]) for d in docs)
    reproduced = bool(docs) and all(r["gap"] is None or r["gap"] <= REPRO_TOL for r in rows)
    if docs:
        mean_run = float(np.mean([d["seconds"] for d in docs]))
        prep = float(max(d["init_seconds"] for d in docs))
        rounds = math.ceil(n_measure / workers)
        wall_extra = prep + rounds * mean_run
        batch = {
            "workers": workers,
            "runs": [
                {
                    c: r.get(c)
                    for c in (
                        "key",
                        "file",
                        "net_ir",
                        "reference",
                        "reference_source",
                        "gap",
                        "seconds",
                        "solve_seconds",
                        "n_solves",
                        "realised_ic",
                        "lookahead_passed",
                        "pid",
                        "init_seconds",
                        "peak_rss_mb",
                        "threads",
                    )
                }
                for r in rows
            ],
            "run_files_written": len(written),
            "wall_seconds": wall,
            "prep_seconds_max": prep,
            "mean_run_seconds": mean_run,
            "runs_per_hour_steady": workers * 3600.0 / mean_run,
            "gain_over_serial": workers * SERIAL_SECONDS / mean_run,
            "peak_rss_mb_worker_max": float(max(d["peak_rss_mb"] for d in docs)),
            "workers_seen": len({d["pid"] for d in docs}),
            "worst_gap": worst,
            "reproduced": reproduced,
            "lookahead_passed_all": lookahead_all,
            "extrapolated_measure_runs": n_measure,
            "extrapolated_wall_hours": wall_extra / 3600.0,
        }
    else:
        batch = {"workers": workers, "runs": [], "stopped": stop, "wall_seconds": wall}
    batch.update(
        load_before=load_before,
        load_after=load_after,
        mem_available_lowest_gb=sampler.lowest_gb(),
        samples=sampler.samples,
    )
    doc["batches"][str(workers)] = batch
    doc["recommendation"] = _recommend(doc["batches"])
    out.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(doc, indent=2, default=_jsonable), encoding="utf-8")
    md = _parallel_md(doc)
    (out / "parallel_probe.md").write_text(md, encoding="utf-8")
    print(md)
    if stop == "memory":
        print("pilot-bar2: STOP, MemAvailable fell under 4 GB", flush=True)
        return 6
    if not reproduced:
        print(f"pilot-bar2: STOP, a parallel run differs from its serial value ({worst:.2e})")
        return 4
    return 0 if lookahead_all else 5


def _recommend(batches: dict[str, Any]) -> dict[str, Any]:
    ok = sorted(
        int(n)
        for n, b in batches.items()
        if b.get("runs") and b.get("reproduced") and b.get("lookahead_passed_all")
    )
    fits = [n for n in ok if batches[str(n)]["extrapolated_wall_hours"] <= WALL_TARGET_HOURS]
    if fits:
        n = fits[0]
        return {
            "workers": n,
            "why": f"the smallest N probed whose extrapolated wall is at most {WALL_TARGET_HOURS:g}"
            f" h ({batches[str(n)]['extrapolated_wall_hours']:.1f} h)",
        }
    return {
        "workers": None,
        "why": f"no N probed has an extrapolated wall at most {WALL_TARGET_HOURS:g} h: "
        + ", ".join(f"N {n}: {batches[str(n)]['extrapolated_wall_hours']:.1f} h" for n in ok),
    }


def _parallel_md(doc: dict[str, Any]) -> str:
    md = [
        "# The parallel probe (HANDOFF task 103 step 3, decisions/0076)",
        "",
        "Duration directional, planted IC 0, h 13, `IC_prior` x1, the 0070 defaults; through "
        "`run_pilot_cell` unchanged, each run in its own spawned one-thread worker; lookahead on "
        "every run. Reference: task 102's serial values (`probe.json`); a draw a batch adds is "
        "compared with the earlier batch that ran it. Planted data only; nothing in the results "
        "store; no run file kept.",
        "",
    ]
    for n in sorted(doc["batches"], key=int):
        b = doc["batches"][n]
        md += [f"## {n} workers", ""]
        if not b.get("runs"):
            md += [f"Stopped ({b.get('stopped')}); no run completed.", ""]
            continue
        md += [
            "| run | seconds | in solves (s) | net IR | reference | gap | lookahead | pid |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for r in b["runs"]:
            ref = (
                ""
                if r["reference"] is None
                else f"{r['reference']:+.12f} ({r['reference_source']})"
            )
            gap = "new" if r["gap"] is None else f"{r['gap']:.2e}"
            md.append(
                f"| `{r['file']}` | {r['seconds']:.1f} | {r['solve_seconds']:.1f} | "
                f"{r['net_ir']:+.12f} | {ref} | {gap} | "
                f"{'ok' if r['lookahead_passed'] else 'FAIL'} | {r['pid']} |"
            )
        md += [
            "",
            f"- Wall {b['wall_seconds']:.0f} s (inputs at most {b['prep_seconds_max']:.0f} s a "
            f"worker, then one run each); mean run {b['mean_run_seconds']:.1f} s under "
            f"contention, against the serial {SERIAL_SECONDS} s.",
            f"- Steady throughput {b['runs_per_hour_steady']:.1f} runs an hour; gain over serial "
            f"{b['gain_over_serial']:.2f}x; workers seen {b['workers_seen']}.",
            f"- Peak RSS a worker {b['peak_rss_mb_worker_max']:.0f} MB; lowest MemAvailable "
            f"{b['mem_available_lowest_gb']:.1f} GB; load before {b['load_before']}, after "
            f"{b['load_after']}.",
            f"- Worst gap {b['worst_gap']:.2e} (tolerance {REPRO_TOL:.0e}): "
            f"**{'reproduced' if b['reproduced'] else 'NOT reproduced'}**; lookahead on every "
            f"run: {'yes' if b['lookahead_passed_all'] else 'NO'}.",
            f"- Extrapolated wall of the {b['extrapolated_measure_runs']} runs: inputs + "
            f"ceil({b['extrapolated_measure_runs']}/{n}) x the mean run = "
            f"**{b['extrapolated_wall_hours']:.1f} h**.",
            "",
        ]
    rec = doc.get("recommendation", {})
    md += [
        "## Recommendation for task 105",
        "",
        f"- Workers: **{rec.get('workers')}**; {rec.get('why')}.",
        "",
    ]
    return "\n".join(md)


# -- the thread probe (HANDOFF task 105; decisions/0048, 0076) -------------------------------

POOL_VARS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "RAYON_NUM_THREADS",
    "POLARS_MAX_THREADS",
    "NUMEXPR_NUM_THREADS",
    "NUMBA_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
)
THREAD_SAMPLE_SECONDS = 2.0
CPU_ONE_CORE = 1.2  # task 105 (i): CPU over wall above this is more than one core
TASK103_PARALLEL_SECONDS = 139.6  # task 103's mean run at 8 workers (parallel_probe.json)
# Thread-name patterns a library gives its own pool's threads (evidence for answer (ii)).
KNOWN_POOLS = (
    ("rayon", "a Rust rayon pool (RAYON_NUM_THREADS)"),
    ("polars", "polars (POLARS_MAX_THREADS)"),
    ("openblas", "OpenBLAS (OPENBLAS_NUM_THREADS)"),
    ("gomp", "GNU OpenMP (OMP_NUM_THREADS)"),
    ("omp", "OpenMP (OMP_NUM_THREADS)"),
    ("mkl", "MKL (MKL_NUM_THREADS)"),
    ("numba", "numba (NUMBA_NUM_THREADS)"),
    ("tokio", "a Rust tokio runtime"),
    ("jemalloc", "jemalloc's background thread"),
)


class ProcStat(NamedTuple):
    comm: str
    state: str
    utime: int  # clock ticks
    stime: int


def parse_proc_stat(line: str) -> ProcStat:
    """A `/proc/<pid>[/task/<tid>]/stat` line. `comm` sits in parentheses and may itself hold
    spaces or parentheses, so it ends at the last `)`; the fields after it are split on spaces
    (state is field 3, utime 14, stime 15, as proc(5) numbers them)."""
    left, right = line.index("("), line.rindex(")")
    rest = line[right + 1 :].split()
    if len(rest) < 13:
        raise ValueError(f"not a /proc stat line: {line[:80]!r}")
    return ProcStat(line[left + 1 : right], rest[0], int(rest[11]), int(rest[12]))


_NUMBERED = re.compile(r"^(.*?[-_ .:#/])(\d+)$")


def thread_group(name: str, main: bool = False) -> str:
    """A thread name grouped: a number appended after a separator becomes `#`
    (`rayon-worker-3` -> `rayon-worker-#`); a bare trailing digit is kept (`python3`). The
    process's main thread (tid == pid) is marked `(main)`."""
    m = _NUMBERED.match(name)
    group = f"{m.group(1)}#" if m and m.group(1).strip("-_ .:#/") else name
    return f"{group} (main)" if main else group


def pool_of(group: str) -> str | None:
    g = group.lower()
    for pattern, library in KNOWN_POOLS:
        if pattern in g:
            return library
    return None


def _clk_tck() -> int:
    return int(os.sysconf("SC_CLK_TCK"))


def _process_age_seconds() -> float | None:
    """Seconds since this process started (/proc/uptime less its stat starttime)."""
    try:
        uptime = float(Path("/proc/uptime").read_text().split()[0])
        line = Path("/proc/self/stat").read_text()
        start = int(line[line.rindex(")") + 1 :].split()[19])
    except (OSError, ValueError, IndexError):
        return None
    return uptime - start / _clk_tck()


def _cpu_self() -> float:
    ru = resource.getrusage(resource.RUSAGE_SELF)  # every thread of this process
    return ru.ru_utime + ru.ru_stime


def _threadpool_info() -> Any:
    try:
        import threadpoolctl
    except ImportError:
        return "threadpoolctl does not import"
    try:
        info = threadpoolctl.threadpool_info()
    except Exception as exc:  # report, do not fail a run on a diagnostic
        return f"threadpool_info() raised {type(exc).__name__}: {exc}"
    # a library's path from `site-packages/` on: no home directory in a committed report
    return [
        {k: (str(v).split("site-packages/")[-1] if k == "filepath" else v) for k, v in d.items()}
        for d in info
    ]


POOL_MARKERS = (*POOL_VARS, "rayon-core", "faer")


def pool_libraries(maps_text: str, read: Callable[[str], bytes] | None = None) -> dict[str, list]:
    """For each shared object mapped in a process (`/proc/<pid>/maps` text), the pool markers
    (pool variable names, `rayon-core`, `faer`) its bytes contain. Library code, not data."""
    paths = sorted(
        {
            line.split(None, 5)[5].strip()
            for line in maps_text.splitlines()
            if len(line.split(None, 5)) == 6 and ".so" in line.rsplit("/", 1)[-1]
        }
    )
    read = read or (lambda p: Path(p).read_bytes())
    found = {}
    for p in paths:
        try:
            blob = read(p)
        except OSError:
            continue
        hits = [m for m in POOL_MARKERS if m.encode() in blob]
        if hits:
            found[p.split("site-packages/")[-1]] = hits
    return found


def thread_probe_run(key: tuple, out_dir: str | None) -> dict[str, Any]:
    """`worker_run` with the process's CPU seconds around it; the first run in a worker also
    records its pool variables, its thread count before any solve and what it spent before
    (imports and inputs), and after it the pool markers of its mapped libraries."""
    first = "probe_init" not in _WORKER
    cpu0 = _cpu_self()
    if first:
        _WORKER["probe_init"] = {
            "init_cpu_seconds": cpu0,
            "init_wall_seconds": _process_age_seconds(),
            "threads_before_first_run": len(os.listdir("/proc/self/task")),
            "pool_vars": {v: os.environ.get(v, "unset") for v in POOL_VARS},
        }
    doc = worker_run(key, out_dir)
    doc.update(
        cpu_seconds=_cpu_self() - cpu0,
        first_run_in_worker=first,
        threads_at_end=len(os.listdir("/proc/self/task")),
        threadpools=_threadpool_info(),
        **_WORKER["probe_init"],
    )
    if first:  # after the run's timing, so the scan costs it nothing
        doc["pool_libraries"] = pool_libraries(Path("/proc/self/maps").read_text())
    return doc


class ThreadSampler(Sampler):
    """`Sampler` every 2 s, plus, for each worker pid `pids()` returns: every thread's `comm`,
    state and utime + stime, the process's total CPU, and the load."""

    def __init__(self, pids: Callable[[], list[int]], every: float = THREAD_SAMPLE_SECONDS):
        super().__init__(every=every)
        self.pids = pids
        self.tick = 1.0 / _clk_tck()
        self.threads: dict[tuple[int, int], dict[str, Any]] = {}
        self.procs: dict[int, dict[str, Any]] = {}
        self.states: list[dict[str, Any]] = []

    def sample(self) -> dict[str, Any]:
        s = super().sample()
        try:
            pids = list(self.pids())
        except RuntimeError:  # the pool's dict changed under us: next tick
            pids = []
        count = {"R": 0, "D": 0, "threads": 0}
        for pid in pids:
            base = Path(f"/proc/{pid}")
            try:
                proc = parse_proc_stat((base / "stat").read_text())
                tids = [int(t) for t in os.listdir(base / "task")]
            except (OSError, ValueError):
                continue
            p = self.procs.setdefault(pid, {"max_threads": 0})
            p["cpu_seconds"] = (proc.utime + proc.stime) * self.tick
            p["max_threads"] = max(p["max_threads"], len(tids))
            for tid in tids:
                try:
                    comm = (base / "task" / str(tid) / "comm").read_text().strip()
                    st = parse_proc_stat((base / "task" / str(tid) / "stat").read_text())
                except (OSError, ValueError):
                    continue
                t = self.threads.setdefault(
                    (pid, tid), {"name": comm, "main": tid == pid, "n": 0, "R": 0, "D": 0}
                )
                t["name"] = comm
                t["cpu_seconds"] = (st.utime + st.stime) * self.tick
                t["n"] += 1
                if st.state in ("R", "D"):
                    t[st.state] += 1
                    count[st.state] += 1
                count["threads"] += 1
        self.states.append({"t": s["t"], "load1": s["load1"], **count})
        return s


def thread_table(threads: dict[tuple[int, int], dict[str, Any]]) -> list[dict[str, Any]]:
    """Per thread-name group: threads per process, CPU seconds, the share of samples in R and
    in D. Sorted by CPU seconds."""
    groups: dict[str, dict[str, Any]] = {}
    for (pid, _tid), t in threads.items():
        g = groups.setdefault(
            thread_group(t["name"], t["main"]),
            {"per_pid": {}, "cpu_seconds": 0.0, "n": 0, "R": 0, "D": 0},
        )
        g["per_pid"][pid] = g["per_pid"].get(pid, 0) + 1
        g["cpu_seconds"] += float(t.get("cpu_seconds", 0.0))
        for c in ("n", "R", "D"):
            g[c] += int(t[c])
    rows = []
    for name, g in groups.items():
        per = list(g["per_pid"].values())
        rows.append(
            {
                "group": name,
                "processes": len(per),
                "threads_per_process_mean": float(np.mean(per)),
                "threads_per_process_max": int(max(per)),
                "cpu_seconds": g["cpu_seconds"],
                "share_R": g["R"] / g["n"] if g["n"] else 0.0,
                "share_D": g["D"] / g["n"] if g["n"] else 0.0,
                "library": pool_of(name),
            }
        )
    return sorted(rows, key=lambda r: -r["cpu_seconds"])


def _thread_batch(label: str, workers: int, keys: list[RunKey], refs) -> dict[str, Any]:
    box: dict[str, Any] = {}

    def pids() -> list[int]:
        ex = box.get("ex")
        procs = getattr(ex, "_processes", None) if ex is not None else None
        return list(procs or {})

    print(
        f"pilot-bar2: thread probe, batch {label}: {len(keys)} runs on {workers} workers "
        f"(load {loadavg()})",
        flush=True,
    )
    load_before = loadavg()
    started = time.time()
    stop = None
    with ThreadSampler(pids) as sampler:
        try:
            docs = run_keys(
                keys,
                None,
                workers,
                "pilot",
                sampler,
                on_result=lambda r: print(
                    f"  {r['file']}: net IR {r['net_ir']:+.12f}, {r['seconds']:.0f} s, CPU "
                    f"{r['cpu_seconds']:.0f} s, pid {r['pid']}",
                    flush=True,
                ),
                run_fn=thread_probe_run,
                on_pool=lambda ex: box.__setitem__("ex", ex),
            )
        except MemoryFloor:
            docs, stop = [], "memory"
    wall = time.time() - started
    load_after = loadavg()
    runs = []
    for d in docs:
        key = RunKey(**d["key"])
        checked = is_checked(key)
        # An unchecked draw (8 and up, task 108) has no reference; a value an earlier probe
        # happened to make for it is shown beside it for information, never as a pass.
        ref, src = refs[key] if checked else (None, None)
        seen = refs.get(key) if not checked else None
        runs.append(
            {
                "file": d["file"],
                "pid": d["pid"],
                "net_ir": d["net_ir"],
                "checked": checked,
                "reference": ref,
                "reference_source": src,
                "gap": abs(float(d["net_ir"]) - ref) if checked else None,
                "earlier_value": seen[0] if seen else None,
                "earlier_source": seen[1] if seen else None,
                "earlier_gap": abs(float(d["net_ir"]) - seen[0]) if seen else None,
                "seconds": d["seconds"],
                "cpu_seconds": d["cpu_seconds"],
                "cpu_over_wall": d["cpu_seconds"] / d["seconds"],
                "solve_seconds": d["solve_seconds"],
                "lookahead_passed": d["lookahead_passed"],
                "threads_at_end": d["threads_at_end"],
                "threads": d["threads"],
            }
        )
    per_worker = []
    for pid in sorted({d["pid"] for d in docs}):
        mine = [d for d in docs if d["pid"] == pid]
        init_cpu = float(mine[0]["init_cpu_seconds"])
        init_wall = mine[0]["init_wall_seconds"]
        run_cpu = sum(d["cpu_seconds"] for d in mine)
        run_wall = sum(d["seconds"] for d in mine)
        per_worker.append(
            {
                "pid": pid,
                "runs": len(mine),
                "run_cpu_seconds": run_cpu,
                "run_wall_seconds": run_wall,
                "cpu_over_wall_runs": run_cpu / run_wall,
                "init_cpu_seconds": init_cpu,
                "init_wall_seconds": init_wall,
                "cpu_over_wall_with_inputs": (
                    (init_cpu + run_cpu) / (init_wall + run_wall) if init_wall else None
                ),
                "proc_cpu_seconds_sampled": sampler.procs.get(pid, {}).get("cpu_seconds"),
                "max_threads": sampler.procs.get(pid, {}).get("max_threads"),
                "threads_before_first_run": mine[0]["threads_before_first_run"],
                "pool_libraries": mine[0].get("pool_libraries"),
                "pool_vars": mine[0]["pool_vars"],
                "threadpools": mine[0]["threadpools"],
            }
        )
    loads = [s["load1"] for s in sampler.samples if s["load1"] is not None]
    states = sampler.states
    return {
        "label": label,
        "workers": workers,
        "stopped": stop,
        "wall_seconds": wall,
        "load_before": load_before,
        "load_peak": max(loads) if loads else None,
        "load_after": load_after,
        "mem_available_lowest_gb": sampler.lowest_gb(),
        "runs": runs,
        "per_worker": per_worker,
        "thread_table": thread_table(sampler.threads),
        "threads_seen": len(sampler.threads),
        "mean_threads_R": float(np.mean([s["R"] for s in states])) if states else None,
        "mean_threads_D": float(np.mean([s["D"] for s in states])) if states else None,
        "max_threads_R": max((s["R"] for s in states), default=None),
        "state_samples": states,
    }


def thread_probe_refs(out: Path) -> dict[RunKey, tuple[float, str]]:
    """The reference net IRs: task 102's six (`probe.json`), then the draws task 103's batches
    ran (`parallel_probe.json`)."""
    refs = {k: (v, "probe.json") for k, v in _serial_reference(out).items()}
    doc = json.loads((out / "parallel_probe.json").read_text(encoding="utf-8"))
    for n in sorted(doc["batches"], key=int):
        for r in doc["batches"][n].get("runs", []):
            refs.setdefault(RunKey(**r["key"]), (float(r["net_ir"]), f"parallel_probe.json, {n}w"))
    return refs


CHECKED_DRAWS = 8  # task 108: draws 0 to 7 have a reference; 8 and up are unchecked timings


def is_checked(key: RunKey) -> bool:
    """A run compared with a reference: the twins, and draws 0 to CHECKED_DRAWS - 1 (task 108)."""
    return key.kind != "draw" or int(key.d) < CHECKED_DRAWS


def thread_probe_batches(workers_p: int = 8) -> list[tuple[str, int, list[RunKey]]]:
    """Batch S (two twins, one worker) and batch P (seed 0's draws 0 to workers_p - 1 on
    workers_p workers; task 108's `--workers-p`, default 8 as task 105 ran it)."""
    if workers_p < 1:
        raise ValueError(f"--workers-p must be >= 1, not {workers_p}")
    return [
        ("S", 1, [_key(PROBE_SEED, "twin"), _key(REF_SEED, "twin")]),
        ("P", int(workers_p), [_key(PROBE_SEED, "draw", d) for d in range(int(workers_p))]),
    ]


def thread_answers(batches: list[dict[str, Any]]) -> dict[str, Any]:
    """Answers (i) to (iv) of task 105, as measurements."""
    ratios = [w["cpu_over_wall_runs"] for b in batches for w in b["per_worker"]]
    multi = bool(ratios) and max(ratios) > CPU_ONE_CORE
    fields = ("group", "cpu_seconds", "threads_per_process_max", "share_R", "share_D", "library")
    extra = [
        {"batch": b["label"], **{k: r[k] for k in fields}}
        for b in batches
        for r in b["thread_table"]
        if not r["group"].endswith("(main)") and r["cpu_seconds"] > 0
    ]
    main_cpu = sum(
        r["cpu_seconds"]
        for b in batches
        for r in b["thread_table"]
        if r["group"].endswith("(main)")
    )
    other_cpu = sum(e["cpu_seconds"] for e in extra)
    serial = next((b for b in batches if b["label"] == "S"), None)
    return {
        "i_more_than_one_core": multi,
        "i_cpu_over_wall_range": [min(ratios), max(ratios)] if ratios else None,
        "ii_threads_with_cpu_besides_main": extra,
        "ii_cpu_main_seconds": main_cpu,
        "ii_cpu_other_threads_seconds": other_cpu,
        "iii_mean_threads_R": {b["label"]: b["mean_threads_R"] for b in batches},
        "iii_mean_threads_D": {b["label"]: b["mean_threads_D"] for b in batches},
        "iii_workers": {b["label"]: b["workers"] for b in batches},
        "iv_serial_seconds": [r["seconds"] for r in serial["runs"]] if serial else None,
        "iv_task102_serial_seconds": SERIAL_SECONDS,
        "iv_task103_parallel_seconds": TASK103_PARALLEL_SECONDS,
    }


def _thread_md(doc: dict[str, Any]) -> str:
    md = [
        "# The thread probe (HANDOFF task 105, decisions/0048, 0076)",
        "",
        "Duration directional, planted IC 0, h 13, the 0070 defaults; through `run_pilot_cell` "
        "unchanged, in spawned one-thread workers (task 103's runner). The parent read "
        f"`/proc/<pid>/task/*/{{comm,stat}}` and `/proc/loadavg` every {THREAD_SAMPLE_SECONDS:g} "
        "s; a run's CPU is `getrusage(RUSAGE_SELF)` (all threads of the worker) around it. "
        "Names, counts, seconds and net IRs only; planted data; nothing in the results store; no "
        "run file kept.",
        "",
    ]
    for b in doc["batches"]:
        md += [f"## Batch {b['label']}, {b['workers']} worker(s)", ""]
        if b["stopped"]:
            md += [f"Stopped ({b['stopped']}).", ""]
            continue
        md += [
            "| run | pid | seconds | CPU (s) | CPU/wall | net IR | reference | gap | lookahead |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for r in b["runs"]:
            if r.get("checked", True):
                ref = f"{r['reference']:+.12f} ({r['reference_source']})"
                gap = f"{r['gap']:.2e}"
            elif r.get("earlier_value") is not None:
                ref = (
                    f"unchecked; an earlier value {r['earlier_value']:+.12f} "
                    f"({r['earlier_source']}), not a reference"
                )
                gap = f"({r['earlier_gap']:.2e})"
            else:
                ref, gap = "unchecked (no reference)", "n/a"
            md.append(
                f"| `{r['file']}` | {r['pid']} | {r['seconds']:.1f} | {r['cpu_seconds']:.1f} | "
                f"{r['cpu_over_wall']:.3f} | {r['net_ir']:+.12f} | {ref} | {gap} | "
                f"{'ok' if r['lookahead_passed'] else 'FAIL'} |"
            )
        md += [
            "",
            f"- Wall {b['wall_seconds']:.0f} s. Load 1-min before {b['load_before'].split()[0]}, "
            f"peak {b['load_peak']}, after {b['load_after'].split()[0]}. Lowest MemAvailable "
            f"{b['mem_available_lowest_gb']:.1f} GB.",
            f"- Threads of the workers in state R, mean over samples {b['mean_threads_R']:.2f} "
            f"(max {b['max_threads_R']}); in D {b['mean_threads_D']:.2f}. Threads seen "
            f"{b['threads_seen']}.",
            "",
            "| worker pid | runs | CPU/wall, runs | CPU/wall, with inputs | run CPU (s) | run wall "
            "(s) | inputs CPU (s) | inputs wall (s) | threads before first run | max threads |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for w in b["per_worker"]:
            incl = w["cpu_over_wall_with_inputs"]
            md.append(
                f"| {w['pid']} | {w['runs']} | {w['cpu_over_wall_runs']:.3f} | "
                f"{'n/a' if incl is None else f'{incl:.3f}'} | {w['run_cpu_seconds']:.1f} | "
                f"{w['run_wall_seconds']:.1f} | {w['init_cpu_seconds']:.1f} | "
                f"{(w['init_wall_seconds'] or 0):.1f} | {w['threads_before_first_run']} | "
                f"{w['max_threads']} |"
            )
        md += [
            "",
            "| thread name (grouped) | processes | threads a process (mean, max) | CPU (s) | "
            "share R | share D | known pool |",
            "|---|---|---|---|---|---|---|",
        ]
        for r in b["thread_table"]:
            md.append(
                f"| `{r['group']}` | {r['processes']} | {r['threads_per_process_mean']:.1f}, "
                f"{r['threads_per_process_max']} | {r['cpu_seconds']:.1f} | {r['share_R']:.1%} | "
                f"{r['share_D']:.1%} | {r['library'] or ''} |"
            )
        md.append("")
    w0 = next((w for b in doc["batches"] for w in b["per_worker"]), None)
    if w0 is not None:
        md += [
            "## A worker's pool variables and `threadpool_info()`",
            "",
            "```",
            json.dumps(w0["pool_vars"], indent=1),
            json.dumps(w0["threadpools"], indent=1, default=str),
            "```",
            "",
            "Shared objects mapped in that worker whose bytes hold a pool marker "
            f"({', '.join(f'`{m}`' for m in POOL_MARKERS)}):",
            "",
            *[
                f"- `{lib}`: {', '.join(f'`{m}`' for m in hits)}"
                for lib, hits in (w0.get("pool_libraries") or {}).items()
            ],
            "",
        ]
    a = doc["answers"]
    rng = a["i_cpu_over_wall_range"]
    md += [
        "## Answers (measurements only)",
        "",
        f"- (i) More than one core a run (CPU/wall above {CPU_ONE_CORE})? "
        f"**{'yes' if a['i_more_than_one_core'] else 'no'}**; per-worker CPU/wall over its runs "
        f"from {rng[0]:.3f} to {rng[1]:.3f}."
        if rng
        else "- (i) no run completed.",
        f"- (ii) CPU seconds in main threads {a['ii_cpu_main_seconds']:.1f}; in every other "
        f"thread {a['ii_cpu_other_threads_seconds']:.1f}. Other threads with CPU: "
        + (
            "; ".join(
                f"batch {e['batch']} `{e['group']}` {e['cpu_seconds']:.1f} s "
                f"(up to {e['threads_per_process_max']} a process, R {e['share_R']:.0%}"
                f"{', ' + e['library'] if e['library'] else ''})"
                for e in a["ii_threads_with_cpu_besides_main"]
            )
            or "none"
        )
        + ".",
        "- (iii) Mean threads of the workers in R: "
        + ", ".join(f"batch {k} {v:.2f}" for k, v in a["iii_mean_threads_R"].items())
        + "; in D: "
        + ", ".join(f"batch {k} {v:.2f}" for k, v in a["iii_mean_threads_D"].items())
        + " (against the load in the batch lines above).",
        "- (iv) A quiet serial run: "
        + ", ".join(f"{s:.1f} s" for s in (a["iv_serial_seconds"] or []))
        + f"; task 102's serial {SERIAL_SECONDS} s; task 103's 8-worker mean "
        f"{TASK103_PARALLEL_SECONDS} s.",
        "",
    ]
    return "\n".join(md)


def thread_probe(out: Path, out_name: str = "thread_probe", workers_p: int = 8) -> int:
    """Task 105's probe; task 108 adds `out_name` (the report's file stem) and `workers_p`
    (batch P's worker count and draws). Defaults reproduce task 105's run."""
    if not out_name or Path(out_name).name != out_name or out_name.startswith("."):
        raise ValueError(f"--out-name is a plain file stem, not {out_name!r}")
    refs = thread_probe_refs(out)
    started = time.time()
    batches = []
    for label, workers, keys in thread_probe_batches(workers_p):
        missing = [k.name() for k in keys if is_checked(k) and k not in refs]
        if missing:
            raise KeyError(f"no reference net IR for {missing}")
        b = _thread_batch(label, workers, keys, refs)
        batches.append(b)
        if b["stopped"]:
            break
    runs = [r for b in batches for r in b["runs"]]
    checked = [r for r in runs if r["checked"]]
    worst = max((r["gap"] for r in checked), default=float("nan"))
    reproduced = bool(checked) and all(r["gap"] <= REPRO_TOL for r in checked)
    lookahead_all = bool(runs) and all(bool(r["lookahead_passed"]) for r in runs)
    doc = {
        "task": "HANDOFF task 105 (decisions/0048, 0076); options of task 108 (decisions/0078)",
        "out_name": out_name,
        "workers_p": int(workers_p),
        "runs_checked": len(checked),
        "runs_unchecked": len(runs) - len(checked),
        "batches": batches,
        "worst_gap": worst,
        "reproduced": reproduced,
        "lookahead_passed_all": lookahead_all,
        "answers": thread_answers([b for b in batches if not b["stopped"]]),
        "seconds": time.time() - started,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{out_name}.json").write_text(
        json.dumps(doc, indent=2, default=_jsonable), encoding="utf-8"
    )
    md = _thread_md(doc)
    (out / f"{out_name}.md").write_text(md, encoding="utf-8")
    print(md)
    if any(b["stopped"] == "memory" for b in batches):
        print("pilot-bar2: STOP, MemAvailable fell under 4 GB", flush=True)
        return 6
    if not reproduced:
        print(f"pilot-bar2: STOP, a run differs from its reference ({worst:.2e})", flush=True)
        return 4
    return 0 if lookahead_all else 5


# -- the measurement and its report ----------------------------------------------------------


def measure(runs_dir: Path, workers: int, resume: bool, k: int) -> int:
    keys = measure_keys(k)
    todo = pending_keys(keys, runs_dir, resume)
    print(
        f"pilot-bar2: measure, {len(keys)} runs, {len(keys) - len(todo)} kept, {len(todo)} to "
        f"run on {workers} workers (load {loadavg()})",
        flush=True,
    )
    failed = []

    def note(r: dict[str, Any]) -> None:
        if not r["lookahead_passed"]:
            failed.append(r["file"])
        print(
            f"  {r['file']}: net IR {r['net_ir']:+.10f}, {r['seconds']:.0f} s, "
            f"lookahead {'ok' if r['lookahead_passed'] else 'FAIL'}",
            flush=True,
        )

    with Sampler() as sampler:
        try:
            run_keys(todo, runs_dir, workers, "pilot", sampler, on_result=note)
        except MemoryFloor:
            print("pilot-bar2: STOP, MemAvailable fell under 4 GB (resume with --resume)")
            return 6
    if failed:
        print(f"pilot-bar2: lookahead failed on {len(failed)} runs: {failed[:5]}")
        return 5
    return 0


# -- task 101 (revision note 1; decisions/0072 owner ruling of 2026-12-07) -------------------
# The draws for seeds 15 to 19 (500 runs), exactly as `--part measure` ran seeds 0 to 14's, and
# seed 0's twin re-run against `probe.json` (task 113's `installed_solvers` cache is neutral for
# this runner); then the (b1) table on 20 seeds. Reports under results/pilot_a3/.

A3_DIR = Path("results/pilot_a3")
EXTEND_SEEDS = tuple(range(15, 20))
TWENTY_SEEDS = tuple(range(20))
TASK106_COUNTS = {"false_passes_full_bar2": 1, "bar1_only_count": 6}  # seeds 0 to 14 (task 106)


def extend_keys(k: int = 100) -> list[RunKey]:
    """Seeds 15 to 19 x draws 0 to k-1, the same keys `measure_keys` uses for seeds 0 to 14."""
    return [_key(s, "draw", d) for s in EXTEND_SEEDS for d in range(k)]


def twin_check_key() -> RunKey:
    return _key(PROBE_SEED, "twin")


def extend_run(key: tuple, out_dir: str | None) -> dict[str, Any]:
    """`worker_run`, except that seed 0's twin (the reproduction check) writes no file: its run
    file from task 106 is kept as it is."""
    keep_out = None if RunKey(*key) == twin_check_key() else out_dir
    return worker_run(key, keep_out)


def probe_twin_net_ir(out: Path = OUT_DIR) -> float:
    """Seed 0's twin as `probe.json` records it (task 102), the reference of the twin check."""
    return float(json.loads((out / "probe.json").read_text(encoding="utf-8"))["twin_net_ir"])


def measure_extend(runs_dir: Path, workers: int, resume: bool, k: int, report_dir: Path) -> int:
    """Step 1 of task 101: the 500 draws (refusing to overwrite a run file without --resume)
    and seed 0's twin, run first, compared with `probe.json` to 1e-9 (exit 4 above it)."""
    keys = extend_keys(k)
    todo = pending_keys(keys, runs_dir, resume)
    twin_key = twin_check_key()
    want = probe_twin_net_ir(runs_dir.parent)
    print(
        f"pilot-bar2: measure-extend, {len(keys)} draws, {len(keys) - len(todo)} kept, "
        f"{len(todo)} to run, plus seed 0's twin check, on {workers} workers (load {loadavg()})",
        flush=True,
    )
    failed: list[str] = []
    started = time.time()
    t_start = time.strftime("%Y-%m-%dT%H:%M:%S")

    def note(r: dict[str, Any]) -> None:
        if not r["lookahead_passed"]:
            failed.append(r["file"])
        print(
            f"  {r['file']}: net IR {r['net_ir']:+.10f}, {r['seconds']:.0f} s, "
            f"lookahead {'ok' if r['lookahead_passed'] else 'FAIL'}",
            flush=True,
        )

    stop = None
    docs: list[dict[str, Any]] = []
    with Sampler() as sampler:
        try:
            docs = run_keys(
                [twin_key, *todo], runs_dir, workers, "pilot", sampler, note, run_fn=extend_run
            )
        except MemoryFloor:
            stop = "memory"
    wall = time.time() - started
    twin = next((d for d in docs if RunKey(**d["key"]) == twin_key), None)
    gap = None if twin is None else abs(float(twin["net_ir"]) - want)
    draws = [d for d in docs if RunKey(**d["key"]) != twin_key]
    seen_hours: set[int] = set()  # the first sample of each hour, and the last
    record = []
    for s in sampler.samples:
        h = int(s["t"] // 3600)
        if h not in seen_hours:
            seen_hours.add(h)
            record.append(s)
    if sampler.samples and sampler.samples[-1] not in record:
        record.append(sampler.samples[-1])
    summary = {
        "task": "HANDOFF task 101 step 1 (revision note 1; decisions/0072, 0076)",
        "seeds": list(EXTEND_SEEDS),
        "draws_per_seed": k,
        "workers": workers,
        "resume": resume,
        "started": t_start,
        "wall_seconds": round(wall, 1),
        "draws_planned": len(keys),
        "draws_run_now": len(draws),
        "draws_kept": len(keys) - len(todo),
        "mean_run_seconds": float(np.mean([d["seconds"] for d in draws])) if draws else None,
        "lookahead_failed": failed,
        "stopped": stop,
        "twin_check": {
            "key": twin_key.name(),
            "reference": "results/pilot_bar2/probe.json twin_net_ir",
            "reference_net_ir": want,
            "net_ir": None if twin is None else float(twin["net_ir"]),
            "gap": gap,
            "tolerance": REPRO_TOL,
            "reproduced": gap is not None and gap <= REPRO_TOL,
        },
        "threads": THREADS,
        "load_memory_record": record,
        "mem_available_lowest_gb": sampler.lowest_gb(),
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "draws_15_19.json").write_text(
        json.dumps(summary, indent=2, default=_jsonable), encoding="utf-8"
    )
    tc = summary["twin_check"]
    md = [
        "# Task 101 step 1: the block-shuffle draws for seeds 15 to 19",
        "",
        "Duration directional, planted IC 0, h 13, `IC_prior` x1, the 0070 defaults; draws 0 to "
        f"{k - 1} of seeds 15 to 19 through the runner of `--part measure` (keys `_key(s, 'draw', "
        "d)`, `null_shuffle_rng(s, d)`, one-thread spawned workers, the 4 GB floor). Run files in "
        "`results/pilot_bar2/runs/`. Planted data only.",
        "",
        f"- Workers {workers}; wall {wall:.0f} s ({wall / 3600:.2f} h); draws run now "
        f"{len(draws)}, kept {summary['draws_kept']}; mean run "
        + (f"{summary['mean_run_seconds']:.1f} s." if draws else "n/a."),
        f"- Lookahead failures: {len(failed)}. Stopped: {stop or 'no'}.",
        "- Seed 0's twin (no file written): net IR "
        + ("n/a" if tc["net_ir"] is None else f"{tc['net_ir']:+.16f}")
        + f"; `probe.json` {want:+.16f}; gap "
        + ("n/a" if gap is None else f"{gap:.2e}")
        + f" (tolerance {REPRO_TOL:.0e}): **{'reproduced' if tc['reproduced'] else 'NOT reproduced'}**.",
        "",
        "| t (s) | MemAvailable (GB) | load 1-min |",
        "|---|---|---|",
        *[
            f"| {s['t']:.0f} | "
            + ("n/a" if s["mem_available_gb"] is None else f"{s['mem_available_gb']:.1f}")
            + f" | {s['load1']} |"
            for s in record
        ],
        "",
    ]
    (report_dir / "draws_15_19.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    if stop == "memory":
        print("pilot-bar2: STOP, MemAvailable fell under 4 GB (resume with --resume)")
        return 6
    if failed:
        print(f"pilot-bar2: lookahead failed on {len(failed)} runs: {failed[:5]}")
        return 5
    if not tc["reproduced"]:
        print(f"pilot-bar2: STOP, seed 0's twin differs from probe.json ({gap})")
        return 4
    return 0


def recorded_live_twin(run_id: str = TASK99_RUN, seeds: Sequence[int] = RECORDED_SEEDS):
    """Seeds 5 to 14's live and twin net IRs from task 99's cells (post-97); lookahead checked."""
    cells = pd.read_csv(AUDIT_DIR / run_id / "cells.csv")
    out = {}
    for s in seeds:
        for kind, baseline in (("live", False), ("twin", True)):
            key = pilot.PilotCell(MEASURE_EXPRESSION, 0.0, s, baseline=baseline).key()
            row = cells.loc[cells["key"] == key]
            if len(row) != 1:
                raise KeyError(f"{run_id}: {key} is not one row")
            if "lookahead_passed" in row and not bool(row["lookahead_passed"].iloc[0]):
                raise RunFileInvalid(f"{run_id}: {key} failed lookahead")
            out[_key(s, kind)] = float(row["net_ir"].iloc[0])
    return out


class MissingRuns(RuntimeError):
    pass


def bar2_table(
    runs_dir: Path,
    params,
    recorded: dict[RunKey, float],
    seeds: Sequence[int] = tuple(range(MEASURE_SEEDS)),
    k: int = 100,
) -> list[dict[str, Any]]:
    """Per IC 0 run: t, its k null rows and the gate's decision (design (i), (ii)). Refuses
    while any key is missing."""
    need, missing = {}, []
    for s in seeds:
        for kind in ("live", "twin"):
            key = _key(s, kind)
            if key not in recorded:
                need[key] = runs_dir / key.name()
        for d in range(k):
            key = _key(s, "draw", d)
            need[key] = runs_dir / key.name()
    missing = [p.name for p in need.values() if not p.exists()]
    if missing:
        raise MissingRuns(
            f"{len(missing)} of {len(need)} run files are missing, e.g. {missing[:3]}"
        )
    values = {key: float(check_run_file(p, key)["net_ir"]) for key, p in need.items()}
    values.update(recorded)
    rows = []
    for s in seeds:
        live, twin = values[_key(s, "live")], values[_key(s, "twin")]
        draws = [values[_key(s, "draw", d)] for d in range(k)]
        v = bar2_verdict(live, twin, draws, params)
        nulls = null_rows(draws, twin)[:, 0]
        rows.append(
            {
                "seed": int(s),
                "live_twin_source": "recorded" if _key(s, "live") in recorded else "run files",
                "twin_net_ir": twin,
                **v,
                "draws_reaching_live": int(np.sum(np.asarray(draws) >= live)),
                "null_mean": float(nulls.mean()),
                "null_min": float(nulls.min()),
                "null_max": float(nulls.max()),
                "null_rows": [float(x) for x in nulls],
            }
        )
    return rows


def report(out: Path, runs_dir: Path, params, k: int) -> int:
    try:
        rows = bar2_table(runs_dir, params, recorded_live_twin(), k=k)
    except MissingRuns as exc:
        print(f"pilot-bar2: refusing to report: {exc}")
        return 3
    n = len(rows)
    false_passes = sum(r["false_pass"] for r in rows)
    bar1_only = sum(r["bar1"] for r in rows)
    summary = {
        "task": "HANDOFF task 103 / 105 (decisions/0072, 0076)",
        "runs": n,
        "draws_per_run": k,
        "false_passes_full_bar2": int(false_passes),
        "bar1_only_count": int(bar1_only),
        "gate_g": rows[0]["gate_g"],
        "rows": rows,
    }
    md = [
        "# The (b1) measurement under the full bar 2 (the report)",
        "",
        "Duration directional, planted IC 0, h 13, `IC_prior` x1, the 0070 defaults. Each IC 0 "
        "run is its own one-test search (design (ii)): `t` = net IR(live) - net IR(twin), null "
        f"rows = each of {k} block-shuffle draws' net IR - the twin's (design (i)), "
        f"`stats.multiple_testing.gate` at g {rows[0]['gate_g']}. Seeds 5 to 14's live and twin "
        f"net IRs are task 99's (`{TASK99_RUN}`, post-97); seeds 0 to 4's are re-run. A false "
        "pass is bar 1 and excess > 0 and the gate's rejection. No reading against (b1)'s 10%: "
        "that is the owner's.",
        "",
        f"**False passes under bar 1 and the full bar 2: {false_passes} of {n}.** "
        f"Beside it, bar 1 alone: {bar1_only} of {n}.",
        "",
        "| seed | net IR | twin | t | draws >= live | gate p | rejected | excess > 0 | bar 1 | "
        "false pass | source |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        md.append(
            f"| {r['seed']} | {r['net_ir']:+.6f} | {r['twin_net_ir']:+.6f} | "
            f"{r['net_ir_excess']:+.6f} | {r['draws_reaching_live']} | "
            f"{r['gate_p_adjusted']:.3f} | {r['gate_rejected']} | {r['net_ir_excess'] > 0} | "
            f"{r['bar1']} | {r['false_pass']} | {r['live_twin_source']} |"
        )
    out.mkdir(parents=True, exist_ok=True)
    (out / "measure.json").write_text(
        json.dumps(summary, indent=2, default=_jsonable), encoding="utf-8"
    )
    (out / "measure.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


def twenty_seed_recorded(a3_run: str) -> dict[RunKey, float]:
    """The recorded live and twin net IRs of the 20-seed table: seeds 5 to 14 from task 99's
    cells (as task 106 read them), seeds 15 to 19 from task 101's phase2-pilot-a3 run's cells.
    Seeds 0 to 4's come from run files, as in task 106."""
    recorded = recorded_live_twin(TASK99_RUN, RECORDED_SEEDS)
    recorded.update(recorded_live_twin(a3_run, EXTEND_SEEDS))
    return recorded


def counts(rows: Sequence[dict[str, Any]]) -> dict[str, int]:
    return {
        "false_passes_full_bar2": int(sum(r["false_pass"] for r in rows)),
        "bar1_only_count": int(sum(r["bar1"] for r in rows)),
    }


def report20(report_dir: Path, runs_dir: Path, params, k: int, a3_run: str, out: Path) -> int:
    """Step 3 of task 101: the (b1) table on 20 seeds. Refuses (3) while a key is missing; exit
    7 if seeds 0 to 14's counts differ from task 106's (1 and 6, and `measure.json`)."""
    try:
        rows = bar2_table(runs_dir, params, twenty_seed_recorded(a3_run), TWENTY_SEEDS, k)
    except MissingRuns as exc:
        print(f"pilot-bar2: refusing to report: {exc}")
        return 3
    first15 = counts([r for r in rows if r["seed"] < MEASURE_SEEDS])
    measured = json.loads((out / "measure.json").read_text(encoding="utf-8"))
    task106 = {c: int(measured[c]) for c in TASK106_COUNTS}
    same = first15 == TASK106_COUNTS == task106
    all20 = counts(rows)
    last5 = counts([r for r in rows if r["seed"] in EXTEND_SEEDS])
    for r in rows:
        if r["seed"] in EXTEND_SEEDS:
            r["live_twin_source"] = f"recorded ({a3_run})"
        elif r["live_twin_source"] == "recorded":
            r["live_twin_source"] = f"recorded ({TASK99_RUN})"
    summary = {
        "task": "HANDOFF task 101 step 3 (revision note 1; decisions/0072, 0076)",
        "a3_run": a3_run,
        "task99_run": TASK99_RUN,
        "runs": len(rows),
        "draws_per_run": k,
        "gate_g": rows[0]["gate_g"],
        **all20,
        "seeds_0_14": first15,
        "seeds_0_14_task106": task106,
        "seeds_0_14_equal_task106": same,
        "seeds_15_19": last5,
        "rows": rows,
    }
    n = len(rows)
    md = [
        "# The (b1) measurement under the full bar 2, on 20 seeds (HANDOFF task 101 step 3)",
        "",
        "Duration directional, planted IC 0, h 13, `IC_prior` x1, the 0070 defaults. Each IC 0 "
        "run is its own one-test search: `t` = net IR(live) - net IR(twin), null rows = each of "
        f"{k} block-shuffle draws' net IR - the twin's, `stats.multiple_testing.gate` at g "
        f"{rows[0]['gate_g']}. Seeds 0 to 4's live and twin from run files, seeds 5 to 14's from "
        f"`{TASK99_RUN}` (as task 106), seeds 15 to 19's from `{a3_run}` (this task's grid); "
        "every seed's draws from `results/pilot_bar2/runs/`. A false pass is bar 1 and excess > "
        "0 and the gate's rejection. Arithmetic only: no reading against (b1)'s 10% or (a2) "
        "(the owner's).",
        "",
        f"**False passes under bar 1 and the full bar 2: {all20['false_passes_full_bar2']} of "
        f"{n}.** Beside it, bar 1 alone: {all20['bar1_only_count']} of {n}.",
        "",
        f"- Seeds 0 to 14: {first15['false_passes_full_bar2']} and {first15['bar1_only_count']} "
        f"(task 106: {task106['false_passes_full_bar2']} and {task106['bar1_only_count']}): "
        f"**{'equal' if same else 'NOT equal'}**.",
        f"- Seeds 15 to 19: {last5['false_passes_full_bar2']} and {last5['bar1_only_count']}.",
        "",
        "| seed | net IR | twin | t | draws >= live | gate p | rejected | excess > 0 | bar 1 | "
        "false pass | source |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        md.append(
            f"| {r['seed']} | {r['net_ir']:+.6f} | {r['twin_net_ir']:+.6f} | "
            f"{r['net_ir_excess']:+.6f} | {r['draws_reaching_live']} | "
            f"{r['gate_p_adjusted']:.3f} | {r['gate_rejected']} | {r['net_ir_excess'] > 0} | "
            f"{r['bar1']} | {r['false_pass']} | {r['live_twin_source']} |"
        )
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "bar2_20.json").write_text(
        json.dumps(summary, indent=2, default=_jsonable), encoding="utf-8"
    )
    (report_dir / "bar2_20.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    if not same:
        print("pilot-bar2: STOP, seeds 0 to 14's counts differ from task 106's")
        return 7
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument(
        "--part",
        choices=(
            "probe",
            "parallel-probe",
            "thread-probe",
            "measure",
            "report",
            "measure-extend",
            "report20",
        ),
        default="probe",
    )
    # Task 101: --part measure-extend (seeds 15-19's draws, seed 0's twin check) and --part
    # report20 --a3-run <id> (the (b1) table on 20 seeds); both report under --report-dir.
    ap.add_argument("--report-dir", default=str(A3_DIR))
    ap.add_argument("--a3-run", default=None, help="the phase2-pilot-a3 run id (--part report20)")
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--resume", action="store_true")
    # Task 108: two options of --part thread-probe only; the defaults are task 105's run.
    ap.add_argument("--out-name", default="thread_probe")
    ap.add_argument("--workers-p", type=int, default=8)
    args = ap.parse_args(argv)
    if args.part != "thread-probe" and (args.out_name != "thread_probe" or args.workers_p != 8):
        ap.error("--out-name and --workers-p belong to --part thread-probe only")
    if args.workers_p < 1:
        ap.error("--workers-p needs N >= 1")

    from signal_lab.params import get_params

    params = get_params()
    out = Path(args.out)
    k = int(params.require("vetoes.multiple_testing")["min_shuffles"])
    if args.part == "probe":
        return probe(params, out)
    if args.part == "thread-probe":
        return thread_probe(out, args.out_name, args.workers_p)
    if args.part in ("parallel-probe", "measure", "measure-extend") and args.workers < 1:
        ap.error(f"--part {args.part} needs --workers N (N >= 1)")
    if args.part == "parallel-probe":
        return parallel_probe(out, args.workers)
    if args.part == "measure":
        return measure(out / "runs", args.workers, args.resume, k)
    if args.part == "measure-extend":
        return measure_extend(out / "runs", args.workers, args.resume, k, Path(args.report_dir))
    if args.part == "report20":
        if not args.a3_run:
            ap.error("--part report20 needs --a3-run <the phase2-pilot-a3 run id>")
        return report20(Path(args.report_dir), out / "runs", params, k, args.a3_run, out)
    return report(out, out / "runs", params, k)


if __name__ == "__main__":
    sys.exit(main())
