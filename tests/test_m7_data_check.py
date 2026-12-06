"""
The pre-M8 data check (HANDOFF task 112, decisions/0077): the release-gap and age statistics to the
day on a hand-built JPMaQS frame, a grade-excluded row not counted as knowable, and a date after
2019-12-31 refused.

Synthetic frames only: no vendor data, nothing on or after 2020-01-01.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from signal_lab.loaders.holdout import HoldoutViolation
from signal_lab.loaders.jpmaqs import build_macro_panel
from signal_lab.params import get_params

SERIES = "USD_MBCSCORE_SA"
PERIODS = pd.to_datetime(
    [
        "2005-01-31",
        "2005-02-28",
        "2005-03-31",
        "2005-04-30",
        "2005-05-31",
        "2005-06-30",
        "2005-07-31",
        "2005-08-31",
    ]
)
LAG = 10  # each period known ten days after it ends


def _dc():
    scripts = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import m7_data_check

    return m7_data_check


def _panel(exclude_may: bool):
    """One row per release; May's release is graded 3 when `exclude_may`."""
    grading = [3.0 if (exclude_may and p.month == 5) else 1.0 for p in PERIODS]
    qdf = pd.DataFrame(
        {
            "cid": "USD",
            "xcat": "MBCSCORE_SA",
            "real_date": PERIODS + pd.Timedelta(days=LAG),
            "value": np.arange(len(PERIODS), dtype=float),
            "grading": grading,
            "eop_lag": float(LAG),
        }
    )
    panel, _ = build_macro_panel(qdf, [SERIES], get_params())
    return panel


def test_release_gaps_to_the_day():
    dc = _dc()
    log = _panel(exclude_may=False).usage_log(pd.Timestamp("2019-12-31"), [SERIES])
    # Feb 10, Mar 10, Apr 10, May 10, Jun 10, Jul 10, Aug 10, Sep 10
    assert dc.release_gaps(log) == [28, 31, 30, 31, 30, 31, 31]
    s = dc.summary(dc.release_gaps(log), limit=30)
    assert s == {"n": 7, "median": 31.0, "p95": 31.0, "max": 31, "above_limit": 4}


def test_a_grade_excluded_row_is_not_knowable():
    dc = _dc()
    log = _panel(exclude_may=True).usage_log(pd.Timestamp("2019-12-31"), [SERIES])
    assert log["period_end"].nunique() == 7
    assert pd.Timestamp("2005-05-31") not in set(pd.DatetimeIndex(log["period_end"]))
    gaps = dc.release_gaps(log)
    assert gaps == [28, 31, 30, 61, 31, 31]
    s = dc.summary(gaps, limit=100)
    assert (s["median"], s["p95"], s["max"], s["above_limit"]) == (31.0, 53.5, 61, 0)


@pytest.mark.parametrize(
    ("exclude_may", "ages"),
    [
        # Jun 17: May 31 known Jun 10 (17 d) unless excluded, then Apr 30 (48 d);
        # Jul 8: May 31 again (38 d) or Apr 30 (69 d); Jul 15: Jun 30 (15 d) either way
        (False, [17, 38, 15]),
        (True, [48, 69, 15]),
    ],
)
def test_ages_at_dates_to_the_day(exclude_may, ages):
    dc = _dc()
    panel = _panel(exclude_may)
    dates = pd.to_datetime(["2005-01-07", "2005-06-17", "2005-07-08", "2005-07-15"])
    states = dc.date_states(panel, [SERIES], dates)[SERIES]
    assert states[0] == {"knowable": False}  # nothing known on Jan 7
    assert [s["age"] for s in states[1:]] == ages
    rep = dc.growth_series_report(
        states, dates, panel.usage_log(pd.Timestamp("2019-12-31"), [SERIES]), SERIES
    )
    assert rep["first_knowable_date"] == "2005-06-17"
    assert rep["first_knowledge_date"] == "2005-02-10"
    assert rep["dates_from_first"] == 3
    assert rep["age_days"]["max"] == max(ages)
    # the six consecutive months ending at the latest period: complete only at Jun 30 (Jan to
    # Jun), and then only when May is not excluded
    six = [s["six"] for s in states[1:]]
    assert six == ([False, False, True] if not exclude_may else [False, False, False])


def test_a_date_after_2019_is_refused():
    dc = _dc()
    params = get_params()
    ok = dc.check_dates(pd.to_datetime(["2019-12-27", "2019-12-31"]), params)
    assert len(ok) == 2
    with pytest.raises(HoldoutViolation):
        dc.check_dates(pd.to_datetime(["2019-12-27", "2020-01-03"]), params)


def test_level_ages_and_the_53_level_run():
    dc = _dc()
    observed = pd.to_datetime(["2005-01-03", "2005-01-07", "2005-01-20"])
    dates = pd.to_datetime(["2004-12-31", "2005-01-07", "2005-01-14", "2005-01-28"])
    ages = dc.level_ages(observed, dates)
    assert np.isnan(ages[0])
    assert list(ages[1:]) == [0.0, 7.0, 8.0]
    assert dc.first_run_end(np.array([True, False, True, True, True]), 3) == 4
    assert dc.first_run_end(np.array([True, True, False]), 3) is None
