"""Tracking loss from chordwise camber over the mission window.

camber_factor credits the global maximum of the P-V curve. The converter
delivers less when the peak lies outside the reference window it can command,
or when P&O, descending from the top of that window, stops on a lower hill.
Both happen at low sun, once the row spread fires the bypass diodes. Three
powers are computed:

    global      maximum of the P-V curve (what ETA_CAMBER credits)
    reachable   maximum inside [V_REF_MIN, V_REF_MAX]
    settled     where P&O stops, starting from the top of that window

global - reachable is optimism inside ETA_CAMBER, and reachable - settled is
tracking loss, which a global sweep would recover. Below 8 deg of elevation
the peak sits under 30 V and is unreachable. Above 13 deg it is reachable but
P&O can lock onto the wrong hill. Between the two both terms appear. Note
that V_REF_MIN hides tracking loss at low sun.

Over the seven-day window this comes to 1.6 to 4.3 Wh across the five cached
years, nearly all of it tracking loss, against harvests of 6180 to 8949 Wh.

Limitations:
  1. The generator is a reconstruction of the one behind camber_factor's
     table. Its pure-beam column matches to 5e-4 (asserted below), and
     interior columns run up to 0.0023 low. Differences between the three
     powers share that bias. Absolute values do not.
  2. Roll is zero throughout. Spanwise mismatch from manoeuvre is covered by
     pdu_shading.
  3. The table stops at 5 deg and is clamped below it, where the energy
     weight is negligible.

Run from the repository root (about two minutes: 48 elevations x 17 diffuse
fractions x 18 headings x 2 row geometries = 29376 P-V curves):
    python -m src.analysis.camber_tracking
"""
from __future__ import annotations

import glob
import os

import numpy as np

from src.analysis.camber_factor import (SIM_N_DAYS, SIM_START_DAY,
                                        TABLE_ELEVATION, TABLE_ETA,
                                        load_hourly, record_utc_hour,
                                        solar_elevation)
from src.analysis.pdu_camber import (AZIMUTHS_DEG, FLAT_ROWS,
                                     NOMINAL_COVERAGE, cell_irradiance,
                                     row_tilts_deg)
from src.analysis.pdu_shading import make_groups, pv_curve, run_po

# Firmware reference clamp, V_REF_MIN_V / V_REF_MAX_V in params.h. The lower
# limit keeps 2 V above V_bus/D_MAX at the charged bus (25.2 V -> 28.0 V).
V_REF_MIN = 30.0
V_REF_MAX = 62.0

# 1 deg steps at low sun, where the bypass threshold moves about 12 points per
# degree. A 5 deg grid there overstates the loss by 10 to 30 % relative.
ELEVATIONS = np.concatenate([np.arange(1.0, 21.0, 1.0),
                             np.arange(22.5, 90.1, 2.5)])
DIFFUSE = np.arange(0.0, 1.0001, 0.0625)

TILTS = row_tilts_deg(*NOMINAL_COVERAGE)
GROUPS = make_groups(3)


def mix(rows: np.ndarray, elevation_deg: float, azimuth_deg: float,
        diffuse_fraction: float) -> np.ndarray:
    """Per-cell irradiance in DNI units: beam by incidence, diffuse flat.

    The diffuse fraction is on the horizontal (PVGIS at angle 0), hence the
    sin(elevation) factor relative to the beam term.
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
    """Check the pure-beam column against camber_factor's embedded table."""
    worst = 0.0
    for elevation, row in zip(TABLE_ELEVATION, TABLE_ETA, strict=True):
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
        elevation = solar_elevation(index // 24 + 1,
                                    record_utc_hour(record, index))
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
        # Each year with its own ETA_CAMBER, as in window_sweep. The 2020
        # value would overstate the clear years by about 3 %.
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
