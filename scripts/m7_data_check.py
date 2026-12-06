"""
M7 pre-M8 data check (HANDOFF task 112, decisions/0077): how often each input of the two built
modules is live on the lab's real panels. Counts, shares, dates and day-gaps only: no vendor
value, level or return is written, printed or logged. No module is run and no score computed.

* H-2026-0001 (`signals/growth.py`): per JPMaQS series, read as the module reads it
  (`macro.as_of(t)` on the loader's `VintagePanel`, grade exclusions applied by the loader), the
  first rebalance date with a knowable value, the distinct `period_end`s knowable by 2019-12-31,
  the gaps between release dates (a knowledge date on which the latest knowable `period_end`
  advances), the age of the latest knowable `period_end` at each date, and the share of dates
  (from the first knowable value to the last rebalance date) on which the component is live under
  (i) the 100-day rule alone, (ii) the six-month rule alone (`D3M3ML3` components only), (iii)
  both, (iv) both plus the 52-value minimum (US components only). The rules are the module's own:
  its constants (`STALE_AFTER`, `MIN_COMPONENT_HISTORY`) and its readers (`_latest`,
  `_d3m3ml3`), whose returned value is discarded unread; only the reason a reader gives for a NaN
  is used.
* H-2026-0009 (`signals/trend.py`): per index, from the Bloomberg loader's daily levels on the
  development window (`audit.universe.bloomberg_universe`, the panel `run_experiment` uses), the
  age at each rebalance date of the index's last level on or before it, the share of dates with a
  level `MAX_LEVEL_AGE` old or less, and the first date with 53 consecutive such weekly levels.

Dates: the rebalance dates `run_experiment` hands a module (`universe.dates`), never past
2019-12-31 (`enforce_holdout`). Run through `make m7-data-check`; writes
`results/m7/data_check.md` and `.json`.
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

from signal_lab.loaders.holdout import enforce_holdout, holdout_start  # noqa: E402
from signal_lab.signals import growth, trend  # noqa: E402

OUT_DIR = Path("results/m7")
STEM = "data_check"
LAST_DATE = pd.Timestamp("2019-12-31")
REPORT_LINE = 0.20  # a reporting line, not a threshold (HANDOFF task 112)
RULES = ("i_100_day", "ii_six_month", "iii_both", "iv_both_and_52")
RULE_TEXT = {
    "i_100_day": "(i) the 100-day rule alone",
    "ii_six_month": "(ii) the six-month rule alone",
    "iii_both": "(iii) both",
    "iv_both_and_52": "(iv) both plus the 52-value minimum",
}
US_SERIES = tuple(s for s, _ in growth.US_COMPONENTS)


def check_dates(dates, params) -> pd.DatetimeIndex:
    """The dates, refused if any is on or after HOLDOUT_START or after 2019-12-31."""
    dates = pd.DatetimeIndex(dates)
    enforce_holdout(dates, params, "m7 data check dates")
    if len(dates) and dates.max() > LAST_DATE:
        raise ValueError(f"m7 data check: a date after {LAST_DATE.date()} was handed in")
    return dates


def _days(x) -> int:
    return int(pd.Timedelta(x).days)


def summary(days: list[int] | np.ndarray, limit: int | None = None) -> dict[str, Any]:
    """Median, 95th percentile (linear) and maximum of a list of day counts; optionally the count
    above `limit`."""
    arr = np.asarray(days, dtype=float)
    out: dict[str, Any] = {"n": int(arr.size)}
    if arr.size:
        out.update(
            median=float(np.median(arr)),
            p95=float(np.percentile(arr, 95)),
            max=int(arr.max()),
        )
    else:
        out.update(median=None, p95=None, max=None)
    if limit is not None:
        out["above_limit"] = int((arr > limit).sum())
    return out


def release_dates(log: pd.DataFrame) -> pd.DatetimeIndex:
    """
    The knowledge dates on which a new latest `period_end` became knowable: the rows of a
    `usage_log` (one series) in knowledge order, kept where `period_end` exceeds every earlier one.
    """
    if log.empty:
        return pd.DatetimeIndex([])
    f = log.sort_values(["knowledge_date", "period_end"], kind="stable")
    pe = pd.DatetimeIndex(f["period_end"]).asi8
    before = np.concatenate(([np.iinfo(np.int64).min], np.maximum.accumulate(pe)[:-1]))
    return pd.DatetimeIndex(f["knowledge_date"].to_numpy()[pe > before]).unique()


def release_gaps(log: pd.DataFrame) -> list[int]:
    """Days between consecutive release dates."""
    rel = release_dates(log)
    return [int(d) for d in np.diff(rel.asi8) // (86_400 * 10**9)]


def date_states(macro, series: list[str], dates: pd.DatetimeIndex) -> dict[str, list[dict]]:
    """
    Per series, per rebalance date: what `macro.as_of(t)` makes knowable, as the module reads it.
    Each entry: `knowable`, `age` (days from the latest knowable `period_end` to `t`), and whether
    each of the growth module's two availability rules holds. No value leaves this function.
    """
    out: dict[str, list[dict]] = {s: [] for s in series}
    for t in dates:
        wide = macro.as_of(t, list(series))
        for s in series:
            col = wide[s].dropna() if s in wide.columns else pd.Series(dtype=float)
            if col.empty:
                out[s].append({"knowable": False})
                continue
            last = pd.Timestamp(col.index[-1])
            fresh = (t - last) <= growth.STALE_AFTER
            if s in growth.DIFFERENCED_HERE:
                # the module's own reader at t = last: staleness cannot bite, so only the six
                # consecutive months decide
                six = growth._d3m3ml3(col, last)[2] != "short"
                both = growth._d3m3ml3(col, t)[2] == ""
            else:
                six = None
                both = growth._latest(col, t)[2] == ""
            expected = fresh and (six if six is not None else True)
            if both != expected:
                raise AssertionError(f"{s} at {t.date()}: the rules do not compose as read")
            out[s].append(
                {"knowable": True, "age": _days(t - last), "fresh": fresh, "six": six, "both": both}
            )
    return out


def growth_series_report(
    states: list[dict], dates: pd.DatetimeIndex, log: pd.DataFrame, series: str
) -> dict[str, Any]:
    """The counts of one growth series from its per-date states and its usage log."""
    knowable = np.array([s["knowable"] for s in states], dtype=bool)
    rep: dict[str, Any] = {"series": series, "dates_total": int(len(dates))}
    first_known = log["knowledge_date"].min() if not log.empty else pd.NaT
    rep["first_knowledge_date"] = None if pd.isna(first_known) else str(first_known.date())
    rep["period_ends_knowable_by_2019_12_31"] = int(log["period_end"].nunique()) if len(log) else 0
    rep["release_gap_days"] = summary(release_gaps(log), limit=growth.STALE_AFTER.days)
    if not knowable.any():
        rep["first_knowable_date"] = None
        rep["dates_from_first"] = 0
        rep["age_days"] = summary([])
        rep["live_share"] = dict.fromkeys(RULES)
        rep["live_count"] = dict.fromkeys(RULES)
        rep["_live_iv"] = np.zeros(len(dates), dtype=bool)
        return rep
    first = int(np.flatnonzero(knowable)[0])
    window = states[first:]
    n = len(window)
    rep["first_knowable_date"] = str(dates[first].date())
    rep["dates_from_first"] = n
    rep["age_days"] = summary([s["age"] for s in window if s["knowable"]])

    def flag(key):
        return np.array([bool(s.get(key)) for s in states], dtype=bool)

    fresh, both = flag("fresh"), flag("both")
    live = {"i_100_day": fresh, "iii_both": both}
    if series in growth.DIFFERENCED_HERE:
        live["ii_six_month"] = flag("six")
    if series in US_SERIES:
        # the module's count: values on the rebalance dates up to and including t
        count = np.cumsum(both)
        live["iv_both_and_52"] = both & (count >= growth.MIN_COMPONENT_HISTORY)
        burn = np.flatnonzero(live["iv_both_and_52"])
        rep["first_live_iv_date"] = str(dates[burn[0]].date()) if len(burn) else None
        rep["dates_lost_to_52_minimum"] = int(both.sum() - live["iv_both_and_52"].sum())
    rep["live_count"] = {r: (int(live[r][first:].sum()) if r in live else None) for r in RULES}
    rep["live_share"] = {
        r: (float(live[r][first:].sum() / n) if r in live else None) for r in RULES
    }
    rep["_live_iv"] = live.get("iv_both_and_52")
    return rep


def us_composite(reports: dict[str, dict], dates: pd.DatetimeIndex) -> dict[str, Any]:
    """Share of all rebalance dates with 0, 1, 2 and 3 US components live under rule (iv)."""
    stack = np.vstack([reports[s]["_live_iv"] for s in US_SERIES])
    k = stack.sum(axis=0)
    n = len(dates)
    first_any = np.flatnonzero(k > 0)
    after = k[first_any[0] :] if len(first_any) else k[:0]
    return {
        "dates": int(n),
        "share_by_live_components": {str(j): float((k == j).sum() / n) for j in range(4)},
        "first_date_with_a_live_component": (
            str(dates[first_any[0]].date()) if len(first_any) else None
        ),
        "share_by_live_components_from_first": {
            str(j): (float((after == j).sum() / len(after)) if len(after) else None)
            for j in range(4)
        },
    }


# --- H-2026-0009 -------------------------------------------------------------------------------

NEEDED_LEVELS = max(max(trend.LOOKBACKS), trend.VOL_WINDOW) + 1  # 52 returns back: 53 levels


def level_ages(observed: pd.DatetimeIndex, dates: pd.DatetimeIndex) -> np.ndarray:
    """Days from each date's last observation on or before it (NaN where there is none)."""
    observed = pd.DatetimeIndex(observed).sort_values()
    pos = observed.searchsorted(dates, side="right") - 1
    ages = np.full(len(dates), np.nan)
    ok = pos >= 0
    ages[ok] = (dates[ok].asi8 - observed[pos[ok]].asi8) / (86_400 * 10**9)
    return ages


def first_run_end(ok: np.ndarray, run: int) -> int | None:
    """The first index ending `run` consecutive True values, or None."""
    streak = 0
    for i, v in enumerate(ok):
        streak = streak + 1 if v else 0
        if streak >= run:
            return i
    return None


def trend_index_report(observed: pd.DatetimeIndex, dates: pd.DatetimeIndex) -> dict[str, Any]:
    max_age = trend.MAX_LEVEL_AGE.days
    ages = level_ages(observed, dates)
    ok = ~np.isnan(ages) & (ages <= max_age)
    end = first_run_end(ok, NEEDED_LEVELS)
    return {
        "first_daily_level": str(observed.min().date()) if len(observed) else None,
        "dates_total": int(len(dates)),
        "share_level_within_6_days": float(ok.mean()) if len(dates) else None,
        "dates_level_older_than_6_days": int((~np.isnan(ages) & (ages > max_age)).sum()),
        "dates_without_any_level": int(np.isnan(ages).sum()),
        "first_date_with_53_levels": str(dates[end].date()) if end is not None else None,
        "age_days": summary(ages[~np.isnan(ages)]),
    }


# --- the report --------------------------------------------------------------------------------


def _pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def _d(x) -> str:
    return "n/a" if x is None else (f"{x:.0f}" if isinstance(x, float) else str(x))


def markdown(doc: dict[str, Any]) -> str:
    g = doc["growth"]
    lines = [
        "# M7 pre-M8 data check (HANDOFF task 112, decisions/0077)",
        "",
        "How often each input of the two built modules is live on the lab's real panels. Counts, "
        "shares, dates and day-gaps only; no module run, no score, nothing in the store. Dates: "
        f"the {doc['dates']['n']} rebalance dates `run_experiment` hands a module "
        f"(`universe.dates`), {doc['dates']['first']} to {doc['dates']['last']}. JPMaQS pull "
        f"`{doc['jpmaqs_pull_id']}`, read through `JPMaQSLoader.load_macro` (grade 3 excluded) and "
        "`macro.as_of(t)`.",
        "",
        "## H-2026-0001 (growth)",
        "",
        f"Rules from `signals/growth.py`: `STALE_AFTER` = {g['rules']['stale_after_days']} days, "
        f"`MIN_COMPONENT_HISTORY` = {g['rules']['min_component_history']} values, six consecutive "
        "months for the `D3M3ML3` form. Shares are of the dates from the series' first knowable "
        "value to the last date.",
        "",
        "| series | first knowable | periods by 2019-12-31 | release gap median / p95 / max (d) "
        "| gaps > 100 d | age median / p95 / max (d) | (i) 100-day | (ii) six-month | (iii) both "
        "| (iv) + 52 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s, r in g["series"].items():
        gap, age, sh = r["release_gap_days"], r["age_days"], r["live_share"]
        lines.append(
            f"| `{s}` | {r['first_knowable_date']} | {r['period_ends_knowable_by_2019_12_31']} | "
            f"{_d(gap['median'])} / {_d(gap['p95'])} / {_d(gap['max'])} | {gap['above_limit']} | "
            f"{_d(age['median'])} / {_d(age['p95'])} / {_d(age['max'])} | "
            + " | ".join(_pct(sh[k]) for k in RULES)
            + " |"
        )
    c = g["us_composite"]
    lines += [
        "",
        "US composite, live components under rule (iv), share of all dates: "
        + ", ".join(f"{j}: {_pct(v)}" for j, v in c["share_by_live_components"].items())
        + f"; from its first live date ({c['first_date_with_a_live_component']}): "
        + ", ".join(f"{j}: {_pct(v)}" for j, v in c["share_by_live_components_from_first"].items())
        + ".",
        "",
        "Rows the loader excludes at grade 3 (the whole pull, before compression; the table "
        "above is after it): "
        + ", ".join(f"`{s}` {n}" for s, n in g["grade_excluded_rows"].items())
        + ".",
        "",
        "### The rules against the 20% line",
        "",
    ]
    lines += [f"- {p}" for p in doc["growth_paragraphs"]]
    t = doc["trend"]
    lines += ["", "## H-2026-0009 (trend)", ""]
    if t.get("skipped"):
        lines.append(f"Skipped: {t['skipped']}")
    else:
        lines += [
            t["source"],
            "",
            "| index | first daily level in the window | first date with 53 weekly levels "
            "| level <= 6 d old "
            "| dates older than 6 d | dates with no level | age median / p95 / max (d) |",
            "|---|---|---|---|---|---|---|",
        ]
        for s, r in t["indices"].items():
            a = r["age_days"]
            lines.append(
                f"| `{s}` | {r['first_daily_level']} | {r['first_date_with_53_levels']} | "
                f"{_pct(r['share_level_within_6_days'])} | {r['dates_level_older_than_6_days']} | "
                f"{r['dates_without_any_level']} | {_d(a['median'])} / {_d(a['p95'])} / "
                f"{_d(a['max'])} |"
            )
        lines += ["", "### The rules against the 20% line", ""]
        lines += [f"- {p}" for p in doc["trend_paragraphs"]]
    lines += [
        "",
        f"- Seconds: {doc['seconds']:.1f}. Load before `{doc['load_before']}`, after "
        f"`{doc['load_after']}`. Threads `{doc['threads']}`.",
        "",
    ]
    return "\n".join(lines)


def growth_paragraphs(g: dict[str, Any]) -> list[str]:
    out = []
    for rule in RULES:
        crossing, within = [], []
        for s, r in g["series"].items():
            share = r["live_share"][rule]
            if share is None:
                continue
            (crossing if 1 - share > REPORT_LINE else within).append(f"`{s}` {_pct(1 - share)}")
        text = f"{RULE_TEXT[rule]}: NaN share "
        if crossing:
            text += "above 20% for " + ", ".join(crossing)
            text += ("; at or below 20% for " + ", ".join(within)) if within else ""
        else:
            text += "at or below 20% for every series it applies to (" + ", ".join(within) + ")"
        if rule == "iv_both_and_52":
            lost = ", ".join(
                f"`{s}` {g['series'][s]['dates_lost_to_52_minimum']} dates, live from "
                f"{g['series'][s]['first_live_iv_date']}"
                for s in US_SERIES
            )
            text += (
                ". The 52-value burn-in costs live dates inside the development window "
                f"(the 0077 addendum of 2026-12-06 asks): {lost}"
            )
        out.append(text + ".")
    return out


def trend_paragraphs(t: dict[str, Any]) -> list[str]:
    nan = {s: 1 - r["share_level_within_6_days"] for s, r in t["indices"].items()}
    crossing = [f"`{s}` {_pct(v)}" for s, v in nan.items() if v > REPORT_LINE]
    text = "The 6-day level rule: dates without a level 6 days old or less, "
    text += (
        "above 20% for " + ", ".join(crossing)
        if crossing
        else "at or below 20% for every index ("
        + ", ".join(f"`{s}` {_pct(v)}" for s, v in nan.items())
        + ")"
    )
    burn = ", ".join(f"`{s}` {r['first_date_with_53_levels']}" for s, r in t["indices"].items())
    return [
        text + ".",
        f"The 53-level requirement (52 returns): first date with 53 weekly levels: {burn}.",
    ]


def loadavg() -> str:
    try:
        return Path("/proc/loadavg").read_text().strip()
    except OSError:
        return "n/a"


def run(params, out: Path) -> int:
    from signal_lab.audit.universe import bloomberg_universe
    from signal_lab.loaders.jpmaqs import JPMaQSLoader

    started = time.time()
    load_before = loadavg()
    if holdout_start(params) <= LAST_DATE:
        raise SystemExit("m7-data-check: HOLDOUT_START is not after 2019-12-31; refusing")
    print(f"m7-data-check: building the universe (load {load_before})", flush=True)
    universe = bloomberg_universe(params)
    dates = check_dates(universe.dates[universe.dates <= LAST_DATE], params)
    print(f"m7-data-check: {len(dates)} rebalance dates; loading the macro panel", flush=True)
    macro, counts = JPMaQSLoader(params).load_macro_with_counts()
    enforce_holdout(macro.frame["knowledge_date"], params, "m7 data check macro")

    series = list(growth.SERIES)
    states = date_states(macro, series, dates)
    reports = {}
    for s in series:
        log = macro.usage_log(LAST_DATE, [s])
        reports[s] = growth_series_report(states[s], dates, log, s)
        r = reports[s]
        print(
            f"m7-data-check: {s} first {r['first_knowable_date']} live "
            + " ".join(f"{k} {_pct(v)}" for k, v in r["live_share"].items()),
            flush=True,
        )
    composite = us_composite(reports, dates)
    for r in reports.values():
        r.pop("_live_iv", None)
    g = {
        "rules": {
            "stale_after_days": int(growth.STALE_AFTER.days),
            "min_component_history": int(growth.MIN_COMPONENT_HISTORY),
            "six_month_window": 6,
        },
        "series": reports,
        "us_composite": composite,
        "grade_excluded_rows": {
            s: counts["per_ticker"].get(s, {}).get("rows_grade_excluded") for s in series
        },
    }

    tickers = list(trend.INDEX_REGION)
    levels = universe.panel.levels
    missing = [x for x in tickers if x not in levels.columns]
    if missing:
        t = {
            "skipped": f"the universe's level panel (`bloomberg_universe(params).panel.levels`) "
            f"does not hold {missing}; no loader path yields them without new code under `src/`"
        }
    else:
        t = {
            "source": "No loader builds `SignalInputs.prices` yet (nothing under `src/` constructs "
            "it); the weekly levels are taken as M8 would see them from the Bloomberg loader's "
            "daily levels on the development window (`bloomberg_universe(params).panel.levels`, "
            "the panel `run_experiment` uses): at each rebalance date, the index's last daily "
            "level on or before it, live when 6 days old or less (`trend.MAX_LEVEL_AGE`), no "
            "fill. 53 levels means 53 consecutive live weekly levels (52 returns). The panel is "
            "clipped at DEV_START, so a first level on the window's first day is the clip, not "
            "the index's history.",
            "indices": {
                x: trend_index_report(pd.DatetimeIndex(levels[x].dropna().index), dates)
                for x in tickers
            },
        }
    doc = {
        "task": "HANDOFF task 112",
        "dates": {
            "n": int(len(dates)),
            "first": str(dates[0].date()),
            "last": str(dates[-1].date()),
        },
        "jpmaqs_pull_id": counts.get("pull_id"),
        "growth": g,
        "trend": t,
        "growth_paragraphs": growth_paragraphs(g),
        "trend_paragraphs": [] if t.get("skipped") else trend_paragraphs(t),
        "seconds": time.time() - started,
        "load_before": load_before,
        "load_after": loadavg(),
        "threads": THREADS,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{STEM}.json").write_text(json.dumps(doc, indent=2) + "\n")
    (out / f"{STEM}.md").write_text(markdown(doc))
    print(f"m7-data-check: wrote {out}/{STEM}.md and .json", flush=True)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(OUT_DIR))
    args = ap.parse_args(argv)
    from signal_lab.params import get_params

    return run(get_params(), Path(args.out))


if __name__ == "__main__":
    sys.exit(main())
