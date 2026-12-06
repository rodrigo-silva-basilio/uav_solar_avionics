"""Sweep the persistence verdict over start day and over year.

The baseline is one 7-day window (day 258) of one year (2020), and its verdict
is decided by three overcast days. Start day is a choice of when to fly. Year
is the weather, and the year-to-year spread is the nearest thing available to
a confidence interval on the verdict.

Day indices are zero-based offsets into the hourly series. In a leap year a
given index falls one calendar day earlier than in a common year.
"""

from __future__ import annotations

import argparse
import statistics
from contextlib import contextmanager

from config import params
from src.model.simulation import pvgis_daily_profiles, simulate_persistence
from src.utils.pvgis import fetch_ghi_series, fetch_temp_series


@contextmanager
def _overridden(**overrides):
    """Temporarily replace module-level parameters, then restore them."""
    previous = {k: getattr(params, k) for k in overrides}
    try:
        for key, value in overrides.items():
            setattr(params, key, value)
        yield
    finally:
        for key, value in previous.items():
            setattr(params, key, value)


# ETA_CAMBER at the mission window, per year, from camber_factor. It follows
# the diffuse fraction (26 % in 2016, 56 % in 2020), and the 2020 value would
# understate the loss in the clear years.
ETA_CAMBER_BY_YEAR = {
    2016: 0.9291,
    2017: 0.9345,
    2018: 0.9295,
    2019: 0.9594,
    2020: 0.9601,
}


# Camber factor at the two ends of the section uncertainty (2 % and 8 %
# camber, x/c 0.07 to 0.93), each under that year's beam/diffuse split. From
# the camber_tracking generator, whose 5 % case reproduces ETA_CAMBER_BY_YEAR
# to 1e-4. Kept per year so that the weather is not counted twice.
ETA_CAMBER_SECTION_2PCT = {
    2016: 0.9584, 2017: 0.9620, 2018: 0.9588, 2019: 0.9769, 2020: 0.9771,
}
ETA_CAMBER_SECTION_8PCT = {
    2016: 0.8982, 2017: 0.9053, 2018: 0.8986, 2019: 0.9407, 2020: 0.9419,
}


def eta_camber_for(year: int, start_day: int, n_days: int) -> float:
    """Chordwise camber factor for one window of one year.

    Since sun elevation and diffuse fraction move with the season, the
    factor depends on the start day too. ETA_CAMBER_BY_YEAR is this at day 258.
    """
    import os
    from src.analysis import camber_factor
    path = os.path.join(
        "data", f"pvgis_{params.LATITUDE:.4f}_{params.LONGITUDE:.4f}_{year}"
        f"_{params.PVGIS_RADDATABASE}.json")
    eta, _, _ = camber_factor.window_factor(
        camber_factor.load_hourly(path), start_day, n_days)
    return eta


def fetch_year(year: int) -> tuple[list[float], list[float]]:
    """Hourly GHI and air temperature for one calendar year.

    The PVGIS cache is keyed by year. Overriding the parameters selects it.
    """
    with _overridden(PVGIS_START_YEAR=year, PVGIS_END_YEAR=year):
        return fetch_ghi_series(), fetch_temp_series()


def run_window(ghi, temp, start_day: int, n_days: int) -> dict:
    """Persistence outcome for one window."""
    profiles = pvgis_daily_profiles(ghi, temp, start_day, n_days)
    result = simulate_persistence(profiles)
    harvest = sum(d["generated_wh"] for d in result["per_day"])
    return {
        "harvest_wh": harvest,
        "sustainable_w": harvest / (params.DAY_HOURS * n_days),
        "unmet_wh": result["unmet_wh"],
        "hours_at_floor": result["hours_at_floor"],
        "persistent": result["persistent"],
        "unmet_positive": result["unmet_wh_positive"],
        "drain_exceeded": result["drain_exceeded"],
    }


def _cause(r: dict) -> str:
    """Why a window fails: an energy deficit, or only a net SoC drain."""
    if r["persistent"]:
        return "-"
    if r["unmet_positive"]:
        return "deficit"
    if r["drain_exceeded"]:
        return "trend"
    return "?"


def _print_table(title: str, rows: list[tuple[str, dict]]) -> None:
    print(f"\n{title}")
    print(f"{'case':<12}{'harvest Wh':>12}{'sust W':>9}"
          f"{'unmet Wh':>11}{'floor h':>10}{'persist':>9}"
          f"{'cause':>10}")
    print("-" * 73)
    for label, r in rows:
        print(f"{label:<12}{r['harvest_wh']:>12.0f}{r['sustainable_w']:>9.2f}"
              f"{r['unmet_wh']:>11.0f}{r['hours_at_floor']:>10.1f}"
              f"{str(r['persistent']):>9}{_cause(r):>10}")


def _spread(rows: list[tuple[str, dict]], key: str) -> None:
    values = [r[key] for _, r in rows]
    print(f"  {key}: min {min(values):.0f}, median "
          f"{statistics.median(values):.0f}, max {max(values):.0f}, "
          f"spread {max(values) - min(values):.0f}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Window and year sweep.")
    ap.add_argument("--days", type=int, nargs="+",
                    default=[181, 196, 212, 227, 243, 258, 273, 288],
                    help="Zero-based start-day indices (default: Jul-Oct).")
    ap.add_argument("--years", type=int, nargs="+",
                    default=[2016, 2017, 2018, 2019, 2020],
                    help="Calendar years to compare at the baseline day.")
    ap.add_argument("--n-days", type=int, default=params.SIM_N_DAYS)
    args = ap.parse_args()

    n = args.n_days
    print("=" * 63)
    print(f"Window and inter-annual sweep, {n}-day windows, "
          f"load {params.LOAD_POWER_W:.0f} W")
    print("=" * 63)

    ghi, temp = fetch_year(params.PVGIS_START_YEAR)
    day_rows = []
    for d in args.days:
        with _overridden(ETA_CAMBER=eta_camber_for(
                params.PVGIS_START_YEAR, d, n)):
            day_rows.append((f"day {d}", run_window(ghi, temp, d, n)))
    # With one year only, season and weather are mixed. The drop from 62.2 W
    # at day 243 to 36.8 W at day 258 is mostly that week's weather and only
    # partly the fortnight of declination.
    _print_table(f"START DAY (a decision), year {params.PVGIS_START_YEAR} "
                 f"only -- season and weather not separated",
                 day_rows)
    print("\nspread across start days:")
    _spread(day_rows, "unmet_wh")
    _spread(day_rows, "sustainable_w")

    year_rows = []
    for year in args.years:
        try:
            g, t = fetch_year(year)
        except Exception as exc:
            print(f"  ({year} unavailable: {exc})")
            continue
        with _overridden(
            ETA_CAMBER=eta_camber_for(year, params.SIM_START_DAY, n)
        ):
            year_rows.append(
                (str(year), run_window(g, t, params.SIM_START_DAY, n)))

    if year_rows:
        _print_table(f"YEAR (the weather one gets), day {params.SIM_START_DAY}",
                     year_rows)
        print("\nspread across years:")
        _spread(year_rows, "unmet_wh")
        _spread(year_rows, "sustainable_w")
        print("\nThe year spread is the closest thing this study has to a\n"
              "confidence interval on the verdict: same aircraft, same window,\n"
              "different weather. A baseline drawn from one year carries that\n"
              "spread whether or not it is reported.")


if __name__ == "__main__":
    main()
