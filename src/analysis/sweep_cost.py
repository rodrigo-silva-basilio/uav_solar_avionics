"""Energy cost of the periodic global sweep over the mission window.

Usage: python -m src.analysis.sweep_cost
"""
from __future__ import annotations

import glob
import os

import numpy as np

from src.analysis.camber_factor import (SIM_N_DAYS, SIM_START_DAY,
                                        load_hourly, record_utc_hour,
                                        solar_elevation)
from src.analysis.camber_tracking import (DIFFUSE, ELEVATIONS, GROUPS, TILTS,
                                          V_REF_MAX, V_REF_MIN, mix)
from src.analysis.pdu_camber import AZIMUTHS_DEG
from src.analysis.pdu_shading import pv_curve, run_po

MPPT_PERIOD_S = 10e-3       # params.h
MPPT_SWEEP_DWELL = 4        # params.h
MPPT_SWEEP_STEP_V = 1.0     # params.h
SWEEP_INTERVAL_S = 600.0    # params.h

RAMP_V = np.arange(V_REF_MAX, V_REF_MIN - 1e-9, -MPPT_SWEEP_STEP_V)
SWEEP_PERIODS = 1 + RAMP_V.size * MPPT_SWEEP_DWELL
SWEEP_S = SWEEP_PERIODS * MPPT_PERIOD_S
DUTY = SWEEP_S / SWEEP_INTERVAL_S

# Below this a relative cost is a division by noise (cf. P_ZERO_W in firmware).
P_FLOOR_W = 1.0


def sweep_cost(cell_g: np.ndarray) -> tuple[float, float, float]:
    """Deficit [J], surplus [J] and baseline power [W] for one sweep."""
    voltages, powers = pv_curve(cell_g, GROUPS, n_points=700)
    inside = (voltages >= V_REF_MIN) & (voltages <= V_REF_MAX)
    if not inside.any():
        return 0.0, 0.0, 0.0
    _, p_base = run_po(voltages[inside], powers[inside])
    if p_base <= P_FLOOR_W:
        return 0.0, 0.0, float(max(p_base, 0.0))
    p_ramp = np.interp(RAMP_V, voltages, powers)
    dt = MPPT_SWEEP_DWELL * MPPT_PERIOD_S
    deficit = float(np.clip(p_base - p_ramp, 0.0, None).sum() * dt)
    surplus = float(np.clip(p_ramp - p_base, 0.0, None).sum() * dt)
    return deficit, surplus, float(p_base)


def relative_cost(elevation: float, fraction: float) -> float:
    """Net energy given up, over what the tracker would have collected."""
    totals = np.array([sweep_cost(mix(TILTS, elevation, psi, fraction))
                       for psi in AZIMUTHS_DEG]).mean(axis=0)
    deficit, surplus, p_base = totals
    if p_base <= P_FLOOR_W:
        return 0.0
    return (deficit - surplus) / (p_base * SWEEP_S)


def build_grid() -> np.ndarray:
    return np.array([[relative_cost(e, f) for f in DIFFUSE]
                     for e in ELEVATIONS])


def lookup(grid: np.ndarray, elevation: float, fraction: float) -> float:
    per_elevation = [np.interp(fraction, DIFFUSE, grid[i])
                     for i in range(ELEVATIONS.size)]
    clamped = np.clip(elevation, ELEVATIONS[0], ELEVATIONS[-1])
    return float(np.interp(clamped, ELEVATIONS, per_elevation))


def window_cost(grid: np.ndarray, path: str) -> float:
    """Energy-weighted relative cost over the window, times the duty cycle."""
    start = SIM_START_DAY * 24
    window = load_hourly(path)[start:start + SIM_N_DAYS * 24]
    accumulated = total = 0.0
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
        accumulated += irradiance * lookup(grid, elevation, diffuse / irradiance)
        total += irradiance
    return (accumulated / total) * DUTY


def main() -> None:
    print("=" * 66)
    print("Cost of the global sweep over the mission window")
    print("=" * 66)
    print(f"\nramp {RAMP_V[0]:.0f} to {RAMP_V[-1]:.0f} V, {RAMP_V.size} points")
    print(f"duration 1 + {RAMP_V.size} x {MPPT_SWEEP_DWELL} = "
          f"{SWEEP_PERIODS} periods = {SWEEP_S:.3f} s")
    print(f"duty cycle {100 * DUTY:.3f} % of flight time")

    grid = build_grid()
    print(f"\nrelative cost over the grid: min {100 * grid.min():.1f} %, "
          f"median {100 * np.median(grid):.1f} %, max {100 * grid.max():.1f} %")

    print("\nPure beam, by elevation")
    print(f"  {'elev':>6}{'P_base':>9}{'deficit':>10}{'surplus':>10}"
          f"{'net':>9}{'of base':>9}")
    print("  " + "-" * 53)
    for elevation in (5, 10, 15, 20, 30, 45, 60, 90):
        totals = np.array([sweep_cost(mix(TILTS, elevation, psi, 0.0))
                           for psi in AZIMUTHS_DEG]).mean(axis=0)
        deficit, surplus, p_base = totals
        reference = max(p_base * SWEEP_S, 1e-9)
        print(f"  {elevation:>6}{p_base:>9.1f}{deficit:>10.2f}{surplus:>10.2f}"
              f"{deficit - surplus:>9.2f}"
              f"{100 * (deficit - surplus) / reference:>8.1f}%")

    from config import params
    from src.analysis.window_sweep import (ETA_CAMBER_BY_YEAR,
                                           _overridden, fetch_year,
                                           run_window)

    print("\nOver the window, by cached year")
    print(f"  {'year':<6}{'harvest':>10}{'relative':>11}{'cost Wh':>10}")
    print("  " + "-" * 37)
    seen = set()
    for path in sorted(glob.glob(os.path.join("data", "*.json"))):
        name = os.path.basename(path)
        year = name[22:26]
        if year in seen or "_ang2" in name or "_ang4" in name:
            continue
        seen.add(year)
        relative = window_cost(grid, path)
        ghi, temp = fetch_year(int(year))
        # Per-year ETA_CAMBER, as in window_sweep.
        with _overridden(ETA_CAMBER=ETA_CAMBER_BY_YEAR[int(year)]):
            harvest = run_window(ghi, temp, params.SIM_START_DAY,
                                 params.SIM_N_DAYS)["harvest_wh"]
        print(f"  {year:<6}{harvest:>10.0f}{100 * relative:>10.4f}%"
              f"{harvest * relative:>10.2f}")


if __name__ == "__main__":
    main()
