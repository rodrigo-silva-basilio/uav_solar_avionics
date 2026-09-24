"""Read numeric constants from the firmware headers.

One parser for the whole repository. There were three, with three different
regular expressions: one rejected an indented #define, two rejected an
unsigned suffix such as the `4u` on MPPT_SWEEP_DWELL, and none of them said
so. A constant the parser silently skips is a constant some script then
restates by hand, which is how check_constants.py came to report a stale
fault cooldown for a day.

Only plain numeric literals are returned. Expressions, such as
`(1.0f / V_PV_DIVIDER)` or `T_DERATE_START_C`, are skipped rather than
evaluated: a caller that needs one derives it in Python from the literals it
is built from, and gets a KeyError if it asks for one by name.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARAMS_H = ROOT / "firmware" / "include" / "params.h"
SUPERVISOR_H = ROOT / "firmware" / "include" / "supervisor.h"

_DEFINE = re.compile(
    r"^\s*#\s*define\s+(\w+)\s+"
    r"([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)[fFuUlL]*"
    r"\s*(?:/\*.*|//.*)?$")


@lru_cache(maxsize=None)
def read_defines(path: Path = PARAMS_H) -> dict[str, float]:
    """Every plain numeric #define in a header, by name."""
    out: dict[str, float] = {}
    for line in Path(path).read_text().splitlines():
        m = _DEFINE.match(line)
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


def define(name: str, path: Path = PARAMS_H) -> float:
    """One constant, or an error naming the header if it is not there."""
    values = read_defines(path)
    if name not in values:
        raise KeyError(f"{name} is not a plain numeric #define in {path}")
    return values[name]
