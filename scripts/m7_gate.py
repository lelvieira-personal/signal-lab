"""
M7's reproduction gate (decisions/0077 Q5): the four cells of the pilot's acceptance run
(`results/audit/A-20261120-171852`, decisions/0074), seed 15, region cross-sectional, IC 0.35 and
IC 0, each with its block-shuffled baseline twin, must reproduce their recorded `net_ir` to 1e-9.

`--part extract` (HANDOFF task 107, M7-1): the four cells through `audit.pilot.run_pilot_cell` on
the run inputs moved into `harness.phase2_inputs`. Planted data only; nothing is written to the
leaderboard store. Writes `results/m7/gate_extract.md` and `.json`: the four values, their gaps,
the seconds, the load before and after, and the settings `phase2_run_setup` resolves.

Run through `make m7-gate ARGS="--part extract"` (one thread, decisions/0048 and 0078).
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--part", choices=("extract",), required=True)
    ap.add_argument("--out", default=str(OUT_DIR))
    args = ap.parse_args(argv)

    from signal_lab.params import get_params

    return extract(get_params(), Path(args.out))


if __name__ == "__main__":
    sys.exit(main())
