"""Make the print-and-count test modules fail under pytest.

test_hitl_plant, test_protocol and test_pv_source report through a check()
helper that prints ok or FAIL and increments a module-level `failures`
counter. That serves the standalone runs, which return nonzero at the end,
but under pytest nothing ever raised: a test function that printed FAIL was
still collected as passed, so `pytest -q` stayed green whatever the checks
said. This fixture fails the test whose checks moved the counter.
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _fail_on_soft_checks(request):
    module = request.module
    before = getattr(module, "failures", None)
    yield
    if isinstance(before, int):
        after = getattr(module, "failures")
        if after > before:
            pytest.fail(f"{after - before} check(s) printed FAIL",
                        pytrace=False)
