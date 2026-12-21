#!/usr/bin/env python3
"""
The JPMaQS probe report (HANDOFF task 121, decisions/proposed/0081).

Reads the newest probe pull (the owner runs `make jpmaqs-probe`; it lands under
`data/raw/jpmaqs_probe/`) and the newest held pull, and writes counts, dates and
summary statistics of DIFFERENCES to `results/jpmaqs_probe/report.md` and
`report.json`. It never prints or writes a series value (CLAUDE.md, hard rule 1):
every number below is a count, a share, a date, or a statistic of a difference.

    make jpmaqs-probe-report

Exit 0: report written. Exit 2: no probe pull (`probe: none`), nothing written.
Exit 1: a pull that does not match its manifest.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import _bootstrap  # noqa: F401
import numpy as np
import pandas as pd

from signal_lab.loaders.jpmaqs import (
    PULL_MANIFEST_NAME,
    QDF_NAME,
    RAW_ROOT,
    RawPullMissing,
    file_sha256,
    find_pull,
    read_request_tickers,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROBE_ROOT = REPO_ROOT / "data" / "raw" / "jpmaqs_probe"
PROBE_REQUEST = REPO_ROOT / "data" / "requests" / "jpmaqs_probe_request.txt"
OUT_DIR = REPO_ROOT / "results" / "jpmaqs_probe"

HELD_START = pd.Timestamp("2004-01-23")  # where H-2026-0011's held EQCRR starts
CIDS = ("USD", "EUR", "GBP", "JPY")
CANDIDATES = ("INFE1Y_JA", "INFE2Y_JA")
TOLERANCES = (1e-6, 0.01, 0.10)
LAGS = (("lag0", None), ("lag1bd", pd.offsets.BDay(1)), ("lag1w", pd.Timedelta(days=7)))
REVISION_TOL = 1e-9


def _ticker_col(qdf: pd.DataFrame) -> pd.Series:
    return qdf["cid"].astype(str) + "_" + qdf["xcat"].astype(str)


def load_pull(pull_dir: Path) -> tuple[pd.DataFrame, dict]:
    manifest = json.loads((pull_dir / PULL_MANIFEST_NAME).read_text(encoding="utf-8"))
    qdf_path = pull_dir / QDF_NAME
    if file_sha256(qdf_path) != manifest.get("sha256"):
        raise RuntimeError(f"{pull_dir.name}: qdf does not match the sha256 in its manifest")
    qdf = pd.read_parquet(qdf_path)
    qdf["ticker"] = _ticker_col(qdf)
    qdf["real_date"] = pd.to_datetime(qdf["real_date"]).dt.normalize()
    return qdf, manifest


def valued_series(qdf: pd.DataFrame, ticker: str) -> pd.Series:
    """The ticker's values by knowledge date. Used only inside differences, never printed."""
    sub = qdf.loc[(qdf["ticker"] == ticker) & qdf["value"].notna()]
    s = pd.Series(
        sub["value"].astype("float64").to_numpy(), index=pd.DatetimeIndex(sub["real_date"])
    )
    return s[~s.index.duplicated(keep="last")].sort_index()


def longest_gap_bdays(dates: pd.DatetimeIndex) -> int:
    if len(dates) == 0:
        return 0
    days = pd.bdate_range(dates.min(), dates.max())
    have = days.isin(dates)
    best = run = 0
    for h in have:
        run = 0 if h else run + 1
        best = max(best, run)
    return best


def per_ticker(qdf: pd.DataFrame, tickers: list[str]) -> list[dict]:
    out = []
    for t in tickers:
        sub = qdf.loc[(qdf["ticker"] == t) & qdf["value"].notna()]
        if sub.empty:
            out.append({"ticker": t, "present": False})
            continue
        dates = pd.DatetimeIndex(sub["real_date"].unique()).sort_values()
        first, last = dates.min(), dates.max()
        weeks = pd.period_range(first, last, freq="W-FRI")
        have_weeks = pd.PeriodIndex(dates, freq="W-FRI").unique()
        grading = pd.to_numeric(sub["grading"], errors="coerce")
        lag = pd.to_numeric(sub["eop_lag"], errors="coerce")
        out.append(
            {
                "ticker": t,
                "present": True,
                "first_real_date": str(first.date()),
                "last_real_date": str(last.date()),
                "rows": int(len(sub)),
                "weekly_coverage": round(float(len(have_weeks) / len(weeks)), 4),
                "longest_gap_bdays": longest_gap_bdays(dates),
                "grade_1": int((grading == 1).sum()),
                "grade_2": int((grading == 2).sum()),
                "grade_3": int((grading == 3).sum()),
                "grade_other": int((~grading.isin([1, 2, 3])).sum()),
                "eop_lag_median": float(lag.median()),
                "eop_lag_p95": float(lag.quantile(0.95)),
                "starts_after_2004-01-23": bool(first > HELD_START),
            }
        )
    return out


def _lagged(x: pd.Series, offset) -> pd.Series:
    if offset is None:
        return x
    y = x.copy()
    y.index = y.index + offset
    return y[~y.index.duplicated(keep="last")]


def _stats(resid: np.ndarray, d: np.ndarray, x: np.ndarray) -> dict:
    n = int(len(resid))
    a = np.abs(resid)
    corr = float(np.corrcoef(d, x)[0, 1]) if n > 2 and d.std() > 0 and x.std() > 0 else None
    return {
        "n": n,
        "share_le_1e-6": round(float((a <= TOLERANCES[0]).mean()), 4) if n else None,
        "share_le_0.01": round(float((a <= TOLERANCES[1]).mean()), 4) if n else None,
        "share_le_0.10": round(float((a <= TOLERANCES[2]).mean()), 4) if n else None,
        "abs_resid_median": float(np.median(a)) if n else None,
        "abs_resid_p95": float(np.quantile(a, 0.95)) if n else None,
        "corr": None if corr is None else round(corr, 4),
        "_exact": bool(n > 0 and (a <= TOLERANCES[0]).all()),
    }


def identity_section(qdf: pd.DataFrame) -> list[dict]:
    rows = []
    for cid in CIDS:
        rr, ry = valued_series(qdf, f"{cid}_EQCRR_NSA"), valued_series(qdf, f"{cid}_EQCRY_NSA")
        d = (rr - ry).dropna()
        entry = {"cid": cid, "n_d": int(len(d)), "combos": [], "best": None}
        for cand in CANDIDATES:
            x0 = valued_series(qdf, f"{cid}_{cand}")
            for lag_name, offset in LAGS:
                x = _lagged(x0, offset)
                common = d.index.intersection(x.index)
                if len(common) == 0:
                    continue
                dv, xv = d.loc[common].to_numpy(), x.loc[common].to_numpy()
                for sign_name, resid in (("d-X", dv - xv), ("d+X", dv + xv)):
                    st = _stats(resid, dv, xv)
                    entry["combos"].append(
                        {"candidate": cand, "lag": lag_name, "sign": sign_name, **st}
                    )
        if entry["combos"]:
            best = max(entry["combos"], key=lambda c: (c["share_le_0.01"], c["n"]))
            entry["best"] = {k: v for k, v in best.items() if k != "_exact"}
            entry["best"]["exact"] = bool(best["_exact"])
        for c in entry["combos"]:
            c.pop("_exact")
        rows.append(entry)
    return rows


def revisions_section(probe: pd.DataFrame, held: pd.DataFrame, tickers: list[str]) -> list[dict]:
    rows = []
    for t in tickers:
        a, b = valued_series(probe, t), valued_series(held, t)
        if a.empty or b.empty:
            continue
        common = a.index.intersection(b.index)
        diff = (a.loc[common] - b.loc[common]).abs()
        differs = diff.index[diff > REVISION_TOL]
        rows.append(
            {
                "ticker": t,
                "common_dates": int(len(common)),
                "probe_only_dates": int(len(a.index.difference(b.index))),
                "held_only_dates": int(len(b.index.difference(a.index))),
                "differing_dates": int(len(differs)),
                "share_differing": round(float(len(differs) / len(common)), 4)
                if len(common)
                else None,
                "first_differing_date": str(differs.min().date()) if len(differs) else None,
                "last_differing_date": str(differs.max().date()) if len(differs) else None,
            }
        )
    return rows


def build_report(probe_dir: Path, held_dir: Path | None, tickers: list[str]) -> dict:
    probe, pman = load_pull(probe_dir)
    probe = probe.loc[probe["ticker"].isin(set(tickers))]  # the API returns a cross product
    report = {
        "per_ticker": per_ticker(probe, tickers),
        "identity": identity_section(probe),
        "held": None,
        "revisions": [],
        "totals": {
            "probe_pull_id": probe_dir.name,
            "held_pull_id": held_dir.name if held_dir else None,
            "call_shape": pman.get("call_shape"),
            "macrosynergy_version": pman.get("macrosynergy_version"),
        },
    }
    present = [r for r in report["per_ticker"] if r["present"]]
    report["totals"]["tickers_requested"] = len(tickers)
    report["totals"]["tickers_present"] = len(present)
    report["totals"]["rows_valued"] = int(sum(r["rows"] for r in present))
    if held_dir is not None:
        held, _ = load_pull(held_dir)
        held_tickers = [t for t in tickers if (held["ticker"] == t).any()]
        report["revisions"] = revisions_section(probe, held, held_tickers)
    return report


def _table(headers: list[str], rows: list[list]) -> str:
    def cell(v):
        return "" if v is None else str(v)

    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(cell(v) for v in r) + " |" for r in rows]
    return "\n".join(lines)


def render_md(rep: dict) -> str:
    out = ["# JPMaQS probe report (HANDOFF task 121)", ""]
    out += [
        "Counts, dates and statistics of differences only; no series value appears here.",
        "What a series measures is the vendor documentation's, not this report's.",
        "",
        "## (a) Per ticker",
        "",
    ]
    cols = [
        "ticker", "present", "first_real_date", "last_real_date", "rows", "weekly_coverage",
        "longest_gap_bdays", "grade_1", "grade_2", "grade_3", "grade_other",
        "eop_lag_median", "eop_lag_p95", "starts_after_2004-01-23",
    ]  # fmt: skip
    out.append(_table(cols, [[r.get(c) for c in cols] for r in rep["per_ticker"]]))
    out += ["", "## (b) The rebuild identity: d = EQCRR_NSA - EQCRY_NSA against INFE*_JA", ""]
    icols = ["candidate", "lag", "sign", "n", "share_le_1e-6", "share_le_0.01", "share_le_0.10",
             "abs_resid_median", "abs_resid_p95", "corr"]  # fmt: skip
    for e in rep["identity"]:
        out.append(f"### {e['cid']} (n of d: {e['n_d']})")
        out.append("")
        out.append(_table(icols, [[c[k] for k in icols] for c in e["combos"]]))
        b = e["best"]
        if b is None:
            out.append(f"\n{e['cid']}: no candidate has dates in common with d.\n")
        else:
            word = "exact" if b["exact"] else "not exact"
            out.append(
                f"\n{e['cid']}: best {b['candidate']} {b['sign']} {b['lag']}, share within 0.01 "
                f"{b['share_le_0.01']} on n={b['n']}: {word}.\n"
            )
    out += ["## (c) Re-pulled held tickers: probe against the held pull", ""]
    if rep["totals"]["held_pull_id"] is None:
        out.append("No held pull to compare.")
    else:
        rcols = ["ticker", "common_dates", "probe_only_dates", "held_only_dates", "differing_dates",
                 "share_differing", "first_differing_date", "last_differing_date"]  # fmt: skip
        out.append(_table(rcols, [[r[c] for c in rcols] for r in rep["revisions"]]))
        out.append(
            "\nA difference is a vintage revision or a change of method; this report cannot tell which."
        )
    t = rep["totals"]
    out += ["", "## (d) Totals", ""]
    out += [f"- {k}: {v}" for k, v in t.items()]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--probe-root", type=Path, default=PROBE_ROOT)
    ap.add_argument("--held-root", type=Path, default=RAW_ROOT)
    ap.add_argument("--request", type=Path, default=PROBE_REQUEST)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = ap.parse_args(argv)

    try:
        probe_dir = find_pull(args.probe_root)
    except RawPullMissing:
        print("probe: none")
        return 2
    try:
        held_dir = find_pull(args.held_root)
    except RawPullMissing:
        held_dir = None
    tickers = read_request_tickers(args.request)
    try:
        report = build_report(probe_dir, held_dir, tickers)
    except RuntimeError as exc:
        print(f"refusing: {exc}", file=sys.stderr)
        return 1
    md = render_md(report)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "report.md").write_text(md, encoding="utf-8")
    (args.out_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
