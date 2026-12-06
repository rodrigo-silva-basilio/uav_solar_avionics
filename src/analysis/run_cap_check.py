"""Command-line entry point for the harvest-cap check (cap_check).

Builds the same v1 run as main and compares it with a run under a ceiling on
harvested power.

Usage:
    python -m src.analysis.run_cap_check --p-cap 336
    python -m src.analysis.run_cap_check --p-cap 336 --margin-eps 0.005

--p-cap is in watts at the harvest node (array output after the MPPT). It has
no default, so that the value used is always on the command line.
"""
from __future__ import annotations

import argparse

from config import params
from src.analysis.cap_check import print_cap_check, run_cap_check
from src.model.simulation import pvgis_daily_profiles
from src.utils.pvgis import fetch_ghi_series, fetch_temp_series


def build_profiles():
    """The same v1 run as main: Pampilhosa, September, SIM_N_DAYS days."""
    ghi = fetch_ghi_series()
    temp = fetch_temp_series()
    return pvgis_daily_profiles(ghi, temp,
                                params.SIM_START_DAY, params.SIM_N_DAYS)


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Differential harvest-cap check on the v1 persistence run.")
    ap.add_argument("--p-cap", type=float, required=True,
                    help="Harvest ceiling in watts (provisional Level 1).")
    ap.add_argument("--margin-eps", type=float, default=0.005,
                    help="Tolerance on the SoC margin, as a fraction. "
                         "0.005 is half a percentage point.")
    ap.add_argument("--harvest-bite-rel", type=float, default=0.01,
                    help="Fraction of harvest curtailed before the cap counts "
                         "as engaging. 0.01 is one per cent.")
    args = ap.parse_args()

    print(f"v1 run: Pampilhosa ({params.LATITUDE}, {params.LONGITUDE}), "
          f"day {params.SIM_START_DAY}, {params.SIM_N_DAYS} days, "
          f"starting SoC = MAX_SOC")
    profiles = build_profiles()
    res = run_cap_check(profiles, p_cap=args.p_cap)
    print_cap_check(res, harvest_bite_rel=args.harvest_bite_rel,
                    margin_eps=args.margin_eps)


if __name__ == "__main__":
    main()