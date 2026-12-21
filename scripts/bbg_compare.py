#!/usr/bin/env python3
"""
The first-use check of a Bloomberg pull (decisions/0080 (d), decisions/0071 (c)).
Run by the owner on the laptop, after pulling one request both ways:

    make bbg-compare REQUEST=BBG-2027-0001 EXCEL=<file name>

`EXCEL` is the Excel BDH pull saved in the long layout `date,ticker,field,value`
(CSV) under the Bloomberg raw folder; `REQUEST` is the request id, whose newest
pull is compared (or name one with `--pull-id`). Prints counts, dates and hashes,
never a value: rows per ticker and field each way, first and last date each way,
dates in one and not the other (counts, first five dates), both `values_sha256`
and whether they are equal, and when not, the count of shared dates whose values
differ by more than 1e-9 relative and the count that differ at all.

Blank values in the Excel file (Fill=B) are missing rows, as in the pull.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import _bootstrap  # noqa: F401

REL_TOL = 1e-9


def load_excel_long(path: Path):
    import pandas as pd

    frame = pd.read_csv(path, dtype={"ticker": str, "field": str})
    frame["date"] = pd.to_datetime(frame["date"])
    frame["value"] = pd.to_numeric(frame["value"], errors="coerce")
    return frame.dropna(subset=["value"])[["date", "ticker", "field", "value"]].reset_index(
        drop=True
    )


def compare(pulled, excel) -> dict:
    """Counts and hashes only. Both frames are long: date, ticker, field, value."""
    from signal_lab.loaders.bbg_pulled import canonical_values_sha256

    def summary(frame):
        g = frame.groupby(["ticker", "field"])["date"]
        return {
            f"{t}|{f}": (int(len(d)), str(d.min().date()), str(d.max().date())) for (t, f), d in g
        }

    out = {"pulled": summary(pulled), "excel": summary(excel)}
    out["values_sha256_pulled"] = canonical_values_sha256(pulled)
    out["values_sha256_excel"] = canonical_values_sha256(excel)
    out["hashes_equal"] = out["values_sha256_pulled"] == out["values_sha256_excel"]

    key = ["ticker", "field", "date"]
    merged = pulled.merge(excel, on=key, how="outer", suffixes=("_p", "_e"), indicator=True)
    only_p = merged[merged["_merge"] == "left_only"]
    only_e = merged[merged["_merge"] == "right_only"]
    out["only_in_pull"] = int(len(only_p))
    out["only_in_excel"] = int(len(only_e))
    out["first_dates_only_in_pull"] = sorted({d.date().isoformat() for d in only_p["date"]})[:5]
    out["first_dates_only_in_excel"] = sorted({d.date().isoformat() for d in only_e["date"]})[:5]
    both = merged[merged["_merge"] == "both"]
    diff = (both["value_p"] - both["value_e"]).abs()
    scale = both[["value_p", "value_e"]].abs().max(axis=1)
    out["shared_dates"] = int(len(both))
    out["differ_at_all"] = int((diff > 0).sum())
    out["differ_over_tol"] = int((diff > REL_TOL * scale.where(scale > 0, 1.0)).sum())
    return out


def newest_pull(pulls_root: Path, request_id: str, pull_id: str | None = None) -> Path:
    base = Path(pulls_root) / request_id
    if pull_id:
        return base / pull_id
    pulls = sorted(p for p in base.glob("P-*") if p.is_dir())
    if not pulls:
        raise SystemExit(f"no pull found for {request_id}")
    return pulls[-1]


def render(result: dict) -> str:
    lines = []
    for side in ("pulled", "excel"):
        lines.append(f"{side}: rows, first date, last date per ticker|field")
        for key, (n, first, last) in sorted(result[side].items()):
            lines.append(f"  {key}: {n} rows, {first} to {last}")
    lines.append(
        f"dates only in the pull: {result['only_in_pull']} (first: {result['first_dates_only_in_pull']})"
    )
    lines.append(
        f"dates only in the excel file: {result['only_in_excel']} "
        f"(first: {result['first_dates_only_in_excel']})"
    )
    lines.append(f"values_sha256 pulled {result['values_sha256_pulled'][:16]}")
    lines.append(f"values_sha256 excel  {result['values_sha256_excel'][:16]}")
    lines.append(f"hashes equal: {result['hashes_equal']}")
    if not result["hashes_equal"]:
        lines.append(
            f"shared dates {result['shared_dates']}: differ at all {result['differ_at_all']}, "
            f"over 1e-9 relative {result['differ_over_tol']}"
        )
    return "\n".join(lines)


def main(argv=None, repo_root: Path | None = None, params=None) -> int:
    from signal_lab.loaders import bbg_pulled
    from signal_lab.params import get_params

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, help="the request id")
    parser.add_argument("--excel", required=True, help="file name under the Bloomberg raw folder")
    parser.add_argument("--pull-id", default=None)
    args = parser.parse_args(argv)

    repo_root = Path(repo_root) if repo_root else _bootstrap.REPO_ROOT
    params = params or get_params()
    sdk_dir = params.require("data_sources.sources.bloomberg.sdk.pulls_dir")
    raw_dir = params.require("data_sources.sources.bloomberg.path")
    pull_dir = newest_pull(repo_root / sdk_dir, args.request, args.pull_id)
    excel_path = Path(args.excel)
    if not excel_path.is_absolute():
        excel_path = repo_root / raw_dir / args.excel
    pulled, _manifest = bbg_pulled.read_pull(pull_dir, params)
    excel = load_excel_long(excel_path)
    from signal_lab.loaders.holdout import enforce_holdout

    enforce_holdout(excel["date"], params, what="excel comparison file")
    print(f"comparing pull {pull_dir.name} of {args.request} with {excel_path.name}")
    print(render(compare(pulled, excel)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
