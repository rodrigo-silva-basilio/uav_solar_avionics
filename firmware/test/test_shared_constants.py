"""Check that the firmware and the plant model agree on shared constants.

Ten quantities appear in both src/analysis/cv_loop_model.py and
firmware/include/params.h. Nothing enforces that they stay equal, and a
divergence would be silent: the HITL would keep running and measure a
converter that does not exist.

Run from the repository root:
    python firmware/test/test_shared_constants.py
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.analysis import cv_loop_model as m  # noqa: E402

HEADER = ROOT / "firmware" / "include" / "params.h"
DEFINE = re.compile(r"^#define\s+(\w+)\s+([-\d.eE]+)f?\s*(?:/\*|$)", re.M)
TOL = 1e-9


def defines() -> dict[str, float]:
    """Numeric #define values from params.h. Expressions are skipped."""
    out = {}
    for name, value in DEFINE.findall(HEADER.read_text()):
        try:
            out[name] = float(value)
        except ValueError:
            pass
    return out


def expected() -> dict[str, float]:
    """The same quantities, as the plant model computes them."""
    omega_cc = 2 * math.pi * 500.0
    return {
        "L_H": m.L,
        "CIN_F": m.CIN,
        "VBUS_V": m.VBUS,
        "CONTROL_PERIOD_S": m.TD,
        "RL_OHM": m.RL_TYP,
        "NOTCH_F0_HZ": m.NOTCH_F0,
        "NOTCH_ZETA_Z": m.NOTCH_ZZ,
        "NOTCH_ZETA_P": m.NOTCH_ZP,
        "KI_CV": m.anchor_integrator_gain(),
        # omega_c / |di_L/dd| with |di_L/dd| = V_pv / (omega_c * L)
        "KI_CC": omega_cc ** 2 * m.L / m.OPERATING_POINTS[0][1],
    }


def test_shared_constants_agree() -> None:
    header, model = defines(), expected()
    for name, want in model.items():
        assert name in header, f"{name} missing from params.h"
        got = header[name]
        rel = abs(got - want) / abs(want) if want else abs(got)
        assert rel < 1e-3, f"{name}: params.h has {got}, model gives {want}"


if __name__ == "__main__":
    header, model = defines(), expected()
    print(f"{'constant':<20}{'params.h':>14}{'model':>14}{'rel err':>12}")
    print("-" * 60)
    for name, want in model.items():
        got = header.get(name)
        if got is None:
            print(f"{name:<20}{'MISSING':>14}{want:>14.6g}")
            continue
        rel = abs(got - want) / abs(want) if want else abs(got)
        print(f"{name:<20}{got:>14.6g}{want:>14.6g}{rel:>12.2e}")
    test_shared_constants_agree()
    print("\nall shared constants agree")
