"""
The reader for the lab's own Bloomberg pulls, and the Excel comparison
(decisions/0080 (d), (e); HANDOFF task 125). Hand-made folders in `tmp_path`.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO_ROOT / "scripts")]

import bbg_compare  # noqa: E402
import bbg_pull  # noqa: E402

from signal_lab.loaders import bbg_pulled  # noqa: E402
from signal_lab.loaders.holdout import HoldoutViolation, holdout_start  # noqa: E402

SENTINEL = 7.654321


def _rows(n=3):
    return [
        {
            "security": "A Index",
            "field": "PX_LAST",
            "date": f"2019-01-0{i + 2}",
            "value": SENTINEL + i,
        }
        for i in range(n)
    ] + [{"security": "B Index", "field": "PX_LAST", "date": "2019-01-02", "value": 2.5}]


def _write(tmp_path, rows=None):
    request = {
        "request_id": "BBG-2027-0001",
        "securities": ["A Index", "B Index"],
        "fields": ["PX_LAST"],
    }
    sdk = {"host": "localhost", "port": 8194}
    now = datetime(2027, 1, 5, tzinfo=UTC)
    folder, manifest, _ = bbg_pull.write_pull(
        _rows() if rows is None else rows,
        request,
        "0" * 64,
        Path("decisions/0099-x.md"),
        sdk,
        tmp_path / "pulls",
        tmp_path / "log.csv",
        "P-20270105T000000Z",
        now,
        now,
        tmp_path,
    )
    return folder, manifest


def _frame(rows):
    f = pd.DataFrame(rows).rename(columns={"security": "ticker"})
    f["date"] = pd.to_datetime(f["date"])
    return f[["date", "ticker", "field", "value"]]


def test_read_pull_round_trip(tmp_path):
    folder, manifest = _write(tmp_path)
    frame, read_manifest = bbg_pulled.read_pull(folder)
    assert len(frame) == 4
    assert read_manifest["values_sha256"] == manifest["values_sha256"]
    assert bbg_pulled.canonical_values_sha256(frame) == manifest["values_sha256"]
    wide = bbg_pulled.wide(frame, "PX_LAST")
    assert list(wide.columns) == ["A Index", "B Index"]
    assert wide.loc["2019-01-02", "A Index"] == SENTINEL
    assert pd.isna(wide.loc["2019-01-03", "B Index"])  # a gap stays a gap


def test_read_pull_refuses_changed_file(tmp_path):
    folder, _ = _write(tmp_path)
    path = folder / "values.csv"
    path.write_bytes(path.read_bytes().replace(b"2.5", b"2.6"))
    with pytest.raises(bbg_pulled.RawFileChanged):
        bbg_pulled.read_pull(folder)


def test_read_pull_refuses_holdout_date(tmp_path):
    folder, manifest = _write(tmp_path)
    rows = _frame(_rows())
    bad = pd.concat(
        [
            rows,
            _frame(
                [
                    {
                        "security": "A Index",
                        "field": "PX_LAST",
                        "date": holdout_start().date().isoformat(),
                        "value": 1.0,
                    }
                ]
            ),
        ]
    )
    text = "date,ticker,field,value\n" + "".join(
        f"{d.date().isoformat()},{t},{f},{float(v)!r}\n"
        for d, t, f, v in zip(bad["date"], bad["ticker"], bad["field"], bad["value"], strict=True)
    )
    (folder / "values.csv").write_bytes(text.encode())
    manifest["file_sha256"] = bbg_pulled.file_sha256(folder / "values.csv")
    manifest["values_sha256"] = bbg_pulled.canonical_values_sha256(bad)
    import json

    (folder / "pull_manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(HoldoutViolation):
        bbg_pulled.read_pull(folder)


def test_canonical_hash_is_order_free():
    f = _frame(_rows())
    shuffled = f.sample(frac=1.0, random_state=1).reset_index(drop=True)
    assert bbg_pulled.canonical_values_sha256(f) == bbg_pulled.canonical_values_sha256(shuffled)
    changed = f.copy()
    changed.loc[0, "value"] += 1e-6
    assert bbg_pulled.canonical_values_sha256(f) != bbg_pulled.canonical_values_sha256(changed)


def test_equal_and_different(capsys):
    a = _frame(_rows())
    b = a.copy()
    same = bbg_compare.compare(a, b)
    assert same["hashes_equal"] and same["differ_at_all"] == 0 and same["only_in_pull"] == 0
    b.loc[0, "value"] += 0.5
    diff = bbg_compare.compare(a, b)
    assert not diff["hashes_equal"]
    assert diff["differ_at_all"] == 1 and diff["differ_over_tol"] == 1
    extra = pd.concat(
        [
            a,
            _frame(
                [{"security": "A Index", "field": "PX_LAST", "date": "2019-01-12", "value": 3.0}]
            ),
        ]
    )
    weekend = bbg_compare.compare(a, extra)
    assert weekend["only_in_excel"] == 1 and weekend["first_dates_only_in_excel"] == ["2019-01-12"]
    text = bbg_compare.render(diff)
    assert "7.65" not in text and "hashes equal: False" in text
    assert str(SENTINEL) not in capsys.readouterr().out
