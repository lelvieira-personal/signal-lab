"""
The nightly cycle refuses a non-synthetic snapshot while the search is shut.

decisions/0077, delegated ruling of 2026-12-20 (HANDOFF task 120): the first real-data run
is the owner's release (decisions/0069 item 1) and the store is append-only, so before M8
the cycle records nothing from a snapshot whose manifest `source` is not `synthetic`.
`--dry-run` (triage only, records nothing) stays allowed. Snapshots are built in `tmp_path`
from the synthetic backend and relabelled; no real loader is reached.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO_ROOT / "scripts")]

from signal_lab.harness.snapshot import build_snapshot, load_snapshot, verify_snapshot  # noqa: E402


def _relabel(snapshots_dir: Path, snapshot_id: str, source: str) -> None:
    """
    Rewrite the manifest's `source`. `hash_directory` leaves `manifest.yaml` out, so the
    snapshot still verifies: the relabelled snapshot differs from a real one only in what
    its manifest says, which is exactly what the guard reads.
    """
    path = snapshots_dir / snapshot_id / "manifest.yaml"
    manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
    manifest["source"] = source
    path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")


@pytest.fixture(scope="module")
def relabelled(tmp_path_factory):
    from signal_lab.params import get_params

    out = tmp_path_factory.mktemp("snapshots")
    build_snapshot("real-label-v1", "synthetic", get_params(), snapshots_dir=out)
    _relabel(out, "real-label-v1", "bloomberg")
    snap = load_snapshot("real-label-v1", snapshots_dir=out)
    ok, detail = verify_snapshot(snap)
    assert ok, detail
    assert snap.manifest["source"] == "bloomberg"
    return out


@pytest.fixture
def no_data_path(monkeypatch):
    """Fail the test if the refused cycle reaches a panel, a run or the validation path."""
    import nightly_cycle as cycle

    from signal_lab.harness import experiment

    def _refuse(*_a, **_k):
        raise AssertionError("the guard let the cycle reach a data path")

    monkeypatch.setattr(cycle, "_load_panel_and_benchmark", _refuse)
    monkeypatch.setattr(experiment, "run_experiment", _refuse)
    monkeypatch.setattr(experiment, "validate_pipeline", _refuse)


def _argv(snapshots_dir: Path, tmp_path: Path, *extra: str) -> list[str]:
    return [
        "--snapshot",
        "real-label-v1",
        "--db",
        str(tmp_path / "runs.db"),
        "--snapshots-dir",
        str(snapshots_dir),
        "--requests-dir",
        str(tmp_path / "requests"),
        *extra,
    ]


def _run_rows(db: Path) -> int:
    from signal_lab.results.store import ResultsStore

    if not db.exists():
        return 0
    return len(ResultsStore(db, db.parent / "artifacts").list_runs())


@pytest.mark.parametrize("extra", [(), ("--validate",)], ids=["plain", "validate"])
def test_a_non_synthetic_snapshot_is_refused_and_nothing_recorded(
    relabelled, tmp_path, capsys, no_data_path, extra
):
    import nightly_cycle as cycle

    rc = cycle.main(_argv(relabelled, tmp_path, *extra))
    out = capsys.readouterr().out
    assert rc == 3
    assert "decisions/0069" in out
    assert "refusing snapshot real-label-v1 (source 'bloomberg')" in out
    assert "search gate:" in out, "the printed section 5.6 gate stays as it is"
    assert _run_rows(tmp_path / "runs.db") == 0, "a refused cycle records no run"
    assert not (tmp_path / "artifacts").exists() or not any((tmp_path / "artifacts").iterdir())


def test_the_same_snapshot_with_dry_run_still_triages(relabelled, tmp_path, capsys, no_data_path):
    import nightly_cycle as cycle

    rc = cycle.main(_argv(relabelled, tmp_path, "--dry-run"))
    out = capsys.readouterr().out
    assert rc == 0
    assert "pending:" in out and "dry run: nothing recorded" in out
    assert "refusing snapshot" not in out
    assert _run_rows(tmp_path / "runs.db") == 0


def test_a_synthetic_snapshot_passes_the_guard(tmp_path, capsys):
    """The guard keys on the label alone: the same build left `synthetic` runs and records."""
    import nightly_cycle as cycle

    from signal_lab.params import get_params

    build_snapshot("syn-ok-v1", "synthetic", get_params(), snapshots_dir=tmp_path)
    rc = cycle.main(
        [
            "--snapshot",
            "syn-ok-v1",
            "--db",
            str(tmp_path / "runs.db"),
            "--snapshots-dir",
            str(tmp_path),
            "--requests-dir",
            str(tmp_path / "requests"),
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "refusing snapshot" not in out
    assert _run_rows(tmp_path / "runs.db") > 0


def test_the_guard_comment_names_the_ruling_and_the_release():
    source = (REPO_ROOT / "scripts" / "nightly_cycle.py").read_text(encoding="utf-8")
    assert "delegated ruling of 2026-12-20" in source
    assert "M8 release" in source
