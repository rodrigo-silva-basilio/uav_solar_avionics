"""Numeric constants read from the firmware headers.

The single parser for #define values in the repository. It accepts indented
defines and C suffixes such as 4u or 0.5f. Only plain decimal literals are
returned. Expressions such as (1.0f / V_PV_DIVIDER) are skipped: a caller
that needs one derives it from its literals, and asking for it by name raises
a KeyError.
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
