#!/usr/bin/env python3
"""
Name search of the cached JPMaQS catalogue for H-2026-0004, 0005 and 0010.
HANDOFF task 29, for OWNER-QUEUE L14. Names only; it chooses nothing.

    make jpmaqs-name-search

Reads the catalogue task 23 cached (`data/raw/jpmaqs_catalogue.json`, a JSON
list of ticker strings) -- no vendor call. For each pattern in `PATTERNS`
(a cid set, or every cid, and one xcat prefix) it lists the catalogue tickers
whose cid is in the set and whose xcat starts with the prefix, and writes
`data/requests/jpmaqs_name_search.csv`, at most `CAP` tickers per pattern. A
pattern with no match is one row with `ticker` empty and `n_matches` 0;
`n_matches` is the uncapped count.

It also tests the seven H-2026-0001 names for exact, case-insensitive
membership of the catalogue. That is a cache test, not the vendor check.

What a stem measures is the owner's reading of the vendor documentation, not a
name pattern's, so there is deliberately no ranking and no recommendation.
Prints counts only. Nothing but ticker names leaves `data/raw/`, and those only
into the CSV.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

import _bootstrap  # noqa: F401

REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_CATALOGUE = REPO_ROOT / "data" / "raw" / "jpmaqs_catalogue.json"
OUT_CSV = REPO_ROOT / "data" / "requests" / "jpmaqs_name_search.csv"
OUT_CSV_H0011 = REPO_ROOT / "data" / "requests" / "jpmaqs_name_search_H-2026-0011.csv"
OUT_CSV_H0006 = REPO_ROOT / "data" / "requests" / "jpmaqs_name_search_H-2026-0006.csv"
OUT_CSV_H0011EQ = REPO_ROOT / "data" / "requests" / "jpmaqs_name_search_H-2026-0011_eq.csv"

CAP = 60
FIELDS = ["hypothesis", "cids", "xcat_prefix", "n_matches", "ticker"]

# (hypothesis, cids or None for every cid, xcat prefixes)
PATTERNS: list[tuple[str, tuple[str, ...] | None, tuple[str, ...]]] = [
    ("H-2026-0004", ("USD", "EUR"), ("BLS",)),
    ("H-2026-0010", ("DEM", "FRF", "ITL", "ESP", "NLG", "EUR", "USD"), ("GB10Y",)),
    ("H-2026-0010", None, ("GB10YCRY",)),
    (
        "H-2026-0005",
        ("USD", "EUR"),
        ("MBASE", "MBROAD", "MNARROW", "M1", "M2", "M3", "RM", "INTLIQ", "PCREDIT"),
    ),
]

# H-2026-0001's names after the 2026-09-24 renames, plus the two that resolved.
H0001_NAMES = [
    "USD_INTRGDP_NSA_P1M1ML12_D3M3ML3",
    "EUR_INTRGDP_NSA_P1M1ML12_D3M3ML3",
    "JPY_INTRGDP_NSA_P1M1ML12_D3M3ML3",
    "GBP_INTRGDP_NSA_P1M1ML12_D3M3ML3",
    "USD_UNEMPLRATE_SA_3MMAV5YMA",
    "USD_MBCSCORE_SA",
    "EUR_MBCSCORE_SA",
]

# H-2026-0011 (HANDOFF task 115, OWNER-QUEUE L46): guesses at names, not known tickers.
H0011_CIDS = ("USD", "EUR", "GBP", "JPY", "DEM")
H0011_PATTERNS: list[tuple[str, tuple[str, ...] | None, tuple[str, ...]]] = [
    (
        "H-2026-0011",
        H0011_CIDS,
        ("INFE", "IMPINF", "INFTEFF", "GB10Y", "GB05YR", "GB02YR", "EQ", "RIR", "STIR", "MMR"),
    ),
]
H0011_XCATS = (
    "INFE10Y_JA",
    "INFE5Y_JA",
    "INFE2Y_JA",
    "GB10YYLD_NSA",
    "GB10YRYLD_NSA",
    "GB05YRYLD_NSA",
    "EQCRY_NSA",
    "EQCRR_NSA",
    "RIR_NSA",
)
H0011_NAMES = [f"{c}_{x}" for c in H0011_CIDS for x in H0011_XCATS]

# H-2026-0006 (HANDOFF task 117, OWNER-QUEUE L47): guesses at names, not known tickers.
H0006_CIDS = ("USD", "EUR", "GBP", "JPY", "CNY", "KRW", "INR", "DEM")
H0006_PATTERNS: list[tuple[str, tuple[str, ...] | None, tuple[str, ...]]] = [
    ("H-2026-0006", H0006_CIDS, ("CTOT", "MTOT", "TOT")),
    ("H-2026-0006", ("AUD", "BRL", "CAD", "ZAR"), ("CTOT",)),
]
H0006_XCATS = (
    "CTOT_NSA_P1M1ML12",
    "CTOT_NSA_P1M6ML6",
    "CTOT_NSA_P1M12ML1",
    "CTOT_NSA_P1W4WL1",
)
H0006_NAMES = [f"{c}_{x}" for c in H0006_CIDS for x in H0006_XCATS]

# H-2026-0011's equity yield (HANDOFF task 118, decisions/0077 owner ruling of 2026-12-19):
# one row per cid for the EQ prefix, so no cid crowds another out of the cap.
H0011EQ_CAP = 400
H0011EQ_PATTERNS: list[tuple[str, tuple[str, ...] | None, tuple[str, ...]]] = [
    *[("H-2026-0011", (c,), ("EQ",)) for c in H0011_CIDS],
    (
        "H-2026-0011",
        H0011_CIDS,
        ("RIR", "RPIR", "IR", "NIR", "FXCRR", "FXCRY"),
    ),
]
H0011EQ_XCATS = ("EQCRY_NSA", "EQCRR_NSA", "RIR_NSA", "RIRB_NSA", "GB05YRYLD_NSA")
H0011EQ_NAMES = [f"{c}_{x}" for c in H0011_CIDS for x in H0011EQ_XCATS]

# set name -> (label, patterns, names, module attribute holding the output path)
SETS = {
    "default": ("H-2026-0001", PATTERNS, H0001_NAMES, "OUT_CSV"),
    "h0011": ("H-2026-0011", H0011_PATTERNS, H0011_NAMES, "OUT_CSV_H0011"),
    "h0006": ("H-2026-0006", H0006_PATTERNS, H0006_NAMES, "OUT_CSV_H0006"),
    "h0011eq": ("H-2026-0011", H0011EQ_PATTERNS, H0011EQ_NAMES, "OUT_CSV_H0011EQ"),
}
# a set-level cap; a set not named here uses CAP
SET_CAPS = {"h0011eq": H0011EQ_CAP}


def search(
    catalogue: list[str],
    patterns=PATTERNS,
    cap: int = CAP,
) -> tuple[list[dict[str, str]], list[dict[str, object]]]:
    """
    CSV rows, and a summary per (hypothesis, cids, prefix) pattern:
    `n_matches` (uncapped) and whether the cap was hit.
    """
    from signal_lab.loaders.jpmaqs import is_jpmaqs_ticker, split_ticker

    parsed: list[tuple[str, str, str]] = []
    for ticker in catalogue:
        ticker = ticker.upper()
        if is_jpmaqs_ticker(ticker):
            cid, xcat = split_ticker(ticker)
            parsed.append((cid, xcat, ticker))

    rows: list[dict[str, str]] = []
    summary: list[dict[str, object]] = []
    for hypothesis, cids, prefixes in patterns:
        cid_set = None if cids is None else {c.upper() for c in cids}
        cid_label = "*" if cids is None else "|".join(cids)
        for prefix in prefixes:
            found = sorted(
                {
                    t
                    for c, x, t in parsed
                    if (cid_set is None or c in cid_set) and x.startswith(prefix.upper())
                }
            )
            n = len(found)
            base = {
                "hypothesis": hypothesis,
                "cids": cid_label,
                "xcat_prefix": prefix,
                "n_matches": str(n),
            }
            rows.extend({**base, "ticker": t} for t in (found[:cap] or [""]))
            summary.append(
                {
                    "hypothesis": hypothesis,
                    "cids": cid_label,
                    "xcat_prefix": prefix,
                    "n_matches": n,
                    "capped": n > cap,
                    "found_cids": sorted({c for c, x, t in parsed if t in set(found)}),
                }
            )
    rows.sort(key=lambda r: (r["hypothesis"], r["ticker"]))
    return rows, summary


def membership(catalogue: list[str], names: list[str] = H0001_NAMES) -> list[str]:
    """The names that are not exact, case-insensitive members of the catalogue."""
    have = {t.upper() for t in catalogue}
    return [n for n in names if n.upper() not in have]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="JPMaQS catalogue name search (names only).")
    parser.add_argument("--set", dest="which", default="default", choices=sorted(SETS))
    args = parser.parse_args(argv)
    label, patterns, names, out_attr = SETS[args.which]
    out_csv = globals()[out_attr]

    if not RAW_CATALOGUE.exists():
        print("catalogue: missing")
        print(
            "the catalogue is cached by `make jpmaqs-catalogue` (task 23); a refresh is a vendor call.",
            file=sys.stderr,
        )
        return 2
    mtime = dt.datetime.fromtimestamp(os.stat(RAW_CATALOGUE).st_mtime, dt.UTC)
    try:
        shown = RAW_CATALOGUE.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        shown = RAW_CATALOGUE.name
    print(f"catalogue: {shown} mtime {mtime.strftime('%Y-%m-%dT%H:%M:%SZ')}")

    catalogue = json.loads(RAW_CATALOGUE.read_text(encoding="utf-8"))
    if not isinstance(catalogue, list) or not all(isinstance(t, str) for t in catalogue):
        print("the catalogue is not a JSON list of ticker strings.", file=sys.stderr)
        return 2

    cap = SET_CAPS.get(args.which, CAP)
    rows, summary = search(catalogue, patterns, cap=cap)
    with out_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"wrote {len(rows)} rows to {out_csv}.")
    for s in summary:
        note = f" CAP HIT (>{cap})" if s["capped"] else ""
        print(
            f"  {s['hypothesis']} cids={s['cids']} prefix={s['xcat_prefix']}: n_matches={s['n_matches']}{note}"
        )
        if s["cids"] == "*" and s["n_matches"] <= 30:
            print(f"    cids carrying it: {', '.join(s['found_cids'])}")
        elif s["cids"] == "*":
            print(f"    cids carrying it: {len(s['found_cids'])}")

    missing = membership(catalogue, names)
    if missing:
        print(f"{label}: {len(names) - len(missing)} of {len(names)} resolve; missing:")
        for m in missing:
            print(f"  {m}")
    else:
        print(f"{label}: {len(names)} of {len(names)} resolve")
    return 0


if __name__ == "__main__":
    sys.exit(main())
