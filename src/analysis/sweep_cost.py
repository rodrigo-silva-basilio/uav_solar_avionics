"""What the global sweep costs, in watt-hours over the mission window.

Why the existing figure needed replacing
    guia_hitl_v7 gives the sweep about 5 Wh, from its 0.22 per cent duty
    cycle. Two things are wrong with reaching it that way. The duty cycle is
    a fraction of time and harvest is not uniform in time; and the sweep
    does not stop delivering while it runs, so the cost is the area between
    the ramp and the point the tracker held, not the whole of it. The two
    errors pull in opposite directions and do not cancel: the measured cost
    is 4.1 to 6.6 Wh, above the estimate in the clear years and below it in
    the cloudy ones.

What the baseline is, and why
    The P&O settle point, held for the duration of the sweep. Not the global
    peak: the sweep's benefit is measured in camber_tracking and in the HITL
    shading cases, and crediting it here as well would count the same energy
    twice. Where the ramp passes a taller hill than the tracker was on, that
    surplus is subtracted rather than ignored, because it is real energy
    collected during the sweep.

Duration, derived rather than copied
    mppt_step spends one period arming, then MPPT_SWEEP_DWELL periods at
    each of the 33 points from V_REF_MAX_V down to V_REF_MIN_V, sampling
    only the last of each. That is 1 + 33 x 4 = 133 periods, 1.33 s. The
    guides say 1.32 s, having counted the points and not the arming period.

Where the cost sits
    About 31 per cent of what the tracker would have collected, median over
    the grid, and remarkably flat: 30.7 per cent at the zenith against 37
    to 38 per cent at 15 to 20 degrees. The P-V curve is flat near its top,
    so the ramp is already close to the maximum for its first third and
    only loses badly in the low-voltage tail.

An asymmetry worth stating
    What the sweep recovers on this axis is camber_tracking's tracking-loss
    column alone, not its total. The unreachable term is not recovered by
    sweeping: the ramp stops at V_REF_MIN_V like everything else, so a peak
    below the clamp is as invisible to a sweep as to a P&O. Against that
    column the sweep is net negative in three of five years:

        2016  costs 6.6, recovers 18.5, net +11.9 Wh
        2017  costs 6.6, recovers  9.6, net  +3.0 Wh
        2018  costs 6.3, recovers 18.7, net +12.4 Wh
        2019  costs 4.2, recovers  1.5, net  -2.7 Wh
        2020  costs 4.1, recovers  1.9, net  -2.2 Wh

    This is not an argument against the sweep, and the reason has to be
    stated rather than assumed: the sweep exists mainly for spanwise
    mismatch during manoeuvre, whose frequency of occurrence needs a roll
    distribution this column does not own and which nothing here measures.
    Within the chordwise axis alone the ledger is as above, and a reader
    who found that unaided would be entitled to the conclusion it appears
    to support.

Guards
    Cells where the array delivers essentially nothing are excluded rather
    than divided through: at low sun with a clear sky every group can sit in
    bypass, the open-circuit voltage of the string goes to -1.2 V, which is
    three bypass drops and correct, and a relative cost against that
    baseline is meaningless. The ramp starts at 62 V, above open circuit at
    every condition here, and pv_curve has no samples there; np.interp
    clamps to its last point, which is the open-circuit end and carries
    0.01 W. Over the eleven worst-case points that is 0.02 J against a
    deficit of 4 to 114 J, so the clamp is left in place and measured.

Run from the repository root:
    python3 -m src.analysis.sweep_cost
"""
from __future__ import annotations

import glob
import os

import numpy as np

from src.analysis.camber_factor import (SIM_N_DAYS, SIM_START_DAY,
                                        load_hourly, solar_elevation)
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

# Below this the string is delivering nothing worth tracking and a relative
# cost is a division by noise. Same spirit as P_ZERO_W in the firmware.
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
        elevation = solar_elevation(index // 24 + 1, index % 24 + 0.5)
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
        # Per-year ETA_CAMBER, as window_sweep does. See camber_tracking.
        with _overridden(ETA_CAMBER=ETA_CAMBER_BY_YEAR[int(year)]):
            harvest = run_window(ghi, temp, params.SIM_START_DAY,
                                 params.SIM_N_DAYS)["harvest_wh"]
        print(f"  {year:<6}{harvest:>10.0f}{100 * relative:>10.4f}%"
              f"{harvest * relative:>10.2f}")


if __name__ == "__main__":
    main()
