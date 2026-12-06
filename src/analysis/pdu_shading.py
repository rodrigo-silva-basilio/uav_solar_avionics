"""Partial shading of the array and the choice of bypass grouping.

Under uniform irradiance the P-V curve has one maximum. Under partial shading
the bypass diodes create several, and perturb and observe can settle on the
wrong one. This compares bypass topologies against the shading the reference
platform actually sees.

Geometry (Oettershagen et al., J. Field Robotics 34(7), 2017): the AS-2 wing
is built from three pieces of similar span, with 7 deg of dihedral on the
outer pieces only. The model takes the three panels as equal, 28 cells each.
Unequal aligned splits from 27/30/27 to 24/36/24 move the global peak up
(32.5 to 34.2 V at 25 C, 29.1 to 30.7 V at 60 C), which makes equal panels
the conservative case. Climb and descent tilt the whole wing and cause no
spanwise mismatch. Roll does, through the dihedral, giving three illumination
levels.

The 2 x 42 grouping splits the string on the centreline. Each group then
holds one outer panel and half of the centre panel and is non-uniform whenever
the aircraft rolls. A bypass diode cannot help with mismatch inside its own
group. Grouping per panel removes the mechanism. Group size also matters for
hot spots: a bypassed 42-cell group puts about 24 V of reverse bias on its
worst cell, against the 18 to 24 cells per diode of commercial modules.
"""

from __future__ import annotations

import numpy as np

# Single-diode cell model, fitted to the SunPower C60 bin H datasheet.
CELL_ISC = 6.26      # [A]  short-circuit current at STC
CELL_VOC = 0.684     # [V]  open-circuit voltage
CELL_VMP = 0.577     # [V]  voltage at maximum power
CELL_PMP = 3.38      # [W]  maximum power
VT = 0.02585         # [V]  thermal voltage at 300 K
V_BYPASS = 0.4       # [V]  Schottky bypass diode forward drop

N_CELLS = 84         # cells in series
N_PANELS = 3         # wing is built from three spanwise panels
DIHEDRAL_DEG = 7.0   # outer panels only, the centre panel is flat


def _fit_diode_model() -> tuple[float, float]:
    """Return (ideality factor, saturation current) matching the datasheet.

    Bisects on n so that the MPP falls at the datasheet Vmp; I0 follows from
    the open-circuit condition.
    """
    imp = CELL_PMP / CELL_VMP

    def residual(n: float) -> float:
        i0 = CELL_ISC / (np.exp(CELL_VOC / (n * VT)) - 1.0)
        return CELL_ISC - i0 * (np.exp(CELL_VMP / (n * VT)) - 1.0) - imp

    lo, hi = 1.0, 3.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if residual(lo) * residual(mid) <= 0:
            hi = mid
        else:
            lo = mid
    n = 0.5 * (lo + hi)
    return n, CELL_ISC / (np.exp(CELL_VOC / (n * VT)) - 1.0)


N_IDEALITY, I_SAT = _fit_diode_model()


def cell_voltage(current: float, photocurrent: float) -> float:
    """Cell terminal voltage [V] at a given current and illumination."""
    arg = (photocurrent - current) / I_SAT + 1.0
    if arg <= 1e-12:
        return -np.inf
    return N_IDEALITY * VT * np.log(arg)


def panel_irradiance(roll_deg: float, sun_zenith_deg: float) -> np.ndarray:
    """Relative irradiance on each of the three panels during a roll.

    Sun in the roll plane, the worst case for spanwise mismatch. The centre
    panel normal sits at the roll angle, the outer ones at roll -/+ dihedral.
    """
    tilts = np.array([roll_deg - DIHEDRAL_DEG, roll_deg, roll_deg + DIHEDRAL_DEG])
    incidence = np.deg2rad(tilts - sun_zenith_deg)
    return np.clip(np.cos(incidence), 0.0, None)


def cell_irradiance(panel_levels: np.ndarray) -> np.ndarray:
    """Expand per-panel irradiance to a per-cell array along the span."""
    per_panel = N_CELLS // N_PANELS
    return np.repeat(panel_levels, per_panel)


def make_groups(n_groups: int) -> list[slice]:
    """Partition the series string into equal bypass groups."""
    size = N_CELLS // n_groups
    return [slice(k * size, (k + 1) * size) for k in range(n_groups)]


def string_voltage(current: float, cell_g: np.ndarray,
                   groups: list[slice]) -> float:
    """String voltage [V] at a given current, with bypass diodes active.

    A group whose weakest cell cannot carry the string current is bypassed and
    sits at -V_BYPASS. The reverse-breakdown region of the shaded cell is not
    modelled. Scalar reference for test_pv_curve. pv_curve is the vectorised
    form used elsewhere.
    """
    total = 0.0
    for grp in groups:
        photocurrents = cell_g[grp] * CELL_ISC
        if current >= photocurrents.min():
            total -= V_BYPASS
        else:
            total += sum(cell_voltage(current, iph) for iph in photocurrents)
    return total


def pv_curve(cell_g: np.ndarray, groups: list[slice],
             n_points: int = 2000) -> tuple[np.ndarray, np.ndarray]:
    """Sample the string P-V curve, sorted by voltage. Returns (V, P)."""
    iph = cell_g * CELL_ISC
    currents = np.linspace(1e-4, float(cell_g.max()) * CELL_ISC * 0.9999,
                           n_points)

    arg = (iph[None, :] - currents[:, None]) / I_SAT + 1.0
    v_cells = np.where(arg > 1e-12,
                       N_IDEALITY * VT * np.log(np.maximum(arg, 1e-300)),
                       -np.inf)

    voltages = np.zeros(n_points)
    for grp in groups:
        bypassed = currents >= iph[grp].min()
        voltages += np.where(bypassed, -V_BYPASS, v_cells[:, grp].sum(axis=1))

    powers = voltages * currents
    order = np.argsort(voltages)
    return voltages[order], powers[order]


def run_po(voltages: np.ndarray, powers: np.ndarray,
           step: float = 0.25, n_steps: int = 600) -> tuple[float, float]:
    """Settle point of a P&O search descending from open circuit.

    Starting near Voc matches the converter's cold start, and is also where
    P&O is most likely to lock onto a high-voltage local maximum.
    """
    def power_at(v: float) -> float:
        return float(np.interp(v, voltages, powers))

    v = voltages.max() * 0.98
    direction = -1.0
    p_prev = power_at(v)

    for _ in range(n_steps):
        v_next = np.clip(v + direction * step, voltages.min(), voltages.max())
        p_next = power_at(v_next)
        if p_next < p_prev:
            direction = -direction
        v, p_prev = v_next, p_next

    return v, power_at(v)


def evaluate(cell_g: np.ndarray, n_groups: int) -> dict:
    """Global maximum, P&O settle point and capture for one topology."""
    groups = make_groups(n_groups)
    voltages, powers = pv_curve(cell_g, groups)
    idx = int(np.argmax(powers))
    v_settle, p_settle = run_po(voltages, powers)
    return {
        "p_global": powers[idx],
        "v_global": voltages[idx],
        "p_settle": p_settle,
        "v_settle": v_settle,
        "capture": p_settle / powers[idx] if powers[idx] > 0 else 0.0,
    }


TOPOLOGIES = {
    "2 x 42 (initial design)": 2,
    "3 x 28 (per panel)": 3,
    "6 x 14 (two per panel)": 6,
}


def _report(title: str, cell_g: np.ndarray) -> None:
    print(f"\n{title}")
    print(f"  panel irradiance: "
          f"{', '.join(f'{x:.3f}' for x in cell_g[::N_CELLS // N_PANELS])}")
    print(f"  {'topology':<24}{'global MPP':>12}{'P&O settles':>14}"
          f"{'capture':>10}")
    print("  " + "-" * 60)
    for label, n in TOPOLOGIES.items():
        r = evaluate(cell_g, n)
        print(f"  {label:<24}{r['p_global']:>8.1f} W  "
              f"{r['p_settle']:>8.1f} W at {r['v_settle']:>4.1f} V"
              f"{r['capture'] * 100:>9.1f}%")


def main() -> None:
    print("=" * 66)
    print("Partial shading and the choice of bypass grouping")
    print("=" * 66)
    print(f"cell model: n = {N_IDEALITY:.3f}, I0 = {I_SAT:.2e} A")
    print(f"array: {N_CELLS} cells, {N_PANELS} panels, "
          f"{DIHEDRAL_DEG:.0f} deg dihedral on the outer panels")

    _report("Level flight, uniform illumination",
            cell_irradiance(np.ones(N_PANELS)))

    for roll in (20.0, 40.0, 60.0):
        levels = panel_irradiance(roll, sun_zenith_deg=60.0)
        _report(f"Roll {roll:.0f} deg, sun 30 deg above the horizon",
                cell_irradiance(levels))

    # Localised shade stands for a fuselage or structural shadow on part of the
    # span, which the dihedral argument cannot rule out.
    for name, levels in [
        ("one outer panel at 60 %", np.array([1.0, 1.0, 0.6])),
        ("one outer panel at 20 %", np.array([1.0, 1.0, 0.2])),
        ("centre panel at 20 %", np.array([1.0, 0.2, 1.0])),
    ]:
        _report(f"Localised shade, {name}", cell_irradiance(levels))


if __name__ == "__main__":
    main()
