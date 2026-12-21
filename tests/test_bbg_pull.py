"""
The Bloomberg puller (decisions/0080 (e), HANDOFF task 125). Every session here is a
fake in this file: `blpapi` is never imported, no terminal is reached, no vendor file
is read. Repos, requests, records and pulls are all built in `tmp_path`.
"""

from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import os
import sys
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO_ROOT / "scripts")]

import bbg_pull as script  # noqa: E402

from signal_lab.params import get_params  # noqa: E402

SENTINEL = 123.456789
RID = "BBG-2027-0001"
LOG_HEADER = script.LOG_HEADER


# ------------------------------------------------------------------ the fake session


class El:
    """The subset of a blpapi Element the puller reads."""

    def __init__(self, name="", children=None, values=None):
        self._name, self._d, self._v = name, children or {}, values or []

    def hasElement(self, n):  # noqa: N802
        return n in self._d

    def getElement(self, n):  # noqa: N802
        if isinstance(n, int):
            key = list(self._d)[n]
            return _wrap(key, self._d[key])
        return _wrap(n, self._d[n])

    def getElementAsString(self, n):  # noqa: N802
        return self._d[n]

    getElementAsFloat = getElementAsDatetime = getElementAsString  # noqa: N815

    def numValues(self):  # noqa: N802
        return len(self._v)

    def getValueAsElement(self, i):  # noqa: N802
        return _wrap("", self._v[i])

    def numElements(self):  # noqa: N802
        return len(self._d)

    def name(self):
        return self._name


def _wrap(name, value):
    if isinstance(value, El):
        return value
    if isinstance(value, dict):
        return El(name, children=value)
    if isinstance(value, list):
        return El(name, values=value)
    return El(name)  # a scalar element: only its name() is read


class Msg(El):
    pass


def sec_msg(sec, points=None, error=False, field_exc=None):
    """points: {field: [(date, value), ...]} -> one HistoricalData securityData message."""
    sd: dict = {"security": sec}
    if error:
        sd["securityError"] = {"category": "BAD_SEC"}
    if field_exc:
        sd["fieldExceptions"] = [
            {"fieldId": field_exc, "errorInfo": {"category": "NOT_AUTHORIZED"}}
        ]
    by_date: dict = {}
    for f, pts in (points or {}).items():
        for d, v in pts:
            by_date.setdefault(d, {"date": d})[f] = v
    sd["fieldData"] = [by_date[d] for d in sorted(by_date)]
    return Msg(children={"securityData": El("securityData", children=sd)})


def response_error():
    return Msg(children={"responseError": {"category": "LIMIT"}})


class Event:
    def __init__(self, etype, msgs):
        self._t, self._m = etype, msgs

    def eventType(self):  # noqa: N802
        return self._t

    def __iter__(self):
        return iter(self._m)


class Req:
    def __init__(self):
        self.lists = {"securities": [], "fields": []}
        self.sets = {}

    def getElement(self, n):  # noqa: N802
        outer = self

        class _L:
            def appendValue(self, v):  # noqa: N802
                outer.lists[n].append(v)

        return _L()

    def set(self, k, v):
        self.sets[k] = v


class FakeSession:
    def __init__(self, msgs):
        self.msgs, self.req, self.stopped = msgs, Req(), False

    def start(self):
        return True

    def openService(self, name):  # noqa: N802
        return True

    def getService(self, name):  # noqa: N802
        req = self.req

        class _S:
            def createRequest(self, kind):  # noqa: N802
                assert kind == "HistoricalDataRequest"
                return req

        return _S()

    def sendRequest(self, req):  # noqa: N802
        pass

    def nextEvent(self, timeout=0):  # noqa: N802
        return Event(script.EV_RESPONSE, self.msgs)

    def stop(self):
        self.stopped = True


def d(day: int) -> date:
    return date(2019, 1, day)


def good_msgs(securities=("TEST1 Index", "TEST2 Index"), fields=("PX_LAST",)):
    pts = [(d(2), SENTINEL), (d(3), SENTINEL + 1), (d(7), SENTINEL + 2)]
    return [sec_msg(s, {f: pts for f in fields}) for s in securities]


# ------------------------------------------------------------------ the repo fixture

BASE = {
    "request_id": RID,
    "purpose": "test",
    "request_type": "HistoricalDataRequest",
    "securities": ["TEST1 Index", "TEST2 Index"],
    "fields": ["PX_LAST"],
    "start_date": "2019-01-01",
    "end_date": "2019-01-31",
    "periodicity": "DAILY",
    "non_trading_day_fill": "ACTIVE_DAYS_ONLY",
    "overrides": [],
    "currency": None,
}


def git(repo, *args):
    done = script.git(repo, *args)
    assert done.returncode == 0, done.stderr


def sha_of(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode()).hexdigest()


def make_repo(tmp_path, request=None, approval="ok", crlf=False, commit=True):
    repo = tmp_path / "repo"
    (repo / "decisions" / "proposed").mkdir(parents=True)
    (repo / "data" / "requests" / "bloomberg").mkdir(parents=True)
    (repo / "data" / "universe").mkdir(parents=True)
    (repo / "data" / "universe" / "bbg_pull_log.csv").write_text(LOG_HEADER + "\n")
    doc = {**BASE, **(request or {})}
    text = yaml.safe_dump(doc, sort_keys=False)
    if crlf:
        text = text.replace("\n", "\r\n")
    (repo / "data" / "requests" / "bloomberg" / f"{RID}.yaml").write_bytes(text.encode())
    line = f"bbg-pull-approved: {RID} sha256={sha_of(text)}\n"
    owner = "**Owner ruling, 2026-12-22 (chat):** approved.\n\n"
    record = {
        "ok": ("decisions/0099-x.md", owner + line),
        "none": ("decisions/0099-x.md", owner + "nothing here\n"),
        "proposed": ("decisions/proposed/0099-x.md", owner + line),
        "delegated": (
            "decisions/0099-x.md",
            owner + "**Delegated ruling, 2026-12-22, agent** basis.\n\n" + line,
        ),
        "noheading": ("decisions/0099-x.md", "# x\n\n" + line),
        "badhash": (
            "decisions/0099-x.md",
            owner + f"bbg-pull-approved: {RID} sha256={'0' * 64}\n",
        ),
    }[approval]
    (repo / record[0]).write_text(record[1])
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "t@example.com")
    git(repo, "config", "user.name", "t")
    if commit:
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "x")
    return repo


def run(repo, tmp_path, *flags, msgs=None, **kw):
    """main() with a fake session; returns (rc, session or None)."""
    box = {}

    def factory(host, port):
        box["host"], box["port"] = host, port
        box["s"] = FakeSession(good_msgs() if msgs is None else msgs)
        return box["s"]

    kw.setdefault("env", {})
    kw.setdefault("isatty", lambda: True)
    kw.setdefault("input_fn", lambda _p: RID)
    kw.setdefault("lock_path", tmp_path / "lock")
    kw.setdefault("now", datetime(2027, 1, 5, 12, 0, 0, tzinfo=UTC))
    kw.setdefault("params", get_params())
    sf = kw.pop("session_factory", factory)
    rc = script.main(["--request", RID, *flags], session_factory=sf, repo_root=repo, **kw)
    return rc, box.get("s")


def pulls(repo):
    root = repo / "data" / "raw" / "bloomberg" / "pulls"
    return sorted(root.rglob("*")) if root.exists() else []


def log_lines(repo):
    return (repo / "data" / "universe" / "bbg_pull_log.csv").read_text().splitlines()


def params_with(**sdk_or_top):
    p = get_params()
    ds = copy.deepcopy(p.data_sources)
    src = ds["sources"]["bloomberg"]
    for k, v in sdk_or_top.items():
        if k == "host":
            src["sdk"]["host"] = v
        else:
            src[k] = v
    return replace(p, data_sources=ds)


# ------------------------------------------------------------------ the request schema


def test_request_schema_refuses_unknown_key(tmp_path, capsys):
    repo = make_repo(tmp_path, {"sneaky": 1})
    assert run(repo, tmp_path, "--dry-run")[0] == 1
    assert "sneaky" in capsys.readouterr().err


@pytest.mark.parametrize(
    "patch",
    [{"overrides": [{"x": "y"}]}, {"non_trading_day_fill": "NIL_VALUE"}, {"currency": "USD"}],
)
def test_request_refuses_override_fill_or_currency(tmp_path, patch, capsys):
    repo = make_repo(tmp_path, patch)
    assert run(repo, tmp_path, "--dry-run")[0] == 1
    assert "REFUSED" in capsys.readouterr().err


def test_request_refuses_end_on_or_after_holdout(tmp_path, capsys):
    from signal_lab.loaders.holdout import holdout_start

    h = holdout_start().date()
    repo = make_repo(tmp_path, {"end_date": h.isoformat()})
    assert run(repo, tmp_path, "--dry-run")[0] == 1
    assert "holdout" in capsys.readouterr().err
    repo2 = make_repo(tmp_path / "b", {"end_date": (h - timedelta(days=1)).isoformat()})
    assert run(repo2, tmp_path, "--dry-run")[0] == 0


def test_request_refuses_over_caps(tmp_path, capsys):
    repo = make_repo(tmp_path, {"securities": [f"S{i} Index" for i in range(51)]})
    assert run(repo, tmp_path, "--dry-run")[0] == 1
    assert "cap" in capsys.readouterr().err
    repo2 = make_repo(tmp_path / "b", {"fields": [f"F{i}" for i in range(11)]})
    assert run(repo2, tmp_path, "--dry-run")[0] == 1


# ------------------------------------------------------------------ approval


def test_unapproved_request_refuses(tmp_path, capsys):
    assert run(make_repo(tmp_path, approval="none"), tmp_path, "--dry-run")[0] == 1
    assert "no approval" in capsys.readouterr().err


def test_approval_in_proposed_refuses(tmp_path):
    assert run(make_repo(tmp_path, approval="proposed"), tmp_path, "--dry-run")[0] == 1


@pytest.mark.parametrize("kind", ["delegated", "noheading"])
def test_approval_outside_owner_ruling_refuses(tmp_path, kind):
    assert run(make_repo(tmp_path, approval=kind), tmp_path, "--dry-run")[0] == 1


def test_approval_hash_mismatch_refuses(tmp_path):
    repo = make_repo(tmp_path)
    path = repo / "data" / "requests" / "bloomberg" / f"{RID}.yaml"
    path.write_text(path.read_text().replace("purpose: test", "purpose: edited"))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "edit after approval")
    assert run(repo, tmp_path, "--dry-run")[0] == 1
    assert run(make_repo(tmp_path / "b", approval="badhash"), tmp_path, "--dry-run")[0] == 1


def test_approval_hash_ignores_crlf(tmp_path):
    text = "a: 1\nb: 2\n"
    p = tmp_path / "x.yaml"
    p.write_bytes(text.encode())
    lf = script.request_sha256(p)
    p.write_bytes(text.replace("\n", "\r\n").encode())
    assert script.request_sha256(p) == lf
    # and a CRLF request approved by its LF hash passes end to end
    assert run(make_repo(tmp_path / "c", crlf=True), tmp_path, "--dry-run")[0] == 0


def test_uncommitted_request_refuses(tmp_path, capsys):
    assert run(make_repo(tmp_path, commit=False), tmp_path, "--dry-run")[0] == 1
    assert "REFUSED" in capsys.readouterr().err
    repo = make_repo(tmp_path / "b")
    path = repo / "data" / "requests" / "bloomberg" / f"{RID}.yaml"
    path.write_text(path.read_text() + "\n")  # modified in the work tree, not committed
    assert run(repo, tmp_path, "--dry-run")[0] == 1


# ------------------------------------------------------------------ the dry run


def test_dry_run_makes_no_session(tmp_path):
    def boom(host, port):
        raise AssertionError("a session was opened on a dry run")

    sys.modules.pop("blpapi", None)
    rc, _ = run(make_repo(tmp_path), tmp_path, "--dry-run", session_factory=boom)
    assert rc == 0
    assert "blpapi" not in sys.modules


def test_dry_run_prints_counts_only(tmp_path, capsys):
    rc, session = run(make_repo(tmp_path), tmp_path, "--dry-run")
    out = capsys.readouterr()
    assert rc == 0 and session is None
    assert "dry run: OK" in out.out
    assert "estimated data points" in out.out
    for text in (out.out, out.err):
        assert "123.45" not in text


def test_host_other_than_localhost_refuses(tmp_path, capsys):
    rc, session = run(
        make_repo(tmp_path), tmp_path, "--pull", params=params_with(host="example.com")
    )
    assert rc == 1 and session is None
    assert "allowed_hosts" in capsys.readouterr().err


@pytest.mark.parametrize("patch", [{"kind": "file"}, {"network": False}])
def test_kind_or_network_wrong_refuses(tmp_path, patch):
    rc, session = run(make_repo(tmp_path), tmp_path, "--pull", params=params_with(**patch))
    assert rc == 1 and session is None


# ------------------------------------------------------------------ not the owner's shell


def test_refuses_under_nightly_env(tmp_path, capsys):
    rc, session = run(make_repo(tmp_path), tmp_path, "--pull", env={"SIGNAL_LAB_LOCK_HELD": "1"})
    assert rc == 1 and session is None
    assert "nightly" in capsys.readouterr().err


def test_refuses_while_running_marker_fresh(tmp_path):
    repo = make_repo(tmp_path)
    marker = repo / "results" / "audit" / "_nightly" / "RUNNING"
    marker.parent.mkdir(parents=True)
    marker.write_text("x")
    now = datetime.now(UTC)
    rc, session = run(repo, tmp_path, "--pull", now=now)
    assert rc == 1 and session is None
    old = (now - timedelta(minutes=6)).timestamp()
    os.utime(marker, (old, old))
    rc, session = run(repo, tmp_path, "--pull", now=now)
    assert rc == 0 and session is not None


def test_refuses_when_lock_held(tmp_path, capsys):
    lock = tmp_path / "lock"
    with lock.open("w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rc, session = run(make_repo(tmp_path), tmp_path, "--pull", lock_path=lock)
    assert rc == 1 and session is None
    assert "lock" in capsys.readouterr().err


def test_refuses_without_tty(tmp_path):
    rc, session = run(make_repo(tmp_path), tmp_path, "--pull", isatty=lambda: False)
    assert rc == 1 and session is None


def test_confirmation_must_match(tmp_path):
    repo = make_repo(tmp_path)
    rc, session = run(repo, tmp_path, "--pull", input_fn=lambda _p: "yes")
    assert rc == 1 and session is None and pulls(repo) == []
    rc, session = run(repo, tmp_path, "--pull")
    assert rc == 0 and session is not None


def test_confirmation_prompt_after_estimate(tmp_path, capsys):
    run(make_repo(tmp_path), tmp_path, "--pull")
    assert "estimated data points" in capsys.readouterr().out


# ------------------------------------------------------------------ the pull


def test_request_elements_are_exact(tmp_path):
    rc, session = run(make_repo(tmp_path), tmp_path, "--pull")
    assert rc == 0
    assert session.req.lists == {
        "securities": ["TEST1 Index", "TEST2 Index"],
        "fields": ["PX_LAST"],
    }
    assert session.req.sets == {
        "startDate": "20190101",
        "endDate": "20190131",
        "periodicitySelection": "DAILY",
        "nonTradingDayFillOption": "ACTIVE_DAYS_ONLY",
    }
    assert session.stopped


def test_security_error_refuses_nothing_written(tmp_path):
    repo = make_repo(tmp_path)
    msgs = [
        sec_msg("TEST1 Index", {"PX_LAST": [(d(2), SENTINEL)]}),
        sec_msg("TEST2 Index", error=True),
    ]
    rc, _ = run(repo, tmp_path, "--pull", msgs=msgs)
    assert rc == 1 and pulls(repo) == [] and log_lines(repo) == [LOG_HEADER]


def test_field_exception_refuses_nothing_written(tmp_path):
    repo = make_repo(tmp_path)
    msgs = [sec_msg("TEST1 Index", field_exc="PX_LAST"), good_msgs(("TEST2 Index",))[0]]
    rc, _ = run(repo, tmp_path, "--pull", msgs=msgs)
    assert rc == 1 and pulls(repo) == [] and log_lines(repo) == [LOG_HEADER]


def test_response_error_refuses_whole_pull(tmp_path, capsys):
    repo = make_repo(tmp_path)
    rc, _ = run(repo, tmp_path, "--pull", msgs=[*good_msgs(), response_error()])
    assert rc == 1 and pulls(repo) == [] and log_lines(repo) == [LOG_HEADER]
    assert "responseError" in capsys.readouterr().err


def test_unrequested_security_or_field_refuses(tmp_path):
    repo = make_repo(tmp_path)
    rc, _ = run(repo, tmp_path, "--pull", msgs=[*good_msgs(), good_msgs(("EXTRA Index",))[0]])
    assert rc == 1 and pulls(repo) == []
    extra_field = [
        sec_msg("TEST1 Index", {"PX_LAST": [(d(2), 1.0)], "PX_OPEN": [(d(2), 2.0)]}),
        good_msgs(("TEST2 Index",))[0],
    ]
    assert run(repo, tmp_path, "--pull", msgs=extra_field)[0] == 1
    assert pulls(repo) == []


def test_holdout_date_in_response_refuses(tmp_path, capsys):
    from signal_lab.loaders.holdout import holdout_start

    repo = make_repo(tmp_path)
    h = holdout_start().date()
    msgs = [
        sec_msg("TEST1 Index", {"PX_LAST": [(d(2), 1.0), (h, 2.0)]}),
        good_msgs(("TEST2 Index",))[0],
    ]
    rc, _ = run(repo, tmp_path, "--pull", msgs=msgs)
    assert rc == 1 and pulls(repo) == [] and log_lines(repo) == [LOG_HEADER]
    assert "holdout" in capsys.readouterr().err


def test_empty_field_written_and_counted(tmp_path):
    repo = make_repo(tmp_path, {"securities": ["TEST1 Index"], "fields": ["PX_LAST", "PX_VOLUME"]})
    msgs = [sec_msg("TEST1 Index", {"PX_LAST": [(d(2), SENTINEL)]})]
    rc, _ = run(repo, tmp_path, "--pull", msgs=msgs)
    assert rc == 0
    row = log_lines(repo)[1].split(",")
    cols = LOG_HEADER.split(",")
    rec = dict(zip(cols, row, strict=True))
    assert rec["n_empty_ticker_fields"] == "1" and rec["n_ticker_fields"] == "2"
    manifest = next(p for p in pulls(repo) if p.name == "pull_manifest.json")
    m = json.loads(manifest.read_text())
    assert m["rows_per_ticker_field"]["TEST1 Index|PX_VOLUME"] == 0
    assert m["first_date"]["TEST1 Index|PX_VOLUME"] is None


def test_no_fill(tmp_path):
    repo = make_repo(tmp_path, {"securities": ["TEST1 Index"]})
    rc, _ = run(repo, tmp_path, "--pull", msgs=good_msgs(("TEST1 Index",)))
    assert rc == 0
    text = next(p for p in pulls(repo) if p.name == "values.csv").read_text()
    assert "2019-01-04" not in text and "2019-01-03" in text and "2019-01-07" in text


def test_output_layout_and_manifest(tmp_path):
    repo = make_repo(tmp_path)
    rc, _ = run(repo, tmp_path, "--pull")
    assert rc == 0
    folder = next(p for p in pulls(repo) if p.name.startswith("P-"))
    raw = (folder / "values.csv").read_bytes()
    assert b"\r" not in raw
    lines = raw.decode().splitlines()
    assert lines[0] == "date,ticker,field,value"
    body = [ln.split(",") for ln in lines[1:]]
    assert body == sorted(body, key=lambda r: (r[1], r[2], r[0]))
    assert body[0] == ["2019-01-02", "TEST1 Index", "PX_LAST", repr(SENTINEL)]
    m = json.loads((folder / "pull_manifest.json").read_text())
    for key in (
        "pull_id request_id request_sha256 approved_by utc_start utc_end blpapi_version host port "
        "n_rows rows_per_ticker_field first_date last_date values_sha256 file_sha256"
    ).split():
        assert key in m
    assert m["n_rows"] == 6 and m["host"] == "localhost"
    log = log_lines(repo)
    assert len(log) == 2
    rec = dict(zip(LOG_HEADER.split(","), log[1].split(","), strict=True))
    assert rec["values_sha256"] == m["values_sha256"] and rec["file_sha256"] == m["file_sha256"]
    assert rec["n_data_points"] == rec["n_rows"] == "6"
    assert "123.456" not in log[1]


def test_existing_pull_folder_not_overwritten(tmp_path, capsys):
    repo = make_repo(tmp_path)
    now = datetime(2027, 1, 5, 12, 0, 0, tzinfo=UTC)
    assert run(repo, tmp_path, "--pull", now=now)[0] == 0
    assert run(repo, tmp_path, "--pull", now=now)[0] == 1
    assert "never overwritten" in capsys.readouterr().err
    assert len(log_lines(repo)) == 2


def test_failure_mid_write_leaves_nothing(tmp_path, monkeypatch):
    from signal_lab.loaders import bbg_pulled

    def boom(frame):
        raise OSError("disk")

    monkeypatch.setattr(bbg_pulled, "canonical_values_sha256", boom)
    repo = make_repo(tmp_path)
    with pytest.raises(OSError):
        run(repo, tmp_path, "--pull")
    assert [p for p in pulls(repo) if p.name != RID] == []  # no pull, no temp folder
    assert log_lines(repo) == [LOG_HEADER]
    assert [p for p in pulls(repo) if p.name != RID] == []
    assert not any("P-" in p.name for p in pulls(repo))
    assert log_lines(repo) == [LOG_HEADER]
