"""Fail pytest tests whose check() calls printed FAIL.

test_hitl_plant, test_protocol and test_pv_source report through a check()
helper that prints ok or FAIL and counts failures in a module-level
`failures` variable, for their standalone runs. Since that never raises,
this fixture fails any test that increased the counter.
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _fail_on_soft_checks(request):
    module = request.module
    before = getattr(module, "failures", None)
    yield
    if isinstance(before, int):
        after = module.failures
        if after > before:
            pytest.fail(f"{after - before} check(s) printed FAIL",
                        pytrace=False)
