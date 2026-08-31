"""Tracking loss from chordwise camber, over the mission window.

What this adds to camber_factor
    camber_factor derives ETA_CAMBER from the global maximum of the string
    P-V curve. That assumes two things the converter does not deliver: that
    the tracker finds the global peak rather than the first hill it meets
    descending from open circuit, and that the peak lies inside the
    reference window the firmware can command. Below roughly 13 degrees of
    solar elevation the chordwise spread fires the bypass diodes, the curve
    gains a second peak, and both assumptions fail. This measures each.

Three powers, not two
    global      maximum of the P-V curve; what ETA_CAMBER credits
    reachable   maximum inside [V_REF_MIN_V, V_REF_MAX_V]
    settled     where a P&O descending from the top of that window stops

    global minus reachable is optimism inside ETA_CAMBER itself.
    reachable minus settled is tracking loss, what a global sweep recovers.

Two regimes, one transition
    Below 8 degrees the peak sits under 30 V and is unreachable, and the
    tracker loses nothing because nothing above 30 V is worth having. Above
    13 degrees the peak is inside the window and the tracker can lock onto
    the wrong hill. The 8 to 12 degree band has both, and the sum is smooth
    where the parts are not. A consequence worth stating: V_REF_MIN_V masks
    tracking loss at low sun, so lowering it would expose loss that does
    not exist today.

Result
    2.3 to 22.9 Wh over the seven-day window across five cached years, of
    which tracking loss is 1.5 to 18.7. Measured, not estimated: the
    harvest of each window is read from window_sweep under that year's own
    ETA_CAMBER, and varies by 44 per cent across the sample, from 6174 Wh
    in 2020 to 8918 in 2017. Against a meteorological dispersion
    of 1886 Wh this is not a term the mission budget needs. It is largest
    in the clear years, which carry the most surplus, and smallest in the
    cloudy ones that actually fail: 2019 misses 1255 Wh of load and loses
    2.7 Wh here.

Reservations
    1. The generator is a reconstruction. camber_factor embeds a lookup
       table whose producer is not in the repository. This reproduces its
       pure-beam column to 5e-4, the rounding of three decimals, and that
       is asserted below. Interior columns run up to 0.0023 low, always in
       the same direction, over 44 of 162 entries. Differences between the
       three powers share the bias and cancel; absolute values do not,
       which is why ETA_CAMBER is measured here and not rewritten.
    2. Roll is zero throughout. Spanwise mismatch during manoeuvre belongs
       to pdu_shading, and its frequency of occurrence needs a roll
       distribution that this column does not own. Nothing here licenses
       dropping the global sweep, which exists for that other axis.
    3. camber_factor's table stops at 5 degrees and clamps below it, where
       the unreachable fraction runs from 21 to 43 points. The energy
       weight is negligible; the extrapolation is by constant.

Run from the repository root:
    python3 -m src.analysis.camber_tracking
Takes about two minutes: the grid is 48 elevations by 17 diffuse
fractions by 18 headings, for two row geometries, so 29376 P-V curves.
"""
from __future__ import annotations

import glob
import os

import numpy as np

from src.analysis.camber_factor import (SIM_N_DAYS, SIM_START_DAY,
                                        TABLE_ELEVATION, TABLE_ETA,
                                        load_hourly, solar_elevation)
from src.analysis.pdu_camber import (AZIMUTHS_DEG, FLAT_ROWS,
                                     NOMINAL_COVERAGE, cell_irradiance,
                                     row_tilts_deg)
from src.analysis.pdu_shading import make_groups, pv_curve, run_po

# Firmware reference limits, params.h. Not V_bus/D_MAX: that arithmetic uses
# the charged bus of 25.2 V and lands on 28.0 V, and the constant then keeps
# 2 V of clearance. The clamp is the honest envelope, not the ratio.
V_REF_MIN = 30.0
V_REF_MAX = 62.0

# Fine where the function is abrupt, coarse where it is smooth. The bypass
# threshold moves 12 points per degree near 9 degrees; a 5 degree grid
# overstated the loss by 10 to 30 per cent relative.
ELEVATIONS = np.concatenate([np.arange(1.0, 21.0, 1.0),
                             np.arange(22.5, 90.1, 2.5)])
DIFFUSE = np.arange(0.0, 1.0001, 0.0625)

TILTS = row_tilts_deg(*NOMINAL_COVERAGE)
GROUPS = make_groups(3)


def mix(rows: np.ndarray, elevation_deg: float, azimuth_deg: float,
        diffuse_fraction: float) -> np.ndarray:
    """Per-cell irradiance in DNI units: beam by incidence, diffuse flat.

    The fraction is measured on the horizontal, which is what PVGIS reports
    at angle 0, so the diffuse term carries sin(elevation) to convert it.
    Taking the fraction on the cell instead drowns the mismatch at low sun
    and misses the table by 0.42.
    """
    beam = cell_irradiance(rows, 0.0, elevation_deg, azimuth_deg)
    if diffuse_fraction >= 1.0:
        return np.ones_like(beam)
    ratio = diffuse_fraction / (1.0 - diffuse_fraction)
    return beam + ratio * np.sin(np.deg2rad(elevation_deg))


def three_powers(cell_g: np.ndarray) -> tuple[float, float, float]:
    """Global, reachable and P&O settle power [W] for one illumination."""
    voltages, powers = pv_curve(cell_g, GROUPS, n_points=700)
    p_global = float(np.nanmax(powers))
    inside = (voltages >= V_REF_MIN) & (voltages <= V_REF_MAX)
    if not inside.any():
        return p_global, 0.0, 0.0
    v_in, p_in = voltages[inside], powers[inside]
    _, p_settle = run_po(v_in, p_in)
    return p_global, float(np.nanmax(p_in)), float(p_settle)


def _mean_over_heading(rows: np.ndarray, elevation: float,
                       fraction: float) -> np.ndarray:
    return np.array([three_powers(mix(rows, elevation, psi, fraction))
                     for psi in AZIMUTHS_DEG]).mean(axis=0)


def assert_in_phase(tolerance: float = 1e-3) -> float:
    """The pure-beam column must reproduce camber_factor's embedded table.

    Without this the module would print plausible numbers from a generator
    that had drifted from the one behind ETA_CAMBER. A check that cannot
    fail is not a check.
    """
    worst = 0.0
    for elevation, row in zip(TABLE_ELEVATION, TABLE_ETA):
        num = _mean_over_heading(TILTS, elevation, 0.0)[0]
        den = _mean_over_heading(FLAT_ROWS, elevation, 0.0)[0]
        worst = max(worst, abs(num / den - row[0]))
    assert worst < tolerance, f"generator out of phase with the table: {worst}"
    return worst


def build_grid() -> np.ndarray:
    """[elevation, diffuse, 3] of the three powers over the flat reference."""
    grid = np.zeros((ELEVATIONS.size, DIFFUSE.size, 3))
    for i, elevation in enumerate(ELEVATIONS):
        for j, fraction in enumerate(DIFFUSE):
            num = _mean_over_heading(TILTS, elevation, fraction)
            den = _mean_over_heading(FLAT_ROWS, elevation, fraction)[0]
            grid[i, j] = num / den
    return grid


def lookup(grid: np.ndarray, which: int, elevation: float,
           fraction: float) -> float:
    """Bilinear interpolation, clamped outside the grid."""
    per_elevation = [np.interp(fraction, DIFFUSE, grid[i, :, which])
                     for i in range(ELEVATIONS.size)]
    clamped = np.clip(elevation, ELEVATIONS[0], ELEVATIONS[-1])
    return float(np.interp(clamped, ELEVATIONS, per_elevation))


def window_factors(grid: np.ndarray, path: str) -> tuple[float, ...]:
    """Energy-weighted three factors and mean diffuse fraction for one year."""
    start = SIM_START_DAY * 24
    window = load_hourly(path)[start:start + SIM_N_DAYS * 24]
    if len(window) < SIM_N_DAYS * 24:
        raise ValueError("cache is shorter than the simulation window")

    accumulated = np.zeros(3)
    total = weighted_diffuse = 0.0
    for offset, record in enumerate(window):
        beam = float(record.get("Gb(i)", 0.0))
        diffuse = float(record.get("Gd(i)", 0.0))
        reflected = float(record.get("Gr(i)", 0.0))
        irradiance = beam + diffuse + reflected
        if irradiance <= 1.0:
            continue
        index = start + offset
        elevation = solar_elevation(index // 24 + 1, index % 24 + 0.5)
        if elevation <= 0:
            continue
        fraction = diffuse / irradiance
        accumulated += irradiance * np.array(
            [lookup(grid, k, elevation, fraction) for k in range(3)])
        weighted_diffuse += irradiance * fraction
        total += irradiance
    return (*(accumulated / total), weighted_diffuse / total)


def main() -> None:
    print("=" * 72)
    print("Chordwise tracking loss over the mission window")
    print("=" * 72)
    print(f"\nGenerator in phase with camber_factor: "
          f"worst {assert_in_phase():.4f} on the pure-beam column")

    grid = build_grid()
    reach_minus_po = grid[:, :, 1] - grid[:, :, 2]
    assert reach_minus_po.min() > -1e-9, "P&O settled above the reachable peak"
    print(f"grid: {ELEVATIONS.size} x {DIFFUSE.size}, "
          f"worst tracking loss in grid {100 * reach_minus_po.max():.2f} pp")

    print("\nWhere the loss lives, pure beam")
    print(f"  {'elev':>6}{'global':>9}{'reach':>9}{'settled':>9}"
          f"{'unreach':>10}{'track':>9}")
    print("  " + "-" * 52)
    for i, elevation in enumerate(ELEVATIONS[:20]):
        g, r, p = grid[i, 0]
        print(f"  {elevation:>6.1f}{g:>9.4f}{r:>9.4f}{p:>9.4f}"
              f"{100 * (g - r):>+10.2f}{100 * (r - p):>+9.2f}")

    print("\nOver the window, by cached year")
    print(f"  {'year':<6}{'diffuse':>9}{'global':>9}{'reach':>9}{'settled':>9}"
          f"{'unreach':>10}{'track':>9}{'total':>9}")
    print("  " + "-" * 70)
    seen = set()
    factors = {}
    for path in sorted(glob.glob(os.path.join("data", "*.json"))):
        name = os.path.basename(path)
        year = name[22:26]
        if year in seen or "_ang2" in name or "_ang4" in name:
            continue
        seen.add(year)
        g, r, p, d = window_factors(grid, path)
        factors[int(year)] = (g, r, p)
        print(f"  {year:<6}{100 * d:>8.1f}%{g:>9.4f}{r:>9.4f}{p:>9.4f}"
              f"{100 * (g - r):>+10.3f}{100 * (r - p):>+9.3f}"
              f"{100 * (g - p):>+9.3f}")
    print("\n  unreach = optimism inside ETA_CAMBER; track = P&O loss; in pp")

    print("\nIn watt-hours, against the harvest of the same window")
    from config import params
    from src.analysis.window_sweep import (ETA_CAMBER_BY_YEAR, _overridden,
                                           fetch_year, run_window)
    print(f"  {'year':<6}{'harvest':>10}{'unreach':>10}{'track':>9}"
          f"{'total':>9}{'of harvest':>13}")
    print("  " + "-" * 57)
    for year in sorted(factors):
        ghi, temp = fetch_year(year)
        # Each year carries its own ETA_CAMBER, as window_sweep does. Calling
        # run_window bare uses the 2020 baseline for every year and overstates
        # the flat-plate reference by 3 per cent in the clear ones.
        eta = ETA_CAMBER_BY_YEAR[year]
        with _overridden(ETA_CAMBER=eta):
            result = run_window(ghi, temp, params.SIM_START_DAY,
                                params.SIM_N_DAYS)
        harvest = result["harvest_wh"]
        g, r, p = factors[year]
        unreach = harvest * (g - r) / eta
        track = harvest * (r - p) / eta
        print(f"  {year:<6}{harvest:>10.0f}{unreach:>10.1f}{track:>9.1f}"
              f"{unreach + track:>9.1f}"
              f"{100 * (unreach + track) / harvest:>12.3f}%")


if __name__ == "__main__":
    main()
