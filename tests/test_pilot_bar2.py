"""
The (b1) measurement under the full bar 2, part 1 (HANDOFF task 102; decisions/0072, 0043,
0045, 0075): the probe's draw indexing and the design's statistic through `gate`.

Synthetic factors and synthetic net IRs only. No vendor data, no store, nothing on or after
2020-01-01.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from signal_lab.audit import pilot
from signal_lab.audit.axis_signals import plant_axis_signal
from signal_lab.stats.blocks import baseline_rng
from signal_lab.threads import THREAD_VARS

H = 13


def _bar2():
    scripts = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import pilot_bar2

    return pilot_bar2


def weekly_factor(columns, seed=0, start="2001-01-05", end="2019-12-27"):
    index = pd.date_range(start, end, freq="W-FRI")
    rng = np.random.default_rng(seed)
    x = rng.normal(scale=0.01, size=(len(index), len(columns)))
    for t in range(1, len(index)):
        x[t] += 0.3 * x[t - 1]
    return pd.DataFrame(x, index=index, columns=columns)


def test_draw_zero_is_not_the_twins_stream_and_draws_are_distinct():
    bar2 = _bar2()
    assert bar2.draw_stream(3, None) is None  # no draw: the twin's own path
    twin = baseline_rng(3).integers(0, 2**62, size=8)
    draws = [tuple(bar2.draw_stream(3, d).integers(0, 2**62, size=8)) for d in range(5)]
    assert all(d != tuple(twin) for d in draws)  # d = 0 included
    assert len(set(draws)) == len(draws)
    # the same (seed, draw) is the same stream; another seed is another
    assert tuple(bar2.draw_stream(3, 0).integers(0, 2**62, size=8)) == draws[0]
    assert tuple(bar2.draw_stream(4, 0).integers(0, 2**62, size=8)) != draws[0]


def test_the_wrapper_hands_a_baseline_plant_the_draws_stream_only(params):
    bar2 = _bar2()
    factor = weekly_factor(["d"], 4)
    real = pilot.plant_axis_signal
    twin = plant_axis_signal(factor, 0.0, H, 4, "directional", params, baseline=True)
    live = plant_axis_signal(factor, 0.0, H, 4, "directional", params)
    want = plant_axis_signal(
        factor,
        0.0,
        H,
        4,
        "directional",
        params,
        baseline=True,
        shuffle_rng=pilot.null_shuffle_rng(4, 0),
    )
    with bar2.shuffled_baseline(bar2.draw_stream(4, 0)):
        got_kw = pilot.plant_axis_signal(factor, 0.0, H, 4, "directional", params, baseline=True)
    with bar2.shuffled_baseline(bar2.draw_stream(4, 0)):
        got_pos = pilot.plant_axis_signal(factor, 0.0, H, 4, "directional", params, True)
        got_live = pilot.plant_axis_signal(factor, 0.0, H, 4, "directional", params)
    assert pilot.plant_axis_signal is real  # restored on exit
    pd.testing.assert_frame_equal(got_kw.score, want.score)
    pd.testing.assert_frame_equal(got_pos.score, want.score)
    assert not got_kw.score.equals(twin.score)  # draw 0 is not the twin
    pd.testing.assert_frame_equal(got_live.score, live.score)  # a live plant passes through
    with bar2.shuffled_baseline(None):
        assert pilot.plant_axis_signal is real
        same = pilot.plant_axis_signal(factor, 0.0, H, 4, "directional", params, baseline=True)
    pd.testing.assert_frame_equal(same.score, twin.score)


def test_null_rows_are_each_draws_excess_over_the_twin():
    bar2 = _bar2()
    rows = bar2.null_rows([0.4, 0.5, 0.1], 0.3)
    assert rows.shape == (3, 1)
    np.testing.assert_allclose(rows[:, 0], [0.1, 0.2, -0.2])


def test_the_design_statistic_through_gate_on_a_synthetic_table(params):
    """One IC 0 run as its own one-test search: k = 100 synthetic draws, m = 1, so `gate`
    runs at `small_search_g` (decisions/0045); the decision is the live run's rank."""
    bar2 = _bar2()
    k = int(params.require("vetoes.multiple_testing")["min_shuffles"])
    assert k == 100
    g_small = int(params.require("vetoes.multiple_testing")["small_search_g"])
    rng = np.random.default_rng(11)
    twin = 0.25
    draws = twin + rng.normal(scale=0.05, size=k)

    top = bar2.bar2_verdict(float(draws.max()) + 0.10, twin, draws, params)
    assert top["gate_n_shuffles"] == k
    assert top["gate_g"] == g_small
    assert top["gate_rejected"] and top["net_ir_excess"] > 0
    assert top["false_pass"] == top["bar1"]  # bar 1 decides the rest

    middle = bar2.bar2_verdict(float(np.median(draws)), twin, draws, params)
    assert not middle["gate_rejected"] and not middle["false_pass"]

    # bar 1 met, rank top, but no excess over the twin: not a false pass
    neg = bar2.bar2_verdict(0.5, 0.9, draws, params)
    assert neg["bar1"] and neg["net_ir_excess"] < 0 and not neg["false_pass"]

    # a false pass needs all three: bar 1, excess > 0, the gate
    hi = 0.6
    full = bar2.bar2_verdict(hi, 0.4, 0.4 + rng.normal(scale=0.01, size=k), params)
    assert full["bar1"] and full["net_ir_excess"] > 0 and full["gate_rejected"]
    assert full["false_pass"]

    # the twin's constant cancels in the standardisation: the p-value is the rank's
    a = bar2.bar2_verdict(0.31, 0.20, draws, params)
    b = bar2.bar2_verdict(0.31, 0.10, draws, params)
    assert a["gate_p_adjusted"] == pytest.approx(b["gate_p_adjusted"], abs=1e-12)

    # fewer draws than min_shuffles is refused by gate
    with pytest.raises(ValueError):
        bar2.bar2_verdict(0.5, twin, draws[: k - 1], params)


# --- HANDOFF task 103 (decisions/0076): the keyed, resumable, parallel runner ----------------

# decisions/0078: every variable of THREAD_VARS (four with the solver's rayon pool), not a pinned
# list of three.
ONE_THREAD = dict.fromkeys(THREAD_VARS, "1")


def _standin_keys(bar2, seeds=(0, 1), draws=3):
    keys = [bar2._key(s, kind) for s in seeds for kind in ("live", "twin")]
    keys += [bar2._key(s, "draw", d) for s in seeds for d in range(draws)]
    return keys


def test_the_run_key_and_its_file_name_are_one_to_one():
    bar2 = _bar2()
    keys = bar2.measure_keys(100)
    assert len(keys) == 1510 and len(set(keys)) == 1510
    keys += [
        bar2.RunKey("directional", 0.35, 13, 0, "live"),
        bar2.RunKey("cross_sectional", 0.05, 13, 12, "live"),
        bar2.RunKey("directional", 0.0, 26, 3, "twin"),
    ]
    names = [k.name() for k in keys]
    assert len(set(names)) == len(keys)
    assert all(bar2.RunKey.from_name(n) == k for n, k in zip(names, keys, strict=True))
    for bad in (
        "dir_ic0.00_h13_s0_draw.json",
        "dir_ic0.00_h13_s0_live_d3.json",
        "dir_ic0.000_h13_s0_live.json",
        "dir_ic0.00_h13_s0_twin.txt",
        "x.json",
    ):
        with pytest.raises((ValueError, KeyError)):
            bar2.RunKey.from_name(bad)
    with pytest.raises(ValueError):
        bar2.RunKey("directional", 0.123, 13, 0, "live").name()


def test_resume_skips_existing_keys_and_reruns_a_missing_one(tmp_path):
    bar2 = _bar2()
    keys = _standin_keys(bar2)
    bar2.run_keys(keys, tmp_path, 0, "standin")
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(k.name() for k in keys)
    with pytest.raises(FileExistsError):  # nothing is overwritten without --resume
        bar2.pending_keys(keys, tmp_path, resume=False)
    assert bar2.pending_keys(keys, tmp_path, resume=True) == []
    gone = keys[5]
    before = {k: (tmp_path / k.name()).stat().st_mtime_ns for k in keys if k != gone}
    kept = json.loads((tmp_path / gone.name()).read_text(encoding="utf-8"))
    (tmp_path / gone.name()).unlink()
    todo = bar2.pending_keys(keys, tmp_path, resume=True)
    assert todo == [gone]
    bar2.run_keys(todo, tmp_path, 0, "standin")
    after = {k: (tmp_path / k.name()).stat().st_mtime_ns for k in keys if k != gone}
    assert after == before
    rerun = json.loads((tmp_path / gone.name()).read_text(encoding="utf-8"))
    assert rerun["net_ir"] == kept["net_ir"]
    # a kept file not made at one thread, or with lookahead failed, refuses the resume
    kept["threads"]["OMP_NUM_THREADS"] = "4"
    (tmp_path / gone.name()).write_text(json.dumps(kept), encoding="utf-8")
    with pytest.raises(bar2.RunFileInvalid):
        bar2.pending_keys(keys, tmp_path, resume=True)
    kept["threads"]["OMP_NUM_THREADS"] = "1"
    kept["lookahead_passed"] = False
    (tmp_path / gone.name()).write_text(json.dumps(kept), encoding="utf-8")
    with pytest.raises(bar2.RunFileInvalid):
        bar2.pending_keys(keys, tmp_path, resume=True)


def test_the_atomic_write_leaves_no_file_when_the_run_raises(tmp_path, monkeypatch):
    bar2 = _bar2()
    key = bar2._key(0, "draw", 1)
    bar2.worker_init("standin")

    def boom(_key):
        raise RuntimeError("the run failed")

    monkeypatch.setattr(bar2, "standin_run", boom)
    with pytest.raises(RuntimeError):
        bar2.worker_run(tuple(key), str(tmp_path))
    assert list(tmp_path.iterdir()) == []
    monkeypatch.undo()

    def no_rename(*_a, **_k):
        raise OSError("killed before the rename")

    monkeypatch.setattr(bar2.os, "replace", no_rename)
    with pytest.raises(OSError):
        bar2.worker_run(tuple(key), str(tmp_path))
    assert list(tmp_path.iterdir()) == []  # neither the file nor its temporary name


def test_a_worker_refuses_to_start_without_one_thread(monkeypatch):
    bar2 = _bar2()
    from signal_lab.threads import ThreadSettingError

    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "4")
    with pytest.raises(ThreadSettingError):
        bar2.worker_init("standin")
    monkeypatch.delenv("OPENBLAS_NUM_THREADS")
    with pytest.raises(ThreadSettingError):
        bar2.worker_init("standin")


def test_a_pool_of_two_workers_equals_a_serial_loop():
    bar2 = _bar2()
    keys = _standin_keys(bar2, seeds=(0, 1, 2), draws=2)
    serial = bar2.run_keys(keys, None, 0, "standin")
    pooled = bar2.run_keys(keys, None, 2, "standin")
    assert [r["key"] for r in pooled] == [k.as_dict() for k in keys]  # key order kept
    for s, p in zip(serial, pooled, strict=True):
        assert s["key"] == p["key"]
        assert s["net_ir"] == p["net_ir"] and s["realised_ic"] == p["realised_ic"]
        assert p["threads"] == ONE_THREAD
    pids = {p["pid"] for p in pooled}
    assert os.getpid() not in pids and 1 <= len(pids) <= 2
    assert len({s["net_ir"] for s in serial}) == len(keys)  # the stand-in is not constant


def _write_run(bar2, runs, key, net_ir):
    doc = {"key": key.as_dict(), "net_ir": float(net_ir), "lookahead_passed": True}
    bar2.atomic_write_json(runs / key.name(), {**doc, "threads": dict(ONE_THREAD)})


def test_the_report_refuses_a_missing_key_and_gives_the_gates_decision(tmp_path, params):
    bar2 = _bar2()
    k = int(params.require("vetoes.multiple_testing")["min_shuffles"])
    rng = np.random.default_rng(5)
    runs = tmp_path / "runs"
    draws = {0: 0.25 + rng.normal(scale=0.03, size=k), 1: 0.10 + rng.normal(scale=0.03, size=k)}
    _write_run(bar2, runs, bar2._key(0, "live"), float(draws[0].max()) + 0.10)  # tops the draws
    _write_run(bar2, runs, bar2._key(0, "twin"), 0.25)
    for s in (0, 1):
        for d in range(k):
            _write_run(bar2, runs, bar2._key(s, "draw", d), draws[s][d])
    # seed 1's live and twin are "recorded", as seeds 5 to 14's are task 99's
    recorded = {bar2._key(1, "live"): float(np.median(draws[1])), bar2._key(1, "twin"): 0.10}
    (runs / bar2._key(1, "draw", 37).name()).unlink()
    with pytest.raises(bar2.MissingRuns):
        bar2.bar2_table(runs, params, recorded, seeds=(0, 1), k=k)
    _write_run(bar2, runs, bar2._key(1, "draw", 37), draws[1][37])
    with pytest.raises(bar2.MissingRuns):  # seed 1's live is neither recorded nor run
        bar2.bar2_table(runs, params, {}, seeds=(0, 1), k=k)
    top, mid = bar2.bar2_table(runs, params, recorded, seeds=(0, 1), k=k)
    assert top["live_twin_source"] == "run files" and mid["live_twin_source"] == "recorded"
    assert top["gate_n_shuffles"] == k and len(top["null_rows"]) == k
    assert top["draws_reaching_live"] == 0 and top["gate_rejected"]
    assert top["bar1"] and top["net_ir_excess"] > 0 and top["false_pass"]
    assert not mid["gate_rejected"] and not mid["false_pass"] and not mid["bar1"]
    np.testing.assert_allclose(top["null_rows"], draws[0] - 0.25)


# -- task 105: the thread probe's parsing and grouping (no solver) ----------------------------


def test_the_proc_stat_parser_reads_state_and_times_past_a_comm_with_spaces_and_parens():
    bar2 = _bar2()
    # fields 4 to 13 (ppid ... cmajflt), then utime (14) and stime (15), then the rest
    tail = "1 2 3 4 5 6 7 8 9 10 1234 567 11 12 20 0 9 0 4242 0 0"
    plain = bar2.parse_proc_stat(f"4242 (python3) R {tail}")
    assert plain == bar2.ProcStat("python3", "R", 1234, 567)
    odd = bar2.parse_proc_stat(f"77 (a (b) c) d)) D {tail}\n")
    assert odd.comm == "a (b) c) d)" and odd.state == "D"
    assert (odd.utime, odd.stime) == (1234, 567)
    with pytest.raises(ValueError):
        bar2.parse_proc_stat("12 (short) S 1 2 3")


def test_the_proc_stat_parser_reads_this_process():
    bar2 = _bar2()
    st = bar2.parse_proc_stat(Path(f"/proc/{os.getpid()}/stat").read_text())
    assert st.state in "RSDZTtWXIP" and st.utime >= 0 and st.stime >= 0


def test_thread_names_group_on_an_appended_number_after_a_separator():
    bar2 = _bar2()
    g = bar2.thread_group
    assert g("rayon-worker-3") == g("rayon-worker-12") == "rayon-worker-#"
    assert g("polars-0") == "polars-#" and g("ZMQbg/IO/0") == "ZMQbg/IO/#"
    assert g("python3") == "python3"  # a bare trailing digit is part of the name
    assert g("python3", main=True) == "python3 (main)"
    assert g("-7") == "-7" and g("worker") == "worker"
    assert bar2.pool_of("rayon-worker-#") is not None and bar2.pool_of("python3") is None


def test_pool_libraries_reads_mapped_shared_objects_for_pool_markers():
    bar2 = _bar2()
    maps = "\n".join(
        [
            "7f00-7f10 r-xp 00000000 08:01 11 /venv/site-packages/a/liba.so",
            "7f10-7f20 r--p 00010000 08:01 11 /venv/site-packages/a/liba.so",
            "7f20-7f30 r-xp 00000000 08:01 12 /venv/site-packages/b/libb.cpython-312.so.1",
            "7f30-7f40 r-xp 00000000 08:01 13 /venv/site-packages/c/notalib.py",
            "7f40-7f50 rw-p 00000000 00:00 0 ",
            "7f50-7f60 r-xp 00000000 08:01 14 /venv/site-packages/d/missing.so",
        ]
    )
    blobs = {
        "/venv/site-packages/a/liba.so": b"\0RAYON_NUM_THREADS\0rayon-core\0",
        "/venv/site-packages/b/libb.cpython-312.so.1": b"\0nothing here\0",
    }

    def read(path):
        if path not in blobs:
            raise OSError(path)
        return blobs[path]

    assert bar2.pool_libraries(maps, read) == {"a/liba.so": ["RAYON_NUM_THREADS", "rayon-core"]}


def test_the_thread_table_counts_threads_cpu_and_states_per_group():
    bar2 = _bar2()
    threads = {
        (10, 10): {"name": "python3", "main": True, "n": 4, "R": 4, "D": 0, "cpu_seconds": 8.0},
        (10, 11): {"name": "rayon-1", "main": False, "n": 4, "R": 1, "D": 1, "cpu_seconds": 2.0},
        (10, 12): {"name": "rayon-2", "main": False, "n": 4, "R": 0, "D": 0, "cpu_seconds": 0.5},
        (20, 21): {"name": "rayon-1", "main": False, "n": 2, "R": 2, "D": 0, "cpu_seconds": 1.5},
        (20, 20): {"name": "python3", "main": True, "n": 2, "R": 2, "D": 0, "cpu_seconds": 3.0},
    }
    rows = {r["group"]: r for r in bar2.thread_table(threads)}
    assert set(rows) == {"python3 (main)", "rayon-#"}
    pool = rows["rayon-#"]
    assert pool["processes"] == 2 and pool["threads_per_process_max"] == 2
    assert pool["threads_per_process_mean"] == 1.5 and pool["cpu_seconds"] == 4.0
    assert pool["share_R"] == 3 / 10 and pool["share_D"] == 1 / 10
    assert rows["python3 (main)"]["cpu_seconds"] == 11.0 and rows["python3 (main)"]["share_R"] == 1
    assert list(rows) == ["python3 (main)", "rayon-#"]  # sorted by CPU seconds


# -- task 108 (decisions/0078): the thread probe's two options and the run-file check ----------


def test_a_kept_run_file_must_carry_every_thread_variable(tmp_path):
    bar2 = _bar2()
    key = bar2._key(0, "draw", 1)
    doc = {"key": key.as_dict(), "net_ir": 0.1, "lookahead_passed": True}
    path = tmp_path / key.name()
    bar2.atomic_write_json(path, {**doc, "threads": dict(ONE_THREAD)})
    assert bar2.check_run_file(path, key)["net_ir"] == 0.1
    three = {k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}
    bar2.atomic_write_json(path, {**doc, "threads": three})  # made before decisions/0078
    with pytest.raises(bar2.RunFileInvalid):
        bar2.check_run_file(path, key)


def test_the_thread_probe_options_default_to_task_105s_run():
    import inspect

    bar2 = _bar2()
    sig = inspect.signature(bar2.thread_probe)
    assert sig.parameters["out_name"].default == "thread_probe"
    assert sig.parameters["workers_p"].default == 8
    default = bar2.thread_probe_batches()
    assert [(label, w) for label, w, _ in default] == [("S", 1), ("P", 8)]
    assert default[0][2] == [bar2._key(0, "twin"), bar2._key(5, "twin")]
    assert default[1][2] == [bar2._key(0, "draw", d) for d in range(8)]
    sixteen = bar2.thread_probe_batches(16)
    assert sixteen[0] == default[0]
    assert sixteen[1][1] == 16 and sixteen[1][2] == [bar2._key(0, "draw", d) for d in range(16)]
    with pytest.raises(ValueError):
        bar2.thread_probe_batches(0)


def test_draws_eight_and_up_are_unchecked_and_the_twins_and_draws_0_to_7_checked():
    bar2 = _bar2()
    assert bar2.is_checked(bar2._key(0, "twin")) and bar2.is_checked(bar2._key(5, "twin"))
    assert all(bar2.is_checked(bar2._key(0, "draw", d)) for d in range(8))
    assert not any(bar2.is_checked(bar2._key(0, "draw", d)) for d in range(8, 16))


def test_a_thread_batch_reports_draws_eight_and_up_checked_false(monkeypatch):
    bar2 = _bar2()
    keys = [bar2._key(0, "draw", d) for d in (6, 7, 8, 9, 10)]
    net = {6: 0.1, 7: 0.2, 8: 0.3, 9: 0.4, 10: 0.5}
    refs = {
        bar2._key(0, "draw", 6): (0.1, "probe.json"),
        bar2._key(0, "draw", 7): (0.2 + 1e-6, "parallel_probe.json, 8w"),
        bar2._key(0, "draw", 8): (0.3, "parallel_probe.json, 12w"),  # earlier, not a reference
    }

    def fake_run_keys(ks, *_a, **_k):
        return [
            {
                "key": k.as_dict(),
                "file": k.name(),
                "pid": 100,
                "net_ir": net[int(k.d)],
                "seconds": 10.0,
                "cpu_seconds": 3.0,
                "solve_seconds": 1.0,
                "lookahead_passed": True,
                "threads_at_end": 5,
                "threads": dict(ONE_THREAD),
                "init_cpu_seconds": 1.0,
                "init_wall_seconds": 2.0,
                "threads_before_first_run": 4,
                "pool_vars": {},
                "threadpools": None,
            }
            for k in ks
        ]

    monkeypatch.setattr(bar2, "run_keys", fake_run_keys)
    b = bar2._thread_batch("P", 5, keys, refs)
    runs = {int(bar2.RunKey.from_name(r["file"]).d): r for r in b["runs"]}
    assert [runs[d]["checked"] for d in (6, 7, 8, 9, 10)] == [True, True, False, False, False]
    assert runs[6]["gap"] == 0.0 and runs[7]["gap"] == pytest.approx(1e-6)
    for d in (8, 9, 10):  # an unchecked draw carries no reference and no gap
        assert runs[d]["reference"] is None and runs[d]["gap"] is None
    assert runs[8]["earlier_value"] == 0.3 and runs[8]["earlier_gap"] == 0.0
    assert runs[9]["earlier_value"] is None and runs[10]["earlier_value"] is None


@pytest.mark.parametrize("bad", ["", "../thread_probe", "sub/name", ".hidden"])
def test_the_out_name_is_a_plain_file_stem(tmp_path, bad):
    bar2 = _bar2()
    with pytest.raises(ValueError):
        bar2.thread_probe(tmp_path, out_name=bad)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "extra", [["--out-name", "x"], ["--workers-p", "16"], ["--out-name", "x", "--workers-p", "4"]]
)
@pytest.mark.parametrize("part", ["probe", "report"])
def test_the_two_options_are_refused_with_any_other_part(part, extra):
    bar2 = _bar2()
    with pytest.raises(SystemExit) as exc:
        bar2.main(["--part", part, *extra])
    assert exc.value.code == 2


def test_workers_p_below_one_is_refused():
    bar2 = _bar2()
    with pytest.raises(SystemExit) as exc:
        bar2.main(["--part", "thread-probe", "--workers-p", "0"])
    assert exc.value.code == 2


# -- task 101: seeds 15 to 19's draws and the (b1) table on 20 seeds (keys only, no solver) ---


def test_the_seed_15_to_19_draw_keys_are_500_unique_and_disjoint_from_task_106s():
    bar2 = _bar2()
    keys = bar2.extend_keys()
    assert len(keys) == 500 and len(set(keys)) == 500
    assert len({k.name() for k in keys}) == 500
    assert {k.seed for k in keys} == set(range(15, 20)) and {k.d for k in keys} == set(range(100))
    assert all(k == bar2._key(k.seed, "draw", k.d) for k in keys)  # task 106's key form
    task106 = bar2.measure_keys()
    assert len([k for k in task106 if k.kind == "draw"]) == 1500
    assert not set(keys) & set(task106)


def test_an_existing_draw_file_refuses_without_resume_and_the_twin_check_writes_nothing(tmp_path):
    bar2 = _bar2()
    runs = tmp_path / "runs"
    keys = bar2.extend_keys()
    _write_run(bar2, runs, keys[7], 0.1)
    with pytest.raises(FileExistsError):
        bar2.pending_keys(keys, runs, resume=False)
    assert keys[7] not in bar2.pending_keys(keys, runs, resume=True)
    bar2.worker_init("standin")
    twin = bar2.twin_check_key()
    assert twin == bar2._key(0, "twin")
    bar2.extend_run(tuple(twin), str(runs))
    assert not (runs / twin.name()).exists()  # task 106's seed 0 twin file is never rewritten
    bar2.extend_run(tuple(keys[0]), str(runs))
    assert (runs / keys[0].name()).exists()


def _cells(path, seeds, live_ir=0.4, twin_ir=0.3):
    rows = []
    for s in seeds:
        for baseline, ir in ((False, live_ir + s / 100), (True, twin_ir)):
            key = pilot.PilotCell("directional", 0.0, s, baseline=baseline).key()
            rows.append({"key": key, "net_ir": ir, "lookahead_passed": True})
    path.mkdir(parents=True)
    pd.DataFrame(rows).to_csv(path / "cells.csv", index=False)


def test_the_20_seed_table_reads_seeds_15_to_19_from_the_named_run_and_refuses_a_gap(
    tmp_path, monkeypatch, params
):
    bar2 = _bar2()
    audit = tmp_path / "audit"
    _cells(audit / bar2.TASK99_RUN, range(5, 15), live_ir=0.9)
    _cells(audit / "A-test", range(15, 20), live_ir=0.4)
    monkeypatch.setattr(bar2, "AUDIT_DIR", audit)
    rec = bar2.twenty_seed_recorded("A-test")
    assert set(rec) == {bar2._key(s, k) for s in range(5, 20) for k in ("live", "twin")}
    assert rec[bar2._key(16, "live")] == pytest.approx(0.56)  # from A-test, not task 99
    assert rec[bar2._key(6, "live")] == pytest.approx(0.96)  # from task 99
    with pytest.raises(KeyError):  # a run without seeds 15 to 19 refuses
        bar2.twenty_seed_recorded(bar2.TASK99_RUN)
    out = tmp_path / "pilot_bar2"
    (out / "runs").mkdir(parents=True)
    (out / "measure.json").write_text(json.dumps(bar2.TASK106_COUNTS), encoding="utf-8")
    k = int(params.require("vetoes.multiple_testing")["min_shuffles"])
    rc = bar2.report20(tmp_path / "a3", out / "runs", params, k, "A-test", out)
    assert rc == 3 and not (tmp_path / "a3" / "bar2_20.md").exists()
