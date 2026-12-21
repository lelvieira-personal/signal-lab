"""
The reader for the lab's own Bloomberg pulls (decisions/0080 (d), HANDOFF task 125).

`scripts/bbg_pull.py` writes one shape always: `values.csv` (long layout
`date,ticker,field,value`) and `pull_manifest.json`, in a folder
`<pulls_dir>/<request_id>/<pull_id>/`. This module reads it back, checks both
hashes and the holdout, and hands out a wide frame for one field.

Not wired into `BloombergLoader`: no pulled file exists, and wiring without a
file would be untested code on a number-making path. The first load task that
uses a pull adds a manifest row and calls `read_pull` for it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from signal_lab.loaders.holdout import enforce_holdout
from signal_lab.params import Params

VALUES_NAME = "values.csv"
MANIFEST_NAME = "pull_manifest.json"
COLUMNS = ["date", "ticker", "field", "value"]


class RawFileChanged(RuntimeError):
    """A pulled file no longer matches the hash its manifest recorded."""


def file_sha256(path: Path | str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_values_sha256(long_frame: pd.DataFrame) -> str:
    """
    SHA-256 over the UTF-8 lines `ticker\\tfield\\tdate\\trepr(float(value))\\n`, sorted.

    Defined on the data, not on a file, so an Excel copy with the same values
    hashes the same. The puller and the comparison both call this function.
    """
    lines = sorted(
        f"{t}\t{f}\t{pd.Timestamp(d).date().isoformat()}\t{float(v)!r}\n"
        for d, t, f, v in zip(
            long_frame["date"],
            long_frame["ticker"],
            long_frame["field"],
            long_frame["value"],
            strict=True,
        )
    )
    digest = hashlib.sha256()
    for line in lines:
        digest.update(line.encode("utf-8"))
    return digest.hexdigest()


def read_pull(folder: Path | str, params: Params | None = None) -> tuple[pd.DataFrame, dict]:
    """Read a pull folder; refuse a changed file or a holdout date."""
    folder = Path(folder)
    manifest = json.loads((folder / MANIFEST_NAME).read_text(encoding="utf-8"))
    values = folder / VALUES_NAME
    if file_sha256(values) != manifest["file_sha256"]:
        raise RawFileChanged(f"{values} changed since the pull wrote it (file_sha256 differs)")
    frame = pd.read_csv(values, dtype={"ticker": str, "field": str})
    frame["date"] = pd.to_datetime(frame["date"])
    frame["value"] = frame["value"].astype(float)
    frame = frame[COLUMNS]
    if canonical_values_sha256(frame) != manifest["values_sha256"]:
        raise RawFileChanged(f"{values}: the recomputed values_sha256 differs from the manifest")
    enforce_holdout(frame["date"], params, what=f"bbg pull {folder.name}")
    return frame, manifest


def wide(long_frame: pd.DataFrame, field: str) -> pd.DataFrame:
    """Dates by tickers for one field, ready for the loader's invariant functions."""
    sub = long_frame[long_frame["field"] == field]
    out = sub.pivot(index="date", columns="ticker", values="value").sort_index()
    out.columns.name = None
    out.index.name = None
    return out
