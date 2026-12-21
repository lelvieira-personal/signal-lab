"""
The JPMaQS probe report (HANDOFF task 121). Every frame here is hand-made in
`tmp_path`; no vendor data is read.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO_ROOT / "scripts")]

import jpmaqs_probe_report as script  # noqa: E402

from signal_lab.loaders.jpmaqs import file_sha256  # noqa: E402

SENTINEL = 7.654321
DAYS = pd.bdate_range("2010-01-04", periods=120)


def _rows(cid: str, xcat: str, values: pd.Series, lag: int = 0, grading: int = 1) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cid": cid,
            "xcat": xcat,
            "real_date": values.index,
            "value": values.to_numpy(),
            "grading": float(grading),
            "eop_lag": float(lag),
        }
    )


def _write_pull(root: Path, pull_id: str, qdf: pd.DataFrame) -> Path:
    d = root / pull_id
    d.mkdir(parents=True)
    qdf.to_parquet(d / "qdf.parquet")
    manifest = {
        "pull_id": pull_id,
        "call_shape": "tickers=",
        "macrosynergy_version": "0.0-test",
        "sha256": file_sha256(d / "qdf.parquet"),
        "tickers": sorted((qdf["cid"] + "_" + qdf["xcat"]).unique()),
    }
    (d / "pull_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return d


def _request(tmp_path: Path, tickers: list[str]) -> Path:
    p = tmp_path / "request.txt"
    p.write_text("# test\n" + "\n".join(tickers) + "\n", encoding="utf-8")
    return p


def _run(tmp_path, tickers, capsys, probe_root=None, held_root=None):
    out = tmp_path / "out"
    rc = script.main(
        [
            "--probe-root",
            str(probe_root or tmp_path / "probe"),
            "--held-root",
            str(held_root or tmp_path / "held"),
            "--request",
            str(_request(tmp_path, tickers)),
            "--out-dir",
            str(out),
        ]  # fmt: skip
    )
    return rc, out, capsys.readouterr().out


def _identity_qdf(x_shift=None, sign=1.0) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    x = pd.Series(rng.normal(size=len(DAYS)), index=DAYS)
    ry = pd.Series(rng.normal(size=len(DAYS)), index=DAYS)
    x_in_d = x if x_shift is None else x.set_axis(x.index + x_shift)
    x_in_d = x_in_d[x_in_d.index.isin(DAYS)]
    rr = ry.loc[x_in_d.index] + sign * x_in_d
    other = pd.Series(rng.normal(size=len(DAYS)), index=DAYS)
    return pd.concat(
        [
            _rows("USD", "EQCRR_NSA", rr),
            _rows("USD", "EQCRY_NSA", ry),
            _rows("USD", "INFE1Y_JA", x),
            _rows("USD", "INFE2Y_JA", other),
        ]
    )


IDENT = ["USD_EQCRR_NSA", "USD_EQCRY_NSA", "USD_INFE1Y_JA", "USD_INFE2Y_JA"]


def test_no_probe_exits_2_and_writes_nothing(tmp_path, capsys):
    rc, out, stdout = _run(tmp_path, IDENT, capsys)
    assert rc == 2
    assert "probe: none" in stdout
    assert not out.exists()


def test_coverage_and_longest_gap(tmp_path, capsys):
    s = pd.Series(np.arange(len(DAYS), dtype=float), index=DAYS)
    hole = s.drop(DAYS[40:60])  # twenty business days, four weeks
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", _rows("USD", "CTOT_NSA_PI", hole))
    rc, out, _ = _run(tmp_path, ["USD_CTOT_NSA_PI"], capsys)
    assert rc == 0
    row = json.loads((out / "report.json").read_text())["per_ticker"][0]
    assert row["present"] and row["rows"] == 100
    assert row["longest_gap_bdays"] == 20
    assert row["weekly_coverage"] < 1.0
    assert row["grade_1"] == 100 and row["grade_3"] == 0


def test_identity_exact_and_sign(tmp_path, capsys):
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", _identity_qdf(sign=-1.0))
    rc, out, stdout = _run(tmp_path, IDENT, capsys)
    assert rc == 0
    best = json.loads((out / "report.json").read_text())["identity"][0]["best"]
    assert best["candidate"] == "INFE1Y_JA" and best["lag"] == "lag0"
    assert best["sign"] == "d+X" and best["exact"] is True
    assert "not exact" not in stdout.split("best INFE1Y_JA")[1].split("\n")[0]


def test_identity_finds_one_week_lag(tmp_path, capsys):
    _write_pull(
        tmp_path / "probe",
        "P-20261201T000000Z",
        _identity_qdf(x_shift=pd.Timedelta(days=7)),
    )
    rc, out, _ = _run(tmp_path, IDENT, capsys)
    assert rc == 0
    best = json.loads((out / "report.json").read_text())["identity"][0]["best"]
    assert best["lag"] == "lag1w" and best["sign"] == "d-X" and best["exact"] is True


def test_revisions_counts_planted_difference(tmp_path, capsys):
    base = pd.Series(np.linspace(1.0, 2.0, len(DAYS)), index=DAYS)
    revised = base.copy()
    revised.iloc[10] += 0.5
    revised = revised.drop(DAYS[-1])
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", _rows("USD", "RIR_NSA", revised))
    _write_pull(tmp_path / "held", "P-20260101T000000Z", _rows("USD", "RIR_NSA", base))
    rc, out, _ = _run(tmp_path, ["USD_RIR_NSA"], capsys)
    assert rc == 0
    rev = json.loads((out / "report.json").read_text())["revisions"][0]
    assert rev["differing_dates"] == 1
    assert rev["first_differing_date"] == rev["last_differing_date"] == str(DAYS[10].date())
    assert rev["held_only_dates"] == 1 and rev["probe_only_dates"] == 0


def test_no_value_in_any_output_and_cross_product_dropped(tmp_path, capsys):
    s = pd.Series(SENTINEL, index=DAYS)
    qdf = pd.concat(
        [
            _rows("USD", "CTOT_NSA_PI", s),
            _rows("EUR", "CTOT_NSA_PI", s),  # in the cross product, not requested
        ]
    )
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", qdf)
    _write_pull(tmp_path / "held", "P-20260101T000000Z", qdf)
    rc, out, stdout = _run(tmp_path, ["USD_CTOT_NSA_PI"], capsys)
    assert rc == 0
    assert "EUR_CTOT_NSA_PI" not in stdout
    totals = json.loads((out / "report.json").read_text())["totals"]
    assert totals["tickers_present"] == 1 and totals["rows_valued"] == len(DAYS)
    for text in (stdout, (out / "report.md").read_text(), (out / "report.json").read_text()):
        assert "7.654321" not in text
