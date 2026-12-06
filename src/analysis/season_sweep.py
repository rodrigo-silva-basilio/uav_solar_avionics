"""Persistence as a frequency: every 7-day window from June to mid-October.

Runs every start day from index 152 to 288 in each cached year (685 windows),
with the camber factor computed for each window.

Start days are zero-based indices into the hourly series. In the leap years
2016 and 2020 the month bins match the calendar (index 152 is 1 June). In
2017 to 2019 they start one day later.

Run from the repository root:
    python -m src.analysis.season_sweep
"""
from __future__ import annotations

from collections import OrderedDict

from config import params
from src.analysis.window_sweep import _overridden, eta_camber_for, fetch_year
from src.model.simulation import pvgis_daily_profiles, simulate_persistence

YEARS = (2016, 2017, 2018, 2019, 2020)
MONTHS = OrderedDict([
    ("June", (152, 181)),
    ("July", (182, 212)),
    ("August", (213, 243)),
    ("September", (244, 273)),
    ("October 1-15", (274, 288)),
])


def sweep() -> dict[tuple[int, int], dict]:
    out = {}
    n = params.SIM_N_DAYS
    for year in YEARS:
        ghi, temp = fetch_year(year)
        for day in range(MONTHS["June"][0], MONTHS["October 1-15"][1] + 1):
            with _overridden(ETA_CAMBER=eta_camber_for(year, day, n)):
                r = simulate_persistence(
                    pvgis_daily_profiles(ghi, temp, day, n))
            out[(year, day)] = {
                "unmet_wh": r["unmet_wh"],
                "drain": r["drain"],
                "persistent": r["persistent"],
            }
    return out


def main() -> None:
    res = sweep()
    print("=" * 72)
    print("Persistent 7-day windows by start month, 45 W load, "
          "camber factor per window")
    print("=" * 72)
    header = f"  {'start month':<15}" + "".join(f"{y:>8}" for y in YEARS)
    print(header + f"{'all':>10}")
    print("  " + "-" * (len(header) + 8))
    for month, (a, b) in MONTHS.items():
        row, hit, tot = [], 0, 0
        for year in YEARS:
            ok = sum(res[(year, d)]["persistent"] for d in range(a, b + 1))
            n = b - a + 1
            row.append(f"{ok:>4}/{n:<3}")
            hit += ok
            tot += n
        print(f"  {month:<15}" + "".join(f"{x:>8}" for x in row)
              + f"{100 * hit / tot:>9.0f}%")

    print("\nWhy windows fail, by start month (all years)")
    print(f"  {'start month':<15}{'persistent':>12}{'unmet > 0':>12}"
          f"{'drain only':>12}")
    for month, (a, b) in MONTHS.items():
        p = u = dr = 0
        for year in YEARS:
            for d in range(a, b + 1):
                r = res[(year, d)]
                if r["persistent"]:
                    p += 1
                elif r["unmet_wh"] > 0.0:
                    u += 1
                else:
                    dr += 1
        print(f"  {month:<15}{p:>12}{u:>12}{dr:>12}")

    free = sorted(r["drain"] for r in res.values() if r["unmet_wh"] == 0.0)
    near = sum(1 for x in free if 0.010 < x < 0.020)
    print(f"\n{len(free)} windows with no unmet energy; {near} of them have a "
          f"drain between 0.010 and 0.020,")
    print("so about one in ten is classified by where the 0.015 threshold "
          "sits rather than by a")
    print("clear separation. The threshold is a definition, not a gap in "
          "the data.")


if __name__ == "__main__":
    main()
