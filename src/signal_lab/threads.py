"""
One thread is the lab's reference configuration (decisions/0048).

The recorded numbers depend on the thread count: HANDOFF task 49 measured
four goldens in `tests/test_baseline.py` that read differently with the three
BLAS variables set to 1 than with them unset (net IR differences of 1e-4 to
1e-3), and with them at 1 the same four values came back from two fresh
processes. It did not measure a difference between runs at one setting. `make`
exports the variables; a run made at any other setting refuses to start rather
than record a number made under a configuration it cannot name.

`RAYON_NUM_THREADS` is the fourth (decisions/0078): the default solver,
CLARABEL, runs its linear algebra in a rayon pool sized by the machine's core
count unless that variable caps it (HANDOFF task 105 found 32 working threads a
worker). At 1 the reference runs reproduced with a gap of 0 (HANDOFF task 108).
Rayon reads the value as it stands, so it is compared without stripping: a
value such as "1  " would be ignored by rayon and the pool would be sized by
the core count again. Run files and summaries made before decisions/0078
record the three BLAS variables and stand as recorded (decisions/0048 item 4,
by analogy).
"""

from __future__ import annotations

import os

THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS")

# Read verbatim by their library, so a padded value is not the setting it looks like.
_EXACT_VARS = frozenset({"RAYON_NUM_THREADS"})


class ThreadSettingError(RuntimeError):
    pass


def thread_setting() -> dict[str, str]:
    """The variables of THREAD_VARS as set, `unset` where absent. Recorded in run summaries."""
    return {name: os.environ.get(name, "unset") for name in THREAD_VARS}


def _is_one(name: str, value: str) -> bool:
    return (value if name in _EXACT_VARS else value.strip()) == "1"


def require_one_thread() -> dict[str, str]:
    setting = thread_setting()
    bad = {k: v for k, v in setting.items() if not _is_one(k, v)}
    if bad:
        shown = ", ".join(f"{k}={v}" for k, v in bad.items())
        raise ThreadSettingError(
            f"numbers are made at one thread (decisions/0048, 0078); {shown}. "
            f"Use `make <target>`, which sets all {len(THREAD_VARS)} to 1, or export "
            f"{' '.join(f'{k}=1' for k in THREAD_VARS)} before calling python directly."
        )
    return setting
