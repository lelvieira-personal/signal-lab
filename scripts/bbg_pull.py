#!/usr/bin/env python3
"""
The lab's own Bloomberg puller (decisions/0080, HANDOFF task 125; decisions/0071 option (c)).

THE OWNER RUNS --pull, in their own interactive shell, on the machine with the
licensed terminal. Never under scripts/nightly/ or the exec server.

    make bbg-pull-dry REQUEST=BBG-2027-0001     checks only: no connection, no blpapi
    make bbg-pull     REQUEST=BBG-2027-0001     the pull (asks you to type the id)

A request is `data/requests/bloomberg/<request_id>.yaml`. It is pulled only if it
is committed and unchanged, a record under `decisions/` (not `proposed/`) carries
the line `bbg-pull-approved: <request_id> sha256=<hash>` inside an Owner ruling
section, it passes the schema, the holdout and the caps, and `params/` reads
`kind: sdk`, `network: localhost`. Host and port come from params only.

It writes, only on success, `<pulls_dir>/<request_id>/<pull_id>/values.csv` and
`pull_manifest.json`, and appends one row to the committed pull log. It prints
counts, dates and hashes, never a value.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from importlib import metadata
from pathlib import Path

import _bootstrap  # noqa: F401

REQUEST_ID_RE = re.compile(r"^BBG-\d{4}-\d{4}$")
APPROVAL_RE = re.compile(r"^\s*bbg-pull-approved:\s*(\S+)\s+sha256=([0-9a-f]{64})\s*$")
REQUEST_KEYS = (
    "request_id",
    "purpose",
    "request_type",
    "securities",
    "fields",
    "start_date",
    "end_date",
    "periodicity",
    "non_trading_day_fill",
    "overrides",
    "currency",
)
PERIODICITIES = ("DAILY", "WEEKLY", "MONTHLY")
LOG_HEADER = (
    "request_id,pull_id,utc_time,n_rows,n_data_points,n_ticker_fields,"
    "n_empty_ticker_fields,values_sha256,file_sha256"
)
# blpapi.Event.RESPONSE / PARTIAL_RESPONSE / TIMEOUT, so tests and the dry run never import blpapi.
EV_RESPONSE, EV_PARTIAL, EV_TIMEOUT = 5, 6, 10
RUNNING_FRESH_SECONDS = 300
MAX_TIMEOUTS = 60


class Refused(Exception):
    """The pull is refused; the message is the reason. Nothing is written."""


# ---------------------------------------------------------------- the session


def default_session_factory(host: str, port: int):
    """The Desktop API session. `blpapi` is imported here and nowhere else."""
    import blpapi  # noqa: PLC0415 -- lazy by design

    options = blpapi.SessionOptions()
    options.setServerHost(host)
    options.setServerPort(port)
    return blpapi.Session(options)


def blpapi_version() -> str:
    try:
        return metadata.version("blpapi")
    except metadata.PackageNotFoundError:
        return "unknown"


# ---------------------------------------------------------------- request file


def request_sha256(path: Path) -> str:
    """SHA-256 of the request file with line endings normalised to LF."""
    import hashlib

    data = Path(path).read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def resolve_request(arg: str, repo_root: Path, requests_dir: str) -> Path:
    if REQUEST_ID_RE.match(arg):
        return repo_root / requests_dir / f"{arg}.yaml"
    return Path(arg)


def _is_str_list(value) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) and v for v in value)


def load_request(path: Path, params, caps: tuple[int, int]) -> dict:
    """Read and validate a request file against the schema of decisions/0080 (b)."""
    import yaml

    from signal_lab.loaders.holdout import holdout_start

    try:
        doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise Refused(f"the request cannot be read: {type(exc).__name__}") from exc
    if not isinstance(doc, dict):
        raise Refused("the request is not a mapping")
    for key in doc:
        if key not in REQUEST_KEYS:
            raise Refused(f"unknown key in the request: {key!r}")
    for key in REQUEST_KEYS:
        if key not in doc:
            raise Refused(f"key missing from the request: {key!r}")

    if not isinstance(doc["request_id"], str) or not REQUEST_ID_RE.match(doc["request_id"]):
        raise Refused("request_id must look like BBG-YYYY-NNNN")
    if Path(path).stem != doc["request_id"]:
        raise Refused("the file name must be <request_id>.yaml")
    if not isinstance(doc["purpose"], str) or not doc["purpose"].strip():
        raise Refused("purpose must be a non-empty string")
    if doc["request_type"] != "HistoricalDataRequest":
        raise Refused("request_type must be HistoricalDataRequest")
    if not _is_str_list(doc["securities"]):
        raise Refused("securities must be a non-empty list of strings")
    if not _is_str_list(doc["fields"]):
        raise Refused("fields must be a non-empty list of strings")
    if doc["periodicity"] not in PERIODICITIES:
        raise Refused(f"periodicity must be one of {PERIODICITIES}")
    if doc["non_trading_day_fill"] != "ACTIVE_DAYS_ONLY":
        raise Refused("non_trading_day_fill must be ACTIVE_DAYS_ONLY (no fill)")
    if doc["overrides"] != []:
        raise Refused("overrides must be empty: no override is allowed")
    if doc["currency"] is not None:
        raise Refused("currency must be null: conversion is the loader's (decisions/0053, 0056)")
    max_sec, max_fld = caps
    if len(doc["securities"]) > max_sec:
        raise Refused(f"{len(doc['securities'])} securities exceed the cap of {max_sec}")
    if len(doc["fields"]) > max_fld:
        raise Refused(f"{len(doc['fields'])} fields exceed the cap of {max_fld}")
    try:
        start = date.fromisoformat(str(doc["start_date"]))
        end = date.fromisoformat(str(doc["end_date"]))
    except ValueError as exc:
        raise Refused("start_date and end_date must be ISO dates") from exc
    if end < start:
        raise Refused("end_date is before start_date")
    last_allowed = (holdout_start(params) - timedelta(days=1)).date()
    if end > last_allowed:
        raise Refused(
            f"end_date {end} is after {last_allowed}, the day before the holdout "
            f"({holdout_start(params).date()})"
        )
    doc["_start"], doc["_end"] = start, end
    return doc


def estimate_points(doc: dict) -> tuple[int, int]:
    """(weekdays in the window, securities x fields x weekdays)."""
    import numpy as np

    weekdays = int(np.busday_count(doc["_start"], doc["_end"] + timedelta(days=1)))
    return weekdays, weekdays * len(doc["securities"]) * len(doc["fields"])


# ---------------------------------------------------------------- params and approval


def check_params(params) -> dict:
    src = params.get("data_sources.sources.bloomberg", None)
    if not isinstance(src, dict):
        raise Refused("params/data_sources.yaml has no sources.bloomberg")
    if src.get("kind") != "sdk":
        raise Refused("sources.bloomberg.kind is not sdk")
    if src.get("network") != "localhost":
        raise Refused("sources.bloomberg.network is not localhost")
    if src.get("enabled") is not True:
        raise Refused("sources.bloomberg.enabled is not true")
    sdk = src.get("sdk")
    if not isinstance(sdk, dict):
        raise Refused("sources.bloomberg.sdk is missing")
    host = sdk.get("host")
    if host not in (sdk.get("allowed_hosts") or []):
        raise Refused(f"host {host!r} is not in sources.bloomberg.sdk.allowed_hosts")
    if "HistoricalDataRequest" not in (sdk.get("request_types") or []):
        raise Refused("HistoricalDataRequest is not in sources.bloomberg.sdk.request_types")
    return sdk


def git(repo_root: Path, *args: str) -> subprocess.CompletedProcess:
    """One git call in `repo_root`, output captured. Tests build their temporary repos with it."""
    return subprocess.run(["git", *args], cwd=repo_root, capture_output=True, text=True)


def check_committed(path: Path, repo_root: Path) -> None:
    rel = os.path.relpath(Path(path).resolve(), repo_root.resolve())
    status = subprocess.run(
        ["git", "status", "--porcelain", "--", rel], cwd=repo_root, capture_output=True, text=True
    )
    if status.returncode != 0 or status.stdout.strip():
        raise Refused("the request file is modified or untracked in the work tree")
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", rel],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    if tracked.returncode != 0:
        raise Refused("the request file is not committed")


def find_approval(request_id: str, sha: str, decisions_dir: Path) -> Path:
    """The record whose Owner ruling section holds the exact approval line."""
    wanted = (request_id, sha)
    for record in sorted(Path(decisions_dir).glob("*.md")):  # not decisions/proposed/
        lines = record.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            m = APPROVAL_RE.match(line)
            if not m or (m.group(1), m.group(2)) != wanted:
                continue
            owner = delegated = None
            for j in range(i - 1, -1, -1):
                stripped = lines[j].lstrip()
                if owner is None and (
                    stripped.startswith("**Owner ruling") or stripped.startswith("## Owner ruling")
                ):
                    owner = j
                if delegated is None and stripped.startswith("**Delegated ruling"):
                    delegated = j
                if owner is not None:
                    break
            if owner is None:
                continue
            if delegated is not None and delegated > owner:
                continue
            return record
    raise Refused(
        "no approval: no record under decisions/ holds the line "
        f"'bbg-pull-approved: {request_id} sha256={sha}' inside an Owner ruling section"
    )


def dry_checks(args_request: str, params, repo_root: Path, decisions_dir: Path | None = None):
    """The checks both modes make. Returns (sdk, request, path, sha, approving record)."""
    sdk = check_params(params)
    path = resolve_request(args_request, repo_root, sdk["requests_dir"])
    if not path.exists():
        raise Refused(f"no such request file: {path.name}")
    request = load_request(path, params, (int(sdk["max_securities"]), int(sdk["max_fields"])))
    check_committed(path, repo_root)
    sha = request_sha256(path)
    record = find_approval(request["request_id"], sha, decisions_dir or repo_root / "decisions")
    return sdk, request, path, sha, record


def print_summary(request: dict, sha: str, record: Path, repo_root: Path) -> None:
    weekdays, points = estimate_points(request)
    try:
        shown = record.resolve().relative_to(repo_root.resolve())
    except ValueError:
        shown = record
    print(
        f"request {request['request_id']}  sha256 {sha[:16]}\n"
        f"approved by {shown}\n"
        f"{len(request['securities'])} securities, {len(request['fields'])} fields, "
        f"{weekdays} weekdays, {request['_start']} to {request['_end']}\n"
        f"estimated data points (securities x fields x weekdays): {points}",
        flush=True,
    )


# ---------------------------------------------------------------- interactive refusals


def refuse_unless_interactive(repo_root: Path, env, isatty, now_ts: float, lock_path: Path):
    """The four 'not the owner's shell' tests. Returns the held lock file."""
    if env.get("SIGNAL_LAB_LOCK_HELD"):
        raise Refused("SIGNAL_LAB_LOCK_HELD is set: this is a nightly run, not the owner's shell")
    running = repo_root / "results" / "audit" / "_nightly" / "RUNNING"
    if running.exists() and now_ts - running.stat().st_mtime < RUNNING_FRESH_SECONDS:
        raise Refused("results/audit/_nightly/RUNNING is fresh: a nightly run is live")
    if not isatty():
        raise Refused("stdin or stdout is not a terminal: --pull runs only interactively")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = lock_path.open("w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        fh.close()
        raise Refused("the lab's lock (~/.locks/signal-lab.lock) is held by another run") from exc
    return fh


# ---------------------------------------------------------------- the request to the API


def _fmt(d: date) -> str:
    return d.strftime("%Y%m%d")


def send_request(session, sdk: dict, request: dict) -> list[dict]:
    """
    Send the one HistoricalDataRequest and collect the points. Raises Refused on any
    error element. Returns [{'security','field','date','value'}, ...] -- no fill.
    """
    import pandas as pd

    securities, fields = request["securities"], request["fields"]
    if not session.start():
        raise Refused("the session did not start (is the terminal running and logged in?)")
    if not session.openService(sdk["service"]):
        raise Refused(f"the service {sdk['service']} did not open")
    req = session.getService(sdk["service"]).createRequest("HistoricalDataRequest")
    for s in securities:
        req.getElement("securities").appendValue(s)
    for f in fields:
        req.getElement("fields").appendValue(f)
    req.set("startDate", _fmt(request["_start"]))
    req.set("endDate", _fmt(request["_end"]))
    req.set("periodicitySelection", request["periodicity"])
    req.set("nonTradingDayFillOption", request["non_trading_day_fill"])
    session.sendRequest(req)

    rows: list[dict] = []
    seen: set[str] = set()
    problems: list[str] = []
    timeouts = 0
    while True:
        event = session.nextEvent(1000)
        etype = event.eventType()
        if etype == EV_TIMEOUT:
            timeouts += 1
            if timeouts > MAX_TIMEOUTS:
                raise Refused("no response from the terminal (timed out)")
            continue
        if etype in (EV_RESPONSE, EV_PARTIAL):
            for msg in event:
                if msg.hasElement("responseError"):
                    problems.append(f"responseError{_category(msg.getElement('responseError'))}")
                    continue
                if not msg.hasElement("securityData"):
                    continue
                _read_security(
                    msg.getElement("securityData"), securities, fields, rows, seen, problems
                )
        if etype == EV_RESPONSE:
            break
    for s in securities:
        if s not in seen:
            problems.append(f"no securityData for requested security {s!r}")
    if problems:
        raise Refused("the response is refused: " + "; ".join(problems))
    # a date is a date: normalise here so the rest of the script sees ISO strings
    for r in rows:
        r["date"] = pd.Timestamp(r["date"]).date().isoformat()
    return rows


def _category(element) -> str:
    try:
        return f" ({element.getElementAsString('category')})"
    except Exception:  # noqa: BLE001 -- the category is a courtesy
        return ""


def _read_security(sd, securities, fields, rows, seen, problems) -> None:
    sec = sd.getElementAsString("security")
    if sec not in securities:
        problems.append(f"the response names a security that was not requested: {sec!r}")
        return
    seen.add(sec)
    if sd.hasElement("securityError"):
        problems.append(f"securityError on {sec!r}{_category(sd.getElement('securityError'))}")
        return
    if sd.hasElement("fieldExceptions"):
        fe = sd.getElement("fieldExceptions")
        for i in range(fe.numValues()):
            e = fe.getValueAsElement(i)
            fid = e.getElementAsString("fieldId")
            cat = _category(e.getElement("errorInfo")) if e.hasElement("errorInfo") else ""
            problems.append(f"fieldException on {sec!r} field {fid!r}{cat}")
        return
    if not sd.hasElement("fieldData"):
        return
    fd = sd.getElement("fieldData")
    for i in range(fd.numValues()):
        pt = fd.getValueAsElement(i)
        d = pt.getElementAsDatetime("date")
        for j in range(pt.numElements()):
            name = str(pt.getElement(j).name())
            if name == "date":
                continue
            if name not in fields:
                problems.append(f"the response carries a field that was not requested: {name!r}")
                continue
            value = pt.getElementAsFloat(name)
            if value != value:  # NaN is a missing point, never a row
                continue
            rows.append({"security": sec, "field": name, "date": d, "value": float(value)})


# ---------------------------------------------------------------- writing


def write_pull(
    rows,
    request,
    sha,
    record,
    sdk,
    pulls_root,
    log_path,
    pull_id,
    utc_start,
    utc_end,
    repo_root: Path,
):
    import pandas as pd

    from signal_lab.loaders import bbg_pulled
    from signal_lab.loaders.holdout import enforce_holdout, holdout_start

    frame = pd.DataFrame(
        {
            "date": [r["date"] for r in rows],
            "ticker": [r["security"] for r in rows],
            "field": [r["field"] for r in rows],
            "value": [r["value"] for r in rows],
        },
        columns=bbg_pulled.COLUMNS,
    )
    if len(frame):
        frame["date"] = pd.to_datetime(frame["date"])
        if frame["date"].max() >= holdout_start(None):
            raise Refused(
                f"the response reaches {frame['date'].max().date()}, on or after the holdout; "
                "nothing on or after it may be stored"
            )
        enforce_holdout(frame["date"], None, what="bbg pull")
    frame = frame.sort_values(["ticker", "field", "date"]).reset_index(drop=True)

    target_dir = Path(pulls_root) / request["request_id"]
    final = target_dir / pull_id
    if final.exists():
        raise Refused(f"{final.name} exists; a pull is never overwritten")
    tmp = target_dir / f".{pull_id}.tmp"
    n_empty = 0
    per: dict[str, int] = {}
    firsts: dict[str, str | None] = {}
    lasts: dict[str, str | None] = {}
    counts = frame.groupby(["ticker", "field"]).size().to_dict() if len(frame) else {}
    for s in request["securities"]:
        for f in request["fields"]:
            key = f"{s}|{f}"
            n = int(counts.get((s, f), 0))
            per[key] = n
            if n == 0:
                n_empty += 1
                firsts[key] = lasts[key] = None
            else:
                sub = frame[(frame["ticker"] == s) & (frame["field"] == f)]["date"]
                firsts[key], lasts[key] = str(sub.min().date()), str(sub.max().date())
    n_tf = len(request["securities"]) * len(request["fields"])

    target_dir.mkdir(parents=True, exist_ok=True)
    tmp.mkdir()
    try:
        lines = ["date,ticker,field,value\n"]
        for d, t, f, v in zip(
            frame["date"], frame["ticker"], frame["field"], frame["value"], strict=True
        ):
            lines.append(f"{d.date().isoformat()},{t},{f},{float(v)!r}\n")
        with (tmp / bbg_pulled.VALUES_NAME).open("w", encoding="utf-8", newline="") as fh:
            fh.writelines(lines)
        values_hash = bbg_pulled.canonical_values_sha256(frame)
        file_hash = bbg_pulled.file_sha256(tmp / bbg_pulled.VALUES_NAME)
        manifest = {
            "pull_id": pull_id,
            "request_id": request["request_id"],
            "request_sha256": sha,
            "approved_by": str(record.name),
            "utc_start": utc_start.isoformat(),
            "utc_end": utc_end.isoformat(),
            "blpapi_version": blpapi_version(),
            "host": sdk["host"],
            "port": sdk["port"],
            "n_rows": int(len(frame)),
            "rows_per_ticker_field": per,
            "first_date": firsts,
            "last_date": lasts,
            "values_sha256": values_hash,
            "file_sha256": file_hash,
        }
        (tmp / bbg_pulled.MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        tmp.rename(final)
        try:
            _append_log(
                log_path,
                [
                    request["request_id"],
                    pull_id,
                    utc_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    str(len(frame)),
                    str(len(frame)),
                    str(n_tf),
                    str(n_empty),
                    values_hash,
                    file_hash,
                ],
            )
        except Exception:
            shutil.rmtree(final, ignore_errors=True)
            raise
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return final, manifest, n_empty


def _append_log(log_path: Path, row: list[str]) -> None:
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    new = not log_path.exists() or log_path.stat().st_size == 0
    with log_path.open("a", encoding="utf-8", newline="") as fh:
        if new:
            fh.write(LOG_HEADER + "\n")
        fh.write(",".join(row) + "\n")


# ---------------------------------------------------------------- main


def main(
    argv=None,
    session_factory=default_session_factory,
    repo_root: Path | None = None,
    env=None,
    isatty=None,
    input_fn=input,
    lock_path: Path | None = None,
    now: datetime | None = None,
    params=None,
) -> int:
    from signal_lab.params import get_params

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, help="a request id, or a path to its file")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--pull", action="store_true")
    args = parser.parse_args(argv)

    repo_root = Path(repo_root) if repo_root else _bootstrap.REPO_ROOT
    env = os.environ if env is None else env
    isatty = isatty or (lambda: sys.stdin.isatty() and sys.stdout.isatty())
    lock_path = lock_path or Path.home() / ".locks" / "signal-lab.lock"
    params = params or get_params()
    now = now or datetime.now(UTC)

    lock_fh = None
    try:
        sdk, request, path, sha, record = dry_checks(args.request, params, repo_root)
        print_summary(request, sha, record, repo_root)
        if args.dry_run:
            print("dry run: OK")
            return 0
        lock_fh = refuse_unless_interactive(repo_root, env, isatty, now.timestamp(), lock_path)
        typed = input_fn(f"Type the request id ({request['request_id']}) to pull: ")
        if typed.strip() != request["request_id"]:
            raise Refused("the typed id does not match; nothing pulled")

        pull_id = "P-" + now.strftime("%Y%m%dT%H%M%SZ")
        if (repo_root / sdk["pulls_dir"] / request["request_id"] / pull_id).exists():
            raise Refused(f"{pull_id} exists; a pull is never overwritten")
        utc_start = now
        session = session_factory(sdk["host"], int(sdk["port"]))
        try:
            rows = send_request(session, sdk, request)
        finally:
            stop = getattr(session, "stop", None)
            if callable(stop):
                stop()
        out, manifest, n_empty = write_pull(
            rows,
            request,
            sha,
            record,
            sdk,
            repo_root / sdk["pulls_dir"],
            repo_root / sdk["pull_log"],
            pull_id,
            utc_start,
            datetime.now(UTC),
            repo_root,
        )
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    finally:
        if lock_fh is not None:
            lock_fh.close()

    print(f"wrote {out}")
    print(
        f"{manifest['n_rows']} rows, {len(manifest['rows_per_ticker_field'])} ticker-fields, "
        f"{n_empty} empty"
    )
    for key, n in manifest["rows_per_ticker_field"].items():
        print(f"  {key}: {n} rows, {manifest['first_date'][key]} to {manifest['last_date'][key]}")
    print(
        f"values_sha256 {manifest['values_sha256'][:16]}  file_sha256 {manifest['file_sha256'][:16]}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
