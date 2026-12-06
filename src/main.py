"""Entry point for the solar-UAV energy model.

Run from the repository root: python -m src.main
"""
from __future__ import annotations

from config import params
from src.model.panel import clear_sky_power
from src.model.simulation import (
    pvgis_daily_profiles,
    simulate_day,
    simulate_persistence,
)
from src.utils.plotting import plot_day, plot_persistence
from src.utils.pvgis import fetch_ghi_series, fetch_temp_series


def _fmt_shortfall(unmet_wh: float) -> str:
    charges = unmet_wh / params.BATTERY_CAPACITY_WH
    return f"{unmet_wh:8.1f} Wh   (= {charges:.2f} full charges)"


def _print_day(label: str, result: dict) -> None:
    s = result["summary"]
    print(f"\n=== {label} ===")
    print(f"Daily generation : {s['generated_wh']:8.1f} Wh")
    print(f"Daily balance    : {s['balance_wh']:+8.1f} Wh")
    print(f"Minimum SoC      : {s['min_soc'] * 100:6.1f} %   "
          f"(floor = {params.MIN_SOC * 100:.0f}%)")
    print(f"Hours at floor   : {s['hours_at_floor']:8.1f} h")
    print(f"Energy shortfall : {_fmt_shortfall(s['unmet_wh'])}")
    print(f"Persistent (1d)  : {s['day_persistent']}")


def _print_persistence(label: str, result: dict) -> None:
    print(f"\n=== {label} ===")
    print(f"Days simulated   : {len(result['per_day'])}")
    print(f"Start SoC        : {result['initial_soc'] * 100:6.1f} %")
    print(f"End SoC          : {result['final_soc'] * 100:6.1f} %")
    print(f"Min SoC margin   : {result['min_margin'] * 100:+6.1f} pp above floor")
    print(f"Hours at floor   : {result['hours_at_floor']:8.1f} h")
    print(f"Energy shortfall : {_fmt_shortfall(result['unmet_wh'])}")
    print(f"Floor hit        : {result['floor_hit']}")
    print(f"Persistent       : {result['persistent']}")


def main() -> None:
    # v0: one clear-sky day, half-sine generation.
    v0_result = simulate_day(clear_sky_power)
    _print_day("v0 clear-sky (half-sine)", v0_result)
    plot_day(v0_result, save_path="v0_clear_sky.png")

    # v1: several days on PVGIS hourly irradiance, mission window.
    ghi = fetch_ghi_series()
    temp = fetch_temp_series()
    profiles = pvgis_daily_profiles(ghi, temp, params.SIM_START_DAY,
                                    params.SIM_N_DAYS)
    v1_result = simulate_persistence(profiles)
    _print_persistence("v1 PVGIS (mid-September)", v1_result)
    plot_persistence(v1_result, save_path="v1_persistence.png")


if __name__ == "__main__":
    main()
