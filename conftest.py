"""Fail pytest tests whose check() calls printed FAIL."""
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
