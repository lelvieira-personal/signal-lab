"""
The catalogue name search (HANDOFF task 29).

The catalogue here is hand-written, not vendor data.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO_ROOT / "scripts")]

import jpmaqs_name_search as script  # noqa: E402

CATALOGUE = [
    "USD_ALPHA1_NSA",
    "USD_ALPHA2_SA",
    "EUR_ALPHA1_NSA",
    "GBP_ALPHA1_NSA",  # outside a USD|EUR cid filter
    "USD_BETA_SA",
    "usd_lower_sa",  # vendor case is normalised
    "NOT-A-TICKER",
]


def _tickers(rows):
    return [r["ticker"] for r in rows]


def test_prefix_and_cid_filter():
    rows, summary = script.search(CATALOGUE, [("H-T", ("USD", "EUR"), ("ALPHA",))])
    assert _tickers(rows) == ["EUR_ALPHA1_NSA", "USD_ALPHA1_NSA", "USD_ALPHA2_SA"]
    assert summary[0]["n_matches"] == 3 and not summary[0]["capped"]
    assert {r["n_matches"] for r in rows} == {"3"}


def test_every_cid_and_case_normalised():
    rows, summary = script.search(
        CATALOGUE, [("H-T", None, ("ALPHA1",)), ("H-T", None, ("LOWER",))]
    )
    assert "GBP_ALPHA1_NSA" in _tickers(rows)
    assert "USD_LOWER_SA" in _tickers(rows)
    assert summary[0]["found_cids"] == ["EUR", "GBP", "USD"]


def test_no_match_is_one_empty_row():
    rows, summary = script.search(CATALOGUE, [("H-T", ("USD",), ("ZZZ",))])
    assert rows == [
        {"hypothesis": "H-T", "cids": "USD", "xcat_prefix": "ZZZ", "n_matches": "0", "ticker": ""}
    ]
    assert summary[0]["n_matches"] == 0


def test_cap_truncates_but_reports_the_full_count():
    catalogue = [f"USD_MANY{i:03d}" for i in range(70)]
    rows, summary = script.search(catalogue, [("H-T", ("USD",), ("MANY",))], cap=60)
    assert len(rows) == 60
    assert summary[0]["n_matches"] == 70 and summary[0]["capped"]
    assert {r["n_matches"] for r in rows} == {"70"}


def test_rows_sort_by_hypothesis_then_ticker_and_carry_no_ranking():
    rows, _ = script.search(
        CATALOGUE, [("H-B", ("USD",), ("BETA",)), ("H-A", ("USD",), ("ALPHA",))]
    )
    assert [(r["hypothesis"], r["ticker"]) for r in rows] == sorted(
        (r["hypothesis"], r["ticker"]) for r in rows
    )
    assert set(rows[0]) == set(script.FIELDS)


def _main(monkeypatch, tmp_path, argv, catalogue=None):
    cat = tmp_path / "cat.json"
    if catalogue is not None:
        cat.write_text(json.dumps(catalogue), encoding="utf-8")
    default_csv = tmp_path / "default.csv"
    h_csv = tmp_path / "h0011.csv"
    monkeypatch.setattr(script, "RAW_CATALOGUE", cat)
    monkeypatch.setattr(script, "OUT_CSV", default_csv)
    monkeypatch.setattr(script, "OUT_CSV_H0011", h_csv)
    return script.main(argv), default_csv, h_csv


def test_h0011_set_writes_its_own_path_only(monkeypatch, tmp_path, capsys):
    rc, default_csv, h_csv = _main(
        monkeypatch, tmp_path, ["--set", "h0011"], ["USD_INFE10Y_JA", "EUR_EQCRY_NSA"]
    )
    assert rc == 0
    assert h_csv.exists() and not default_csv.exists()
    assert "H-2026-0011: 2 of 45 resolve" in capsys.readouterr().out


def test_default_set_leaves_h0011_csv_alone_and_is_unchanged(monkeypatch, tmp_path, capsys):
    rc, default_csv, h_csv = _main(monkeypatch, tmp_path, [], CATALOGUE)
    assert rc == 0
    assert default_csv.exists() and not h_csv.exists()
    out = capsys.readouterr().out
    assert "H-2026-0001: 0 of 7 resolve; missing:" in out
    assert "H-2026-0004 cids=USD|EUR prefix=BLS: n_matches=0" in out


def test_h0011_names_are_45_and_unique():
    assert len(script.H0011_NAMES) == 45
    assert len(set(script.H0011_NAMES)) == 45


def test_unknown_set_exits_nonzero(monkeypatch, tmp_path):
    with pytest.raises(SystemExit) as e:
        _main(monkeypatch, tmp_path, ["--set", "nope"], CATALOGUE)
    assert e.value.code != 0


def test_missing_catalogue_exits_2_and_says_so(monkeypatch, tmp_path, capsys):
    rc, _, _ = _main(monkeypatch, tmp_path, [])
    assert rc == 2
    assert "catalogue: missing" in capsys.readouterr().out


def test_mtime_line_is_printed(monkeypatch, tmp_path, capsys):
    rc, _, _ = _main(monkeypatch, tmp_path, [], CATALOGUE)
    assert rc == 0
    lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("catalogue: ")]
    assert lines and " mtime 20" in lines[0] and lines[0].endswith("Z")


def test_h0006_set_writes_its_own_path_only(monkeypatch, tmp_path, capsys):
    cat = tmp_path / "cat.json"
    cat.write_text(json.dumps(["USD_CTOT_NSA_P1M1ML12", "EUR_MTOT_NSA"]), encoding="utf-8")
    paths = {n: tmp_path / f"{n}.csv" for n in ("default", "h0011", "h0006")}
    monkeypatch.setattr(script, "RAW_CATALOGUE", cat)
    monkeypatch.setattr(script, "OUT_CSV", paths["default"])
    monkeypatch.setattr(script, "OUT_CSV_H0011", paths["h0011"])
    monkeypatch.setattr(script, "OUT_CSV_H0006", paths["h0006"])
    assert script.main(["--set", "h0006"]) == 0
    assert paths["h0006"].exists()
    assert not paths["default"].exists() and not paths["h0011"].exists()
    assert "H-2026-0006: 1 of 32 resolve" in capsys.readouterr().out


def test_h0006_names_are_32_and_unique():
    assert len(script.H0006_NAMES) == 32
    assert len(set(script.H0006_NAMES)) == 32


def test_h0011eq_set_writes_its_own_path_only_and_caps_at_400(monkeypatch, tmp_path, capsys):
    cat = tmp_path / "cat.json"
    many = [f"USD_EQX{i:03d}" for i in range(450)]
    cat.write_text(json.dumps([*many, "EUR_EQCRY_NSA", "USD_RIR_NSA"]), encoding="utf-8")
    names = ("default", "h0011", "h0006", "h0011eq")
    attrs = ("OUT_CSV", "OUT_CSV_H0011", "OUT_CSV_H0006", "OUT_CSV_H0011EQ")
    paths = {n: tmp_path / f"{n}.csv" for n in names}
    monkeypatch.setattr(script, "RAW_CATALOGUE", cat)
    for n, a in zip(names, attrs, strict=True):
        monkeypatch.setattr(script, a, paths[n])
    assert script.main(["--set", "h0011eq"]) == 0
    assert paths["h0011eq"].exists()
    assert not any(paths[n].exists() for n in names[:3])
    out = capsys.readouterr().out
    assert "cids=USD prefix=EQ: n_matches=450 CAP HIT (>400)" in out
    assert "H-2026-0011: 2 of 25 resolve; missing:" in out
    with paths["h0011eq"].open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert sum(r["cids"] == "USD" and r["xcat_prefix"] == "EQ" for r in rows) == 400


def test_other_sets_keep_the_cap_of_60():
    assert script.CAP == 60
    assert script.SET_CAPS == {"h0011eq": 400}
    assert set(script.SETS) - set(script.SET_CAPS) == {"default", "h0011", "h0006"}


def test_h0011eq_names_are_25_and_unique():
    assert len(script.H0011EQ_NAMES) == 25
    assert len(set(script.H0011EQ_NAMES)) == 25


def test_membership_is_exact_and_case_insensitive():
    assert script.membership(CATALOGUE, ["USD_ALPHA1_NSA", "usd_beta_sa"]) == []
    assert script.membership(CATALOGUE, ["USD_ALPHA1_NSA", "USD_ALPHA"]) == ["USD_ALPHA"]
