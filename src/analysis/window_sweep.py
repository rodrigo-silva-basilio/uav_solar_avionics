"""Mission-window and inter-annual sweep of the persistence verdict.

Why this exists
    The committed baseline is a single 7-day window (day 258) of a single
    year (2020). Within that window the verdict is decided by three overcast
    days in the middle, so it rests on one sample of one realisation. This
    module asks whether that sample is representative, along two axes that
    the one-at-a-time sensitivity sweep cannot reach.

    Start day is a decision: choosing when to fly. Year is not, it is the
    weather one happens to get, so its spread is the closest thing available
    to a confidence interval on the verdict.

Caveat on day indexing
    Day index is a zero-based offset into the hourly series, so in a leap
    year a given index lands one calendar day earlier than in a common year.
    Over a fire season the drift is immaterial; it is recorded here so the
    numbers are not read as exact calendar dates.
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


# eta_camber tracks the diffuse fraction, which is most of what separates a
# clear year from a cloudy one: 26 per cent diffuse in 2016 against 56 in 2020.
# Diffuse light is isotropic and reaches every cell row alike, so it carries no
# chordwise penalty. Holding the factor at the baseline year would understate
# the loss in exactly the years that clear the load floor. From camber_factor.
ETA_CAMBER_BY_YEAR = {
    2016: 0.9262,
    2017: 0.9312,
    2018: 0.9276,
    2019: 0.9605,
    2020: 0.9584,
}


def fetch_year(year: int) -> tuple[list[float], list[float]]:
    """Hourly GHI and air temperature for one calendar year.

    The on-disk cache is keyed by year, so each year is fetched once and
    reused. Overriding the parameters is what selects the cache entry.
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
    """Why a window fails. The two conditions detect different failures:
    unmet energy is a property of the window-year pair; drain is a property
    of where the seven-day slice happens to start."""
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
    day_rows = [(f"day {d}", run_window(ghi, temp, d, n)) for d in args.days]
    # One year only, so season and weather are not separated here. The drop
    # from 63.8 W at day 243 to 36.7 at day 258 is far steeper than the
    # fortnight of declination can explain: most of it is the weather that
    # particular week. Read this table as a decision aid, not as a seasonal
    # curve; the year table below is what carries the spread.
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
            ETA_CAMBER=ETA_CAMBER_BY_YEAR.get(year, params.ETA_CAMBER)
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
