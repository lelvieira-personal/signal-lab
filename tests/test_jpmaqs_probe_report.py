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


def _write_pull(root: Path, pull_id: str, qdf: pd.DataFrame, tickers=None) -> Path:
    d = root / pull_id
    d.mkdir(parents=True)
    qdf.to_parquet(d / "qdf.parquet")
    manifest = {
        "pull_id": pull_id,
        "call_shape": "tickers=",
        "macrosynergy_version": "0.0-test",
        "sha256": file_sha256(d / "qdf.parquet"),
        "tickers": sorted(tickers or (qdf["cid"] + "_" + qdf["xcat"]).unique()),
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


def _pulls(out: Path) -> list[dict]:
    return json.loads((out / "report.json").read_text())["pulls"]


def _report(out: Path) -> dict:
    return json.loads((out / "report.json").read_text())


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
    row = _pulls(out)[0]["per_ticker"][0]
    assert row["present"] and row["rows"] == 100
    assert row["longest_gap_bdays"] == 20
    assert row["weekly_coverage"] < 1.0
    assert row["grades"] == {"1.0": 100} and row["rows_grade_ge_3"] == 0


def test_identity_exact_and_sign(tmp_path, capsys):
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", _identity_qdf(sign=-1.0))
    rc, out, stdout = _run(tmp_path, IDENT, capsys)
    assert rc == 0
    best = _pulls(out)[0]["identity"][0]["best"]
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
    best = _pulls(out)[0]["identity"][0]["best"]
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
    rev = _pulls(out)[0]["revisions"][0]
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
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", qdf, tickers=["USD_CTOT_NSA_PI"])
    _write_pull(tmp_path / "held", "P-20260101T000000Z", qdf)
    rc, out, stdout = _run(tmp_path, ["USD_CTOT_NSA_PI"], capsys)
    assert rc == 0
    assert "EUR_CTOT_NSA_PI" not in stdout
    totals = _pulls(out)[0]["totals"]
    assert totals["tickers_present"] == 1 and totals["rows_valued"] == len(DAYS)
    for text in (stdout, (out / "report.md").read_text(), (out / "report.json").read_text()):
        assert "7.654321" not in text


# ---- HANDOFF task 123: every pull, exact grades, section (e) ----------------------------


def _rebuild_qdf(cid: str, x_cid: str, shift=None, r_start: int = 30, seed: int = 2):
    """n, X and r = n - X (X optionally entering a week late), r starting at DAYS[r_start]."""
    rng = np.random.default_rng(seed)
    n = pd.Series(rng.normal(size=len(DAYS)), index=DAYS)
    x = pd.Series(rng.normal(size=len(DAYS)), index=DAYS)
    x_in_r = x if shift is None else x.set_axis(x.index + shift)
    common = DAYS[r_start:].intersection(x_in_r.index)
    r = n.loc[common] - x_in_r.loc[common]
    return pd.concat(
        [
            _rows(cid, "GB05YYLD_NSA", n),
            _rows(x_cid, "INFE5Y_JA", x),
            _rows(cid, "GB05YRYLD_NSA", r),
        ]
    )


def _rebuild_tickers(cid: str, x_cid: str) -> list[str]:
    return [f"{cid}_GB05YYLD_NSA", f"{cid}_GB05YRYLD_NSA", f"{x_cid}_INFE5Y_JA"]


def _entry(out: Path, cid: str) -> dict:
    return next(e for e in _report(out)["rebuild_5y"] if e["cid"] == cid)


def test_two_pulls_are_each_reported_with_their_own_tickers(tmp_path, capsys):
    s = pd.Series(np.arange(len(DAYS), dtype=float), index=DAYS)
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", _rows("USD", "CTOT_NSA_PI", s))
    _write_pull(tmp_path / "probe", "P-20261202T000000Z", _rows("USD", "RIR_NSA", s))
    rc, out, stdout = _run(tmp_path, [], capsys)
    assert rc == 0
    rep = _report(out)
    assert rep["pulls_read"] == ["P-20261201T000000Z", "P-20261202T000000Z"]
    assert [p["pull_id"] for p in rep["pulls"]] == rep["pulls_read"]
    assert [r["ticker"] for r in rep["pulls"][0]["per_ticker"]] == ["USD_CTOT_NSA_PI"]
    assert [r["ticker"] for r in rep["pulls"][1]["per_ticker"]] == ["USD_RIR_NSA"]
    assert "# Pull P-20261201T000000Z" in stdout and "# Pull P-20261202T000000Z" in stdout


def test_grade_values_are_listed_exactly_and_grade_3_rows_counted(tmp_path, capsys):
    s = pd.Series(np.arange(len(DAYS), dtype=float), index=DAYS)
    parts = [
        _rows("USD", "CTOT_NSA_PI", s.iloc[:60], grading=1),
        _rows("USD", "CTOT_NSA_PI", s.iloc[60:100], grading=1.25),
        _rows("USD", "CTOT_NSA_PI", s.iloc[100:], grading=3.5),
    ]
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", pd.concat(parts))
    rc, out, stdout = _run(tmp_path, ["USD_CTOT_NSA_PI"], capsys)
    assert rc == 0
    row = _pulls(out)[0]["per_ticker"][0]
    assert row["grades"] == {"1.0": 60, "1.25": 40, "3.5": 20}
    assert row["rows_grade_ge_3"] == 20
    assert "1.0:60; 1.25:40; 3.5:20" in stdout


def test_the_rebuild_is_exact_starts_earlier_and_counts_the_added_weeks(tmp_path, capsys):
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", _rebuild_qdf("GBP", "GBP"))
    rc, out, _ = _run(tmp_path, [], capsys)
    assert rc == 0
    e = _entry(out, "GBP")
    assert e["identity"]["best"]["lag"] == "lag0"
    assert e["identity"]["best"]["share_le_0.01"] == 1.0 and e["identity"]["best"]["exact"]
    assert e["rebuilt"]["first"] == str(DAYS[0].date())
    assert e["r"]["first"] == str(DAYS[30].date())
    assert e["weeks_added_before_r"] == 6  # DAYS[0] is a Monday; DAYS[30] opens the 7th week
    assert e["rebuilt_before_r"]["weekly_coverage"] == 1.0


def test_the_rebuild_finds_a_planted_one_week_lag(tmp_path, capsys):
    qdf = _rebuild_qdf("JPY", "JPY", shift=pd.Timedelta(days=7))
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", qdf)
    rc, out, _ = _run(tmp_path, [], capsys)
    assert rc == 0
    best = _entry(out, "JPY")["identity"]["best"]
    assert best["lag"] == "lag1w" and best["exact"] is True


def test_dem_uses_the_euro_expectation_and_reports_the_other_two(tmp_path, capsys):
    other = pd.concat(
        [
            _rows(c, "INFE5Y_JA", pd.Series(np.random.default_rng(k).normal(size=len(DAYS)), DAYS))
            for k, c in ((7, "USD"), (8, "GBP"))
        ]
    )
    qdf = pd.concat([_rebuild_qdf("DEM", "EUR"), other])
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", qdf)
    rc, out, _ = _run(tmp_path, [], capsys)
    assert rc == 0
    e = _entry(out, "DEM")
    assert e["x_ticker"] == "EUR_INFE5Y_JA" and e["identity"]["best"]["exact"] is True
    assert set(e["dem_other_expectations"]) == {"USD_INFE5Y_JA", "GBP_INFE5Y_JA"}
    for st in e["dem_other_expectations"].values():
        assert st["best"]["exact"] is False


def test_the_newest_pull_wins_a_ticker_held_by_two(tmp_path, capsys):
    good = _rebuild_qdf("USD", "USD")
    is_r = good["xcat"] == "GB05YRYLD_NSA"
    right_r, rest = good.loc[is_r], good.loc[~is_r]
    wrong_r = right_r.assign(value=right_r["value"] + 1.0)
    # run 1: the older pull holds n, X and a wrong r; the newer holds the right r only
    _write_pull(tmp_path / "a" / "probe", "P-20261201T000000Z", pd.concat([rest, wrong_r]))
    _write_pull(tmp_path / "a" / "probe", "P-20261202T000000Z", right_r)
    rc, out, _ = _run(tmp_path / "a", [], capsys)
    assert rc == 0
    assert _entry(out, "USD")["identity"]["best"]["exact"] is True
    # run 2: the right r is the older one and the wrong r the newer, so the wrong one wins
    _write_pull(tmp_path / "b" / "probe", "P-20261201T000000Z", right_r)
    _write_pull(tmp_path / "b" / "probe", "P-20261202T000000Z", pd.concat([rest, wrong_r]))
    rc, out, _ = _run(tmp_path / "b", [], capsys)
    assert rc == 0
    assert _entry(out, "USD")["identity"]["best"]["exact"] is False


def test_no_value_appears_in_section_e_output(tmp_path, capsys):
    s = pd.Series(SENTINEL, index=DAYS)
    qdf = pd.concat(
        [
            _rows("GBP", "GB05YYLD_NSA", s + 1.0),
            _rows("GBP", "INFE5Y_JA", s),
            _rows("GBP", "GB05YRYLD_NSA", s),
        ]
    )
    _write_pull(tmp_path / "probe", "P-20261201T000000Z", qdf)
    rc, out, stdout = _run(tmp_path, [], capsys)
    assert rc == 0
    for text in (stdout, (out / "report.md").read_text(), (out / "report.json").read_text()):
        assert "7.654321" not in text and "8.654321" not in text
