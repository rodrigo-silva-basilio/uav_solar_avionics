"""Check the vectorised P-V sweep against the scalar form of the same model.

The two agree to rounding only at equal n_points. At different grids they
differ by ordinary sampling error.
"""
from __future__ import annotations

import numpy as np

from src.analysis.pdu_shading import (CELL_ISC, CELL_VOC, N_CELLS, V_BYPASS,
                                      make_groups, pv_curve, string_voltage)

N_POINTS = 2000
TOL = 1e-12
GROUPINGS = (2, 3, 6)


def pv_curve_scalar(cell_g: np.ndarray, groups: list[slice],
                    n_points: int = N_POINTS) -> tuple[np.ndarray, np.ndarray]:
    """Reference sweep built from string_voltage, one current at a time."""
    i_max = cell_g.max() * CELL_ISC
    currents = np.linspace(1e-4, i_max * 0.9999, n_points)
    voltages = np.array([string_voltage(i, cell_g, groups) for i in currents])
    powers = voltages * currents
    order = np.argsort(voltages)
    return voltages[order], powers[order]


def cases() -> dict[str, np.ndarray]:
    """Illumination patterns spanning the regimes the model has to handle."""
    rng = np.random.default_rng(0)
    return {
        "uniform": np.ones(N_CELLS),
        "shallow three-level mismatch": np.repeat([0.68, 0.77, 0.84], 28),
        "deep mismatch, centre panel": np.repeat([1.0, 0.2, 1.0], 28),
        "deep mismatch, outer panel": np.repeat([1.0, 1.0, 0.2], 28),
        "continuous spanwise gradient": np.linspace(0.5, 1.0, N_CELLS),
        "random per cell": rng.uniform(0.3, 1.0, N_CELLS),
    }


def test_vectorised_matches_scalar() -> None:
    for name, cell_g in cases().items():
        for n_groups in GROUPINGS:
            groups = make_groups(n_groups)
            _, p_ref = pv_curve_scalar(cell_g, groups)
            _, p_new = pv_curve(cell_g, groups, n_points=N_POINTS)
            rel = abs(p_new.max() - p_ref.max()) / p_ref.max()
            assert rel < TOL, f"{name}, {n_groups} groups: {rel:.2e}"


def test_bypass_costs_a_diode_drop() -> None:
    """A fully shaded group should sit at the diode drop, not at breakdown."""
    cell_g = np.repeat([1.0, 0.0, 1.0], 28)
    voltages, _ = pv_curve(cell_g, make_groups(3))
    # Near open circuit: two lit groups at Voc, one bypassed.
    expected = 2 * 28 * CELL_VOC - V_BYPASS
    assert abs(voltages.max() - expected) < 1e-3


if __name__ == "__main__":
    worst = 0.0
    for g in cases().values():
        for n in GROUPINGS:
            grp = make_groups(n)
            _, a = pv_curve_scalar(g, grp)
            _, b = pv_curve(g, grp, n_points=N_POINTS)
            worst = max(worst, abs(b.max() - a.max()) / a.max())
    test_vectorised_matches_scalar()
    test_bypass_costs_a_diode_drop()
    print(f"worst relative difference: {worst:.2e}   all checks passed")
