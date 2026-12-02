"""decisions/0048: a run at any thread setting but one refuses to start."""

from __future__ import annotations

import pytest

from signal_lab.threads import THREAD_VARS, ThreadSettingError, require_one_thread, thread_setting


def test_one_thread_everywhere_passes(monkeypatch):
    for name in THREAD_VARS:
        monkeypatch.setenv(name, "1")
    assert require_one_thread() == dict.fromkeys(THREAD_VARS, "1")


@pytest.mark.parametrize("name", THREAD_VARS)
def test_any_other_setting_refuses_and_names_it(monkeypatch, name):
    for n in THREAD_VARS:
        monkeypatch.setenv(n, "1")
    monkeypatch.setenv(name, "4")
    with pytest.raises(ThreadSettingError, match=f"{name}=4"):
        require_one_thread()


def test_the_solvers_rayon_pool_is_guarded(monkeypatch):
    """decisions/0078: RAYON_NUM_THREADS is one of the variables, and unset it refuses."""
    assert "RAYON_NUM_THREADS" in THREAD_VARS and len(THREAD_VARS) == 4
    for n in THREAD_VARS:
        monkeypatch.setenv(n, "1")
    monkeypatch.delenv("RAYON_NUM_THREADS")
    assert thread_setting()["RAYON_NUM_THREADS"] == "unset"
    with pytest.raises(ThreadSettingError, match="RAYON_NUM_THREADS=unset"):
        require_one_thread()


@pytest.mark.parametrize("value", ["1  ", " 1", "1\t", "01", "one"])
def test_a_rayon_value_rayon_would_not_parse_as_one_refuses(monkeypatch, value):
    """Rayon reads the value verbatim; "1  " (a make variable with a trailing comment) is not
    parsed by it and the pool falls back to the core count, so it is compared unstripped."""
    for n in THREAD_VARS:
        monkeypatch.setenv(n, "1")
    monkeypatch.setenv("RAYON_NUM_THREADS", value)
    with pytest.raises(ThreadSettingError, match="RAYON_NUM_THREADS"):
        require_one_thread()


def test_the_three_blas_variables_still_tolerate_surrounding_space(monkeypatch):
    """decisions/0048's comparison of the three is unchanged by decisions/0078."""
    for n in THREAD_VARS:
        monkeypatch.setenv(n, "1")
    monkeypatch.setenv("OMP_NUM_THREADS", " 1 ")
    assert require_one_thread()["OMP_NUM_THREADS"] == " 1 "


def test_unset_refuses_and_is_recorded_as_unset(monkeypatch):
    for n in THREAD_VARS:
        monkeypatch.delenv(n, raising=False)
    assert set(thread_setting().values()) == {"unset"}
    with pytest.raises(ThreadSettingError, match="unset"):
        require_one_thread()
