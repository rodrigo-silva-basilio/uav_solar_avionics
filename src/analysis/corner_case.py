"""Corners of the uncertainty bands (report, limitation L9).

Part 1: all six axes at their favourable edge for the two failing years that
come closest (2018, 2019). Part 2: each axis alone, then all six, at the
unfavourable edge for the two persisting years (2016, 2017). The camber edge
is per year (window_sweep.ETA_CAMBER_SECTION_*), since only the section is
uncertain and the diffuse split belongs to the year.

Run from the repository root:
    python -m src.analysis.corner_case
"""
from config import params
from src.model.simulation import pvgis_daily_profiles
from src.analysis.sensitivity import run_case
from src.analysis.window_sweep import (ETA_CAMBER_BY_YEAR,
                                       ETA_CAMBER_SECTION_2PCT,
                                       ETA_CAMBER_SECTION_8PCT, fetch_year)

FAVOURABLE = {
    "ETA_MISMATCH_WIRING": 0.99,
    "NOCT_C": 40.0,              # the one inverted axis: low is favourable
    "ETA_TRACKING": 0.99,
    "ETA_CONVERSION": 0.98,
    "BATTERY_CAPACITY_AH": 42.2,
}
UNFAVOURABLE = {
    "ETA_MISMATCH_WIRING": 0.94,
    "NOCT_C": 55.0,
    "ETA_TRACKING": 0.96,
    "ETA_CONVERSION": 0.95,
    "BATTERY_CAPACITY_AH": 34.6,
}


def profiles_for(year):
    ghi, temp = fetch_year(year)
    return pvgis_daily_profiles(ghi, temp, params.SIM_START_DAY,
                                params.SIM_N_DAYS)


print("1. All six axes favourable")
for year in (2018, 2019):
    prof = profiles_for(year)
    base = run_case(prof, ETA_CAMBER=ETA_CAMBER_BY_YEAR[year])
    res = run_case(prof, ETA_CAMBER=ETA_CAMBER_SECTION_2PCT[year],
                   **FAVOURABLE)
    print(f"  {year}: unmet {base['unmet_wh']:.0f} -> {res['unmet_wh']:.0f} Wh"
          f"  persistent={res['persistent']}")

print("\n2. Unfavourable edges, one axis at a time and all together")
for year in (2016, 2017):
    prof = profiles_for(year)
    axes = dict(UNFAVOURABLE, ETA_CAMBER=ETA_CAMBER_SECTION_8PCT[year])
    for key, value in axes.items():
        kw = {"ETA_CAMBER": ETA_CAMBER_BY_YEAR[year]}
        kw[key] = value
        r = run_case(prof, **kw)
        print(f"  {year} {key:<20}{value:>7}  unmet {r['unmet_wh']:6.1f} Wh"
              f"  drain {r['drain']:+.4f}  persistent={r['persistent']}")
    r = run_case(prof, **axes)
    print(f"  {year} {'all six':<20}{'':>7}  unmet {r['unmet_wh']:6.1f} Wh"
          f"  drain {r['drain']:+.4f}  persistent={r['persistent']}")
