"""More battery against the mass it costs, in one simulation.

Filling the 0.57 kg structural margin with cells adds 143 Wh of capacity but
raises cruise power by 5.67 W (P ~ W^1.5), or 952 Wh over seven days. The two
are not directly comparable. Capacity carries the aircraft through the night,
and if the night crossing is what binds, 143 Wh could be worth more. Running
both changes together settles it.
"""
from __future__ import annotations

from config import params
from src.model.simulation import pvgis_daily_profiles, simulate_persistence
from src.analysis.window_sweep import fetch_year


MASS_KG = 6.93          # current all-up mass
MASS_MAX_KG = 7.5       # maximum take-off mass
PACK_WH_PER_KG = 251.0  # NCR18650B pack level, from the mass budget
EXPONENT = 1.5          # P proportional to W^1.5, cruise


def load_for_mass(mass_kg: float) -> float:
    """Cruise power at a given mass, scaled from the reference point."""
    return params.LOAD_POWER_W * (mass_kg / MASS_KG) ** EXPONENT


def run(extra_kg: float, ghi, temp, day: int, n_days: int) -> dict:
    """One run with the battery and the load both moved together."""
    cap_ah = params.BATTERY_CAPACITY_AH
    load_w = params.LOAD_POWER_W
    try:
        extra_wh = extra_kg * PACK_WH_PER_KG
        params.BATTERY_CAPACITY_AH = cap_ah + extra_wh / params.BATTERY_NOMINAL_V
        params.BATTERY_CAPACITY_WH = (params.BATTERY_CAPACITY_AH
                                      * params.BATTERY_NOMINAL_V)
        params.LOAD_POWER_W = load_for_mass(MASS_KG + extra_kg)
        profiles = pvgis_daily_profiles(ghi, temp, day, n_days)
        return simulate_persistence(profiles)
    finally:
        params.BATTERY_CAPACITY_AH = cap_ah
        params.BATTERY_CAPACITY_WH = cap_ah * params.BATTERY_NOMINAL_V
        params.LOAD_POWER_W = load_w


def main() -> None:
    day = params.SIM_START_DAY
    year = params.PVGIS_START_YEAR
    n_days = params.SIM_N_DAYS
    ghi, temp = fetch_year(year)
    print(f"day {day}, {year}, {n_days} days   "
          f"mass {MASS_KG} kg, max {MASS_MAX_KG} kg\n")
    print(f"{'extra':>7}{'mass':>8}{'load':>8}{'pack':>9}"
          f"{'harvest':>10}{'unmet':>9}{'floor h':>9}{'persist':>9}")
    print("-" * 70)
    base_wh = params.BATTERY_CAPACITY_WH
    for extra in (0.0, 0.2, 0.4, 0.57):
        r = run(extra, ghi, temp, day, n_days)
        harvest = sum(d["generated_wh"] for d in r["per_day"])
        print(f"{extra:>6.2f}k{MASS_KG + extra:>7.2f}"
              f"{load_for_mass(MASS_KG + extra):>8.1f}"
              f"{base_wh + extra * PACK_WH_PER_KG:>8.0f}W"
              f"{harvest:>10.0f}"
              f"{r['unmet_wh']:>9.0f}"
              f"{r['hours_at_floor']:>9.1f}"
              f"{str(r['persistent']):>9}")


if __name__ == "__main__":
    main()
