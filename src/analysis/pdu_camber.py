"""Chordwise mismatch from the curvature of the wing section.

pdu_shading resolves illumination per spanwise panel. The upper surface of a
cambered section is not flat either. Cell rows at different chordwise stations
then carry different photocurrents while sitting in series in the same bypass
group. Parada (LEEUAV, IST 2016) covers this with a flat 90 % factor,
and this module computes it. Since a cell integrates irradiance over its area,
the mismatch is between rows, set by each row's mean slope over its extent.

Layout, from the module areas in Oettershagen et al. (arXiv:1703.07385,
Table 1): 0.184 m2 x 4 and 0.307 m2 x 2. With 0.015333 m2 per cell that is
12 and 20 cells, giving 12 + 20 + 12 = 44 per row and 88 in two rows, which
matches the published cell count. The areas close to 0.1 %. Span 44 x 0.125 m
= 5.50 m, 97 % of 5.69 m. The chord from the lift balance (6.8 kg, 8 to
9 m/s, CL 0.9 to 1.1) is 0.24 to 0.34 m. Two 125 mm rows therefore cover 74 to
100 % of it, and the forward row starts near the leading edge, where the slope
is steepest.
This wing: 84 cells as 2 x 42.

Result: the daily energy-weighted factor is about 90 %. Below about 20 deg of
solar elevation the row spread fires the bypass diodes. Giving each row its
own group recovers most of the low-sun loss but only one point of daily
energy.
"""
from __future__ import annotations

import numpy as np

from src.analysis.pdu_shading import (CELL_ISC, DIHEDRAL_DEG, N_CELLS, N_PANELS,
                         make_groups, panel_irradiance, pv_curve)

CELLS_PER_PANEL = N_CELLS // N_PANELS

# Sun azimuths for averaging over heading. The aircraft loiters and no
# heading is privileged.
AZIMUTHS_DEG = np.arange(0.0, 360.0, 20.0)
FLAT_ROWS = np.array([0.0, 0.0])

# Reference latitude and section for the daily integration. The NACA 4-digit
# section stands in for the class of aerofoil. report_sensitivity varies it.
LATITUDE_DEG = 40.0
SECTION_CAMBER = 0.05
SECTION_CAMBER_POS = 0.40
SECTION_THICKNESS = 0.13


def upper_surface(n_points: int = 4001, camber: float = SECTION_CAMBER,
                  camber_pos: float = SECTION_CAMBER_POS,
                  thickness: float = SECTION_THICKNESS
                  ) -> tuple[np.ndarray, np.ndarray]:
    """Upper surface of a four-digit section. Returns (x/c, y/c)."""
    x = np.linspace(1e-6, 1.0, n_points)
    m, p, t = camber, camber_pos, thickness

    slope = np.where(x < p, 2 * m / p**2 * (p - x),
                     2 * m / (1 - p)**2 * (p - x))
    mean_line = np.where(x < p, m / p**2 * (2 * p * x - x**2),
                         m / (1 - p)**2 * ((1 - 2 * p) + 2 * p * x - x**2))
    half_thickness = 5 * t * (0.2969 * np.sqrt(x) - 0.1260 * x
                              - 0.3516 * x**2 + 0.2843 * x**3
                              - 0.1015 * x**4)

    theta = np.arctan(slope)
    return (x - half_thickness * np.sin(theta),
            mean_line + half_thickness * np.cos(theta))


def surface_slope_deg(**section) -> tuple[np.ndarray, np.ndarray]:
    """Local surface slope [deg] against chordwise station."""
    x, y = upper_surface(**section)
    return x, np.rad2deg(np.arctan(np.gradient(y, x)))


def row_tilts_deg(x_start: float, x_end: float, n_rows: int = 2,
                  **section) -> np.ndarray:
    """Mean surface slope [deg] of each row covering x_start to x_end."""
    x, slope = surface_slope_deg(**section)
    edges = np.linspace(x_start, x_end, n_rows + 1)
    return np.array([slope[(x >= lo) & (x <= hi)].mean()
                     for lo, hi in zip(edges[:-1], edges[1:], strict=True)])


def surface_normals(row_tilt_deg: np.ndarray,
                    panel_tilt_deg: np.ndarray) -> np.ndarray:
    """Unit normals [n_panels, n_rows, 3] in the aircraft frame.

    Frame: x forward, y left, z up. A row is tilted about the spanwise axis by
    its chordwise slope (positive faces forward). A panel is tilted about the
    fore-aft axis by roll -/+ dihedral (positive roll tilts the normal to the right).
    """
    beta = np.deg2rad(np.atleast_1d(row_tilt_deg))[None, :]
    gamma = np.deg2rad(panel_tilt_deg)[:, None]
    return np.stack([np.sin(beta) * np.ones_like(gamma),
                     -np.sin(gamma) * np.cos(beta),
                     np.cos(gamma) * np.cos(beta)], axis=-1)


def sun_direction(elevation_deg: float, azimuth_deg: float) -> np.ndarray:
    """Unit vector to the sun. Azimuth is measured from the nose, to the right."""
    h, psi = np.deg2rad(elevation_deg), np.deg2rad(azimuth_deg)
    return np.array([np.cos(h) * np.cos(psi),
                     -np.cos(h) * np.sin(psi),
                     np.sin(h)])


def cell_irradiance(row_tilt_deg: np.ndarray, roll_deg: float,
                    elevation_deg: float, azimuth_deg: float) -> np.ndarray:
    """Relative irradiance per cell, from both dihedral and chordwise slope."""
    panel_tilt = roll_deg + np.array([-DIHEDRAL_DEG, 0.0, DIHEDRAL_DEG])
    normals = surface_normals(row_tilt_deg, panel_tilt)
    factor = np.clip(normals @ sun_direction(elevation_deg, azimuth_deg),
                     0.0, None)
    cells_per_row = CELLS_PER_PANEL // np.atleast_1d(row_tilt_deg).size
    return np.repeat(factor, cells_per_row, axis=1).reshape(-1)


def global_mpp(cell_g: np.ndarray, n_groups: int = 3) -> float:
    """Power [W] at the global maximum of the string P-V curve."""
    _, powers = pv_curve(cell_g, make_groups(n_groups), n_points=700)
    return float(np.nanmax(powers))


def bypass_active_at_mpp(cell_g: np.ndarray, n_groups: int = 3) -> bool:
    """True if a group is bypassed at the global maximum.

    Separates a continuous derate from a multi-peak curve.
    """
    groups = make_groups(n_groups)
    voltages, powers = pv_curve(cell_g, groups, n_points=700)
    k = int(np.nanargmax(powers))
    i_mpp = powers[k] / max(voltages[k], 1e-9)
    return any(i_mpp >= (cell_g[grp] * CELL_ISC).min() for grp in groups)


def power_over_heading(row_tilt_deg: np.ndarray, elevation_deg: float,
                       roll_deg: float = 0.0, n_groups: int = 3) -> float:
    """Mean power [W] over all headings at a given solar elevation."""
    return float(np.mean([
        global_mpp(cell_irradiance(row_tilt_deg, roll_deg, elevation_deg, psi),
                   n_groups)
        for psi in AZIMUTHS_DEG]))


def camber_efficiency(row_tilt_deg: np.ndarray, n_groups: int = 3,
                      n_steps: int = 61) -> float:
    """Daily energy with camber, relative to the flat-plate model [%].

    Equinox at LATITUDE_DEG, averaged over heading, each instant weighted by
    sin(elevation). This is the factor to apply to a flat-array budget.
    """
    lat = np.deg2rad(LATITUDE_DEG)
    hour_angles = np.linspace(-np.pi / 2 + 1e-3, np.pi / 2 - 1e-3, n_steps)

    e_flat = e_camber = 0.0
    for hour_angle in hour_angles:
        elevation = np.rad2deg(np.arcsin(np.cos(lat) * np.cos(hour_angle)))
        if elevation <= 0.5:
            continue
        weight = np.sin(np.deg2rad(elevation))
        e_flat += weight * power_over_heading(FLAT_ROWS, elevation,
                                              n_groups=n_groups)
        e_camber += weight * power_over_heading(row_tilt_deg, elevation,
                                                n_groups=n_groups)
    return 100.0 * e_camber / e_flat


COVERAGES = [(0.15, 0.85), (0.10, 0.90), (0.07, 0.93), (0.05, 0.97)]
NOMINAL_COVERAGE = (0.07, 0.93)


def check_against_spanwise_model() -> None:
    """With flat rows this must reproduce pdu_shading.panel_irradiance."""
    print("\nConsistency with the spanwise model (flat rows)")
    worst = 0.0
    for roll, zenith in [(0, 60), (20, 60), (40, 60), (0, 70), (0, 80)]:
        new = cell_irradiance(FLAT_ROWS, roll, 90 - zenith,
                              90.0)[::CELLS_PER_PANEL]
        old = panel_irradiance(roll, zenith)
        worst = max(worst, float(np.abs(new - old).max()))
    print(f"  worst difference over five cases: {worst:.1e}")
    assert worst < 1e-9, "chordwise model does not reduce to the spanwise one"


def report_geometry() -> None:
    print("\nEffective row tilt against chordwise coverage")
    print(f"  {'coverage':<18}{'forward row':>14}{'aft row':>12}{'spread':>11}")
    print("  " + "-" * 55)
    for lo, hi in COVERAGES:
        tilts = row_tilts_deg(lo, hi)
        print(f"  x/c {lo:.2f} to {hi:.2f}{tilts[0]:>11.1f} deg"
              f"{tilts[1]:>9.1f} deg{tilts[0] - tilts[1]:>8.1f} deg")


def report_elevation() -> None:
    tilts = row_tilts_deg(*NOMINAL_COVERAGE)
    print(f"\nEffect against solar elevation "
          f"(spread {tilts[0] - tilts[1]:.1f} deg)")
    print(f"  {'elevation':>10}{'flat':>10}{'cambered':>11}{'factor':>10}"
          f"{'bypass':>9}")
    print("  " + "-" * 50)
    for elevation in [85, 70, 60, 45, 30, 20, 15, 10, 5]:
        flat = power_over_heading(FLAT_ROWS, elevation)
        cambered = power_over_heading(tilts, elevation)
        fires = any(bypass_active_at_mpp(
            cell_irradiance(tilts, 0.0, elevation, psi))
            for psi in AZIMUTHS_DEG[::4])
        print(f"  {elevation:>8} deg{flat:>8.1f} W{cambered:>9.1f} W"
              f"{100 * cambered / flat:>9.1f}%{('yes' if fires else 'no'):>9}")


def report_grouping() -> None:
    """Whether bypass grouping recovers the chordwise loss.

    Only if each row gets its own group. With the string run panel by panel
    and row by row, 3 x 28 keeps both rows together and 6 x 14 separates
    them. A chordwise serpentine would separate nothing.
    """
    tilts = row_tilts_deg(*NOMINAL_COVERAGE)
    print("\nGrouping, assuming the string runs panel by panel, row by row")
    print(f"  {'elevation':>10}{'flat':>9}{'2 x 42':>9}{'3 x 28':>9}"
          f"{'6 x 14':>9}{'6x14 gain':>12}")
    print("  " + "-" * 58)
    for elevation in [85, 45, 30, 20, 15, 10, 5]:
        flat = power_over_heading(FLAT_ROWS, elevation)
        by_group = [power_over_heading(tilts, elevation, n_groups=n)
                    for n in (2, 3, 6)]
        gain = 100 * (by_group[2] - by_group[1]) / by_group[1]
        print(f"  {elevation:>8} deg{flat:>7.1f} W{by_group[0]:>7.1f} W"
              f"{by_group[1]:>7.1f} W{by_group[2]:>7.1f} W{gain:>+11.1f}%")

    print("\n  Daily energy relative to the flat-plate model")
    for n in (2, 3, 6):
        print(f"    {n} groups: {camber_efficiency(tilts, n_groups=n):.2f}%")


def report_sensitivity() -> None:
    print("\nSensitivity to the section, which is the dominant unknown")
    print(f"  {'section':<22}{'spread':>10}{'daily factor':>15}")
    print("  " + "-" * 47)
    for camber in (0.02, 0.03, 0.04, 0.05, 0.06, 0.08):
        tilts = row_tilts_deg(*NOMINAL_COVERAGE, camber=camber)
        print(f"  camber {100 * camber:>2.0f}%, t/c 13%"
              f"{tilts[0] - tilts[1]:>7.1f} deg"
              f"{camber_efficiency(tilts):>14.1f}%")

    print("\n  Daily factor against chordwise coverage")
    for lo, hi in COVERAGES:
        tilts = row_tilts_deg(lo, hi)
        print(f"    x/c {lo:.2f} to {hi:.2f}: "
              f"{camber_efficiency(tilts):.1f}%")


def main() -> None:
    print("=" * 66)
    print("Chordwise camber mismatch")
    print("=" * 66)
    print(f"array: {N_CELLS} cells as 2 rows x {N_CELLS // 2} spanwise, "
          f"{N_PANELS} panels")
    check_against_spanwise_model()
    report_geometry()
    report_elevation()
    report_grouping()
    report_sensitivity()


if __name__ == "__main__":
    main()
