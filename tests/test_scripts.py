"""
Snapshots and the scripts. The cycle is exercised end to end with no engine.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO_ROOT / "scripts")]

from signal_lab.harness.snapshot import (  # noqa: E402
    build_snapshot,
    hash_directory,
    load_snapshot,
    verify_snapshot,
)


def _requests(tmp_path: Path) -> list[str]:
    """
    Point the cycle's data requests at `tmp_path`. Without it triage writes the
    tracked `data/requests/*.yaml` from a synthetic snapshot on every `make
    check` (HANDOFF task 28).
    """
    return ["--requests-dir", str(tmp_path / "requests")]


def _tree_state(root: Path) -> dict[str, tuple[int, str]]:
    import hashlib

    return {
        str(p.relative_to(root)): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    from signal_lab.params import get_params

    out = tmp_path_factory.mktemp("snapshots")
    return build_snapshot("test-v1", "synthetic", get_params(), snapshots_dir=out)


def test_snapshot_hashes_its_contents(snapshot):
    assert len(snapshot.data_snapshot_hash) == 64
    assert hash_directory(snapshot.path) == snapshot.data_snapshot_hash


def test_snapshot_manifest_carries_full_provenance(snapshot, params):
    m = snapshot.manifest
    assert m["params_version"] == params.params_version
    assert m["params_hash"] == params.params_hash
    assert m["holdout_start"] == "2020-01-01"
    assert m["n_series"] == 100
    assert len(m["hedged_ids"]) == 6
    assert m["last_date"] < m["holdout_start"], "a snapshot never contains holdout dates"


def test_snapshot_verification_catches_a_changed_file(snapshot):
    ok, detail = verify_snapshot(snapshot)
    assert ok, detail
    (snapshot.path / "returns.parquet").write_bytes(b"tampered")
    ok, detail = verify_snapshot(snapshot)
    assert not ok and "changed on disk" in detail


def test_a_snapshot_is_immutable(tmp_path, params):
    build_snapshot("imm", "synthetic", params, snapshots_dir=tmp_path)
    with pytest.raises(FileExistsError, match="immutable"):
        build_snapshot("imm", "synthetic", params, snapshots_dir=tmp_path)


def test_available_ids_covers_returns_and_macro(snapshot):
    ids = snapshot.available_ids()
    assert len(ids) >= 100
    assert any(i.startswith("SYN") for i in ids)
    assert any("." in i for i in ids), "macro series are addressable too"


def test_missing_snapshot_says_how_to_build_it(tmp_path):
    with pytest.raises(FileNotFoundError, match="build_snapshot"):
        load_snapshot("nope", snapshots_dir=tmp_path)


# --- scripts -----------------------------------------------------------------


def test_build_snapshot_script_runs(tmp_path, capsys):
    import build_snapshot as script

    rc = script.main(["--id", "cli-v1", "--overwrite", "--snapshots-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "data_snapshot_hash" in out and "tiers" in out


def test_nightly_cycle_records_blocked_not_a_fake_veto_failure(tmp_path, capsys):
    """
    The important behaviour of the phase 0 cycle: with no engine, a hypothesis
    is recorded as blocked, never as killed by a veto it was never measured
    against. See decisions/proposed/0011.
    """
    import nightly_cycle as cycle

    from signal_lab.params import get_params
    from signal_lab.results.store import ResultsStore

    params = get_params()
    build_snapshot("cyc-v1", "synthetic", params, snapshots_dir=tmp_path)
    db = tmp_path / "runs.db"
    rc = cycle.main(
        ["--snapshot", "cyc-v1", "--db", str(db), "--snapshots-dir", str(tmp_path)]
        + _requests(tmp_path)
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "search gate: CLOSED" in out, "the section 5.6 gate must be visible"
    assert "model roles: enabled" in out, (
        "decisions/0007 assigned every role and both ceilings, so the roles are "
        "configured even though phase 0 makes no model call"
    )

    runs = ResultsStore(db).list_runs()
    from signal_lab.harness.hypotheses import HypothesisRegistry

    registry_size = len(HypothesisRegistry(params=params).paths("pending"))
    assert len(runs) == registry_size
    assert set(runs["status"]) <= {"blocked:data", "blocked:no_signal_module"}
    assert not runs["passed"].any()
    for _, r in runs.iterrows():
        assert r["verdicts"] == {}, "no veto was evaluated, so none is recorded"


def test_nightly_cycle_refuses_a_tampered_snapshot(tmp_path, capsys):
    import nightly_cycle as cycle

    from signal_lab.params import get_params

    build_snapshot("tamp-v1", "synthetic", get_params(), snapshots_dir=tmp_path)
    (tmp_path / "tamp-v1" / "returns.parquet").write_bytes(b"tampered")
    rc = cycle.main(
        ["--snapshot", "tamp-v1", "--db", str(tmp_path / "r.db"), "--snapshots-dir", str(tmp_path)]
        + _requests(tmp_path)
    )
    assert rc == 1
    assert "does not match its manifest" in capsys.readouterr().out


def test_the_cycle_does_not_define_its_own_run_experiment():
    """
    SUBSTRATE section 2: experiments run through `run_experiment()` and only
    through it. The script must import the sanctioned one, not grow a local
    copy that could drift from the vetoes and the store.
    """
    source = (REPO_ROOT / "scripts" / "nightly_cycle.py").read_text(encoding="utf-8")
    assert "def run_experiment" not in source, "the entry point belongs in harness/experiment.py"
    assert "from signal_lab.harness.experiment import" in source


def test_the_cycle_records_the_specific_blocked_reason(tmp_path, capsys):
    """
    'blocked:no_signal_module' tells the owner what to build next;
    'blocked:no_engine' told them nothing they did not already know.
    """
    import nightly_cycle as cycle

    from signal_lab.params import get_params
    from signal_lab.results.store import ResultsStore

    params = get_params()
    build_snapshot("blk-v1", "synthetic", params, snapshots_dir=tmp_path)
    db = tmp_path / "runs.db"
    rc = cycle.main(
        ["--snapshot", "blk-v1", "--db", str(db), "--snapshots-dir", str(tmp_path)]
        + _requests(tmp_path)
    )
    assert rc == 0
    runs = ResultsStore(db).list_runs()
    assert set(runs["status"]) <= {"blocked:data", "blocked:no_signal_module"}


@pytest.mark.slow
def test_the_validation_run_is_recorded_and_tagged(tmp_path, capsys):
    """
    The end-to-end proof: a planted path through engine, vetoes, metrics and
    artifacts, tagged so it can never rank.
    """
    import nightly_cycle as cycle

    from signal_lab.params import get_params
    from signal_lab.results.store import ResultsStore

    params = get_params()
    build_snapshot("val-v1", "synthetic", params, snapshots_dir=tmp_path)
    db = tmp_path / "runs.db"
    rc = cycle.main(
        [
            "--snapshot",
            "val-v1",
            "--db",
            str(db),
            "--snapshots-dir",
            str(tmp_path),
            "--validate",
            *_requests(tmp_path),
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "excluded from the leaderboard" in out

    store = ResultsStore(db, tmp_path / "artifacts")
    runs = store.list_runs()
    validation = runs[runs["status"] == "validation"]
    assert len(validation) == 1

    run_id = validation.iloc[0]["run_id"]
    assert validation.iloc[0]["ir_recovery_error"] < 1e-9
    import pandas as pd

    assert pd.isna(validation.iloc[0]["hypothesis_id"]), "a validation run tests no hypothesis"
    assert set(store.load_artifacts(run_id)) >= {"weights", "active_returns", "exposures"}


def test_digest_writes_a_markdown_summary(tmp_path, params, store):
    import digest as digest_script

    from signal_lab.harness.hypotheses import HypothesisRegistry
    from signal_lab.results.store import Verdict

    store.record_run(
        "R-a", status="completed", data_snapshot_hash="h", family="trend", params=params
    )
    store.record_metrics("R-a", {"net_ir": 0.33})
    store.record_verdicts("R-a", {"turnover": Verdict(True, "ok")})
    store.record_run(
        "R-b",
        status="killed",
        killed_by="turnover",
        data_snapshot_hash="h",
        family="carry",
        params=params,
    )

    registry = HypothesisRegistry(store=store, params=params)
    text = digest_script.build_digest(store, params, registry, tmp_path)
    assert "# Signal Lab — digest" in text
    assert params.params_hash[:12] in text
    assert "What died and why" in text and "turnover" in text
    body = text.split("## Waiting on the owner")[0]
    assert "gross" not in body.lower(), "gross IR does not appear among the digest's metrics"
    assert "decisions/proposed" in text


def test_a_blocked_data_row_does_not_read_as_a_coverage_failure_in_the_digest(
    tmp_path, params, store
):
    """decisions/proposed/0083 (d) 4c, owner ruling of 2026-12-22 (HANDOFF task 128)."""
    import digest as digest_script

    from signal_lab.harness.hypotheses import HypothesisRegistry

    store.record_run(
        "R-blocked",
        status="blocked:data",
        killed_by="data",
        hypothesis_id="H-TEST-0099",
        data_snapshot_hash="h",
        family="parked",
        params=params,
    )
    registry = HypothesisRegistry(store=store, params=params)
    text = digest_script.build_digest(store, params, registry, tmp_path)
    line = next(ln for ln in text.splitlines() if "`R-blocked`" in ln)
    assert "coverage" not in line.lower()
    assert "data not held" in line


def test_the_committed_universe_is_what_build_universe_produces():
    """
    decisions/0022 made SPBDALB -- a price index, not total return -- not
    investable, and `scripts/build_universe.py` says so. The committed
    `investable_universe.csv` was never regenerated, so the Bloomberg audit
    universe still held SPBDALB: 96 holdable series where 0022 says 95. The
    table is a build product; this keeps it from drifting from its builder.
    decisions/0052 then took LGTRTRGU and LGTRTRJU out (restatements of the global
    aggregate in another currency): 93 holdable series. decisions/0053 then took NDDLUK
    out (MSCI UK in sterling, which NDDUUK already is in dollars): 92.
    Compared on content, not bytes, so line endings do not matter.
    """
    import csv

    from build_universe import OUT, build

    expected = {r["ticker"]: r for r in build()}
    with Path(OUT).open(encoding="utf-8", newline="") as fh:
        committed = {r["ticker"]: r for r in csv.DictReader(fh)}

    assert set(committed) == set(expected), "run `make universe` and commit the table"
    for ticker, row in expected.items():
        for field, value in row.items():
            assert committed[ticker].get(field) == str(value), (
                f"{ticker}.{field}: committed {committed[ticker].get(field)!r}, "
                f"builder {value!r} -- run `make universe` and commit the table"
            )
    assert committed["SPBDALB"]["investable"] == "False"
    for restated in ("LGTRTRGU", "LGTRTRJU"):
        assert committed[restated]["investable"] == "False"
    assert committed["NDDLUK"]["investable"] == "False"
    assert "decisions/0053" in committed["NDDLUK"]["not_investable_because"]
    # 92 + the five Japan government rows (decisions/0066) + the twelve investable euro and
    # UK rows, less I12823GB, now a reference series (decisions/0068 rulings 2 and 2 (b))
    assert sum(r["investable"] == "True" for r in committed.values()) == 108
    for reference in ("LEATTREU", "LSG1TRGU", "I12823GB"):
        assert committed[reference]["investable"] == "False"


def test_a_cycle_run_by_a_test_leaves_the_real_registry_and_requests_untouched(tmp_path, capsys):
    """
    The guard for task 28: a cycle run with `--requests-dir` writes nothing under
    `data/requests/` or `hypotheses/`, neither a request nor a moved registration.
    """
    import nightly_cycle as cycle

    from signal_lab.params import get_params

    watched = [REPO_ROOT / "data" / "requests", REPO_ROOT / "hypotheses"]
    before = [_tree_state(root) for root in watched]

    build_snapshot("grd-v1", "synthetic", get_params(), snapshots_dir=tmp_path)
    rc = cycle.main(
        [
            "--snapshot",
            "grd-v1",
            "--db",
            str(tmp_path / "runs.db"),
            "--snapshots-dir",
            str(tmp_path),
        ]
        + _requests(tmp_path)
    )
    assert rc == 0
    assert any((tmp_path / "requests").glob("*.yaml")), "triage wrote its requests to tmp_path"
    after = [_tree_state(root) for root in watched]
    for root, b, a in zip(watched, before, after, strict=True):
        assert a == b, f"a test run of the cycle changed {root.relative_to(REPO_ROOT)}"
