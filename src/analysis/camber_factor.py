"""Derive ETA_CAMBER from the cached PVGIS beam/diffuse split.

Chordwise camber costs power only under direct beam: diffuse light is close
to isotropic and reaches every cell row alike. The penalty is also worst at
low sun, when the diffuse fraction is highest, and an averaged diffuse
fraction would misstate it. This script walks the window hour by hour.

TABLE_ETA is pdu_camber evaluated on a grid of solar elevation and diffuse
fraction, averaged over heading. The script that produced it is not in the
repository. camber_tracking rebuilds the grid and checks that it reproduces
the pure-beam column to 5e-4 on every run. Its interior columns come out up
to 0.0023 low, hence it is not used to overwrite the table.

Run from the repository root:
    python -m src.analysis.camber_factor
"""
from __future__ import annotations

import glob
import json
import math
import os

import numpy as np

# Mission location and window. Duplicated from config/params.py so that this
# runs standalone. Keep the two in step.
LATITUDE = 40.05
LONGITUDE = -7.95
SIM_START_DAY = 258
SIM_N_DAYS = 7
BASELINE_YEAR = 2020

# eta_camber(solar elevation [deg], diffuse fraction), from pdu_camber.py
# for 84 cells in 2 rows covering x/c 0.07 to 0.93 of a 5 % camber section.
TABLE_ELEVATION = [5, 10, 15, 20, 25, 30, 35, 40, 45,
                   50, 55, 60, 65, 70, 75, 80, 85, 90]
TABLE_DIFFUSE = [0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0]
TABLE_ETA = [
    [0.436, 0.476, 0.535, 0.622, 0.752, 0.887, 0.945, 0.984, 1.000],
    [0.504, 0.552, 0.620, 0.692, 0.758, 0.843, 0.915, 0.973, 1.000],
    [0.637, 0.674, 0.713, 0.775, 0.839, 0.896, 0.945, 0.983, 1.000],
    [0.714, 0.760, 0.809, 0.855, 0.896, 0.933, 0.965, 0.990, 1.000],
    [0.793, 0.830, 0.865, 0.897, 0.927, 0.954, 0.976, 0.993, 1.000],
    [0.846, 0.874, 0.900, 0.924, 0.946, 0.966, 0.983, 0.995, 1.000],
    [0.881, 0.903, 0.923, 0.942, 0.959, 0.975, 0.987, 0.996, 1.000],
    [0.907, 0.924, 0.940, 0.955, 0.968, 0.980, 0.990, 0.997, 1.000],
    [0.926, 0.940, 0.953, 0.964, 0.975, 0.984, 0.992, 0.997, 1.000],
    [0.941, 0.952, 0.962, 0.972, 0.980, 0.987, 0.993, 0.998, 1.000],
    [0.953, 0.962, 0.970, 0.977, 0.984, 0.990, 0.994, 0.998, 1.000],
    [0.963, 0.970, 0.976, 0.982, 0.987, 0.991, 0.995, 0.998, 1.000],
    [0.971, 0.976, 0.981, 0.985, 0.989, 0.993, 0.996, 0.998, 1.000],
    [0.977, 0.981, 0.984, 0.988, 0.991, 0.994, 0.996, 0.998, 1.000],
    [0.981, 0.984, 0.987, 0.990, 0.992, 0.995, 0.997, 0.998, 1.000],
    [0.985, 0.987, 0.989, 0.991, 0.993, 0.995, 0.997, 0.998, 1.000],
    [0.987, 0.989, 0.990, 0.992, 0.994, 0.995, 0.997, 0.998, 1.000],
    [0.987, 0.989, 0.991, 0.992, 0.994, 0.995, 0.997, 0.998, 1.000],
]


def solar_elevation(day_of_year: int, utc_hour: float) -> float:
    """Solar elevation [deg], NOAA approximation. Longitude positive east."""
    gamma = 2 * math.pi / 365.0 * (day_of_year - 1 + (utc_hour - 12) / 24.0)
    eq_time = 229.18 * (0.000075
                        + 0.001868 * math.cos(gamma)
                        - 0.032077 * math.sin(gamma)
                        - 0.014615 * math.cos(2 * gamma)
                        - 0.040849 * math.sin(2 * gamma))
    decl = (0.006918
            - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
            - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
            - 0.002697 * math.cos(3 * gamma) + 0.001480 * math.sin(3 * gamma))

    true_solar_min = utc_hour * 60 + eq_time + 4 * LONGITUDE
    hour_angle = math.radians(true_solar_min / 4.0 - 180.0)
    lat = math.radians(LATITUDE)
    cos_zenith = (math.sin(lat) * math.sin(decl)
                  + math.cos(lat) * math.cos(decl) * math.cos(hour_angle))
    return math.degrees(math.asin(max(-1.0, min(1.0, cos_zenith))))


def record_utc_hour(record: dict, hour_index: int) -> float:
    """UTC hour of a PVGIS hourly record, from its own timestamp.

    SARAH values are instantaneous irradiance at the minute stamped on the
    record, here minute 10 of each hour (PVGIS user manual, section 9.3). At the stamped minute the NOAA elevation agrees with the
    H_sun field PVGIS returns to about 0.2 deg. Mid-hour is the fallback.
    """
    stamp = str(record.get("time", ""))
    if len(stamp) >= 13 and stamp[8] == ":":
        return int(stamp[9:11]) + int(stamp[11:13]) / 60.0
    return hour_index % 24 + 0.5


def eta_camber(elevation_deg: float, diffuse_fraction: float) -> float:
    """Bilinear interpolation of the lookup table."""
    if elevation_deg <= 0:
        return 1.0
    elev = np.clip(elevation_deg, TABLE_ELEVATION[0], TABLE_ELEVATION[-1])
    frac = np.clip(diffuse_fraction, 0.0, 1.0)

    per_elevation = [np.interp(frac, TABLE_DIFFUSE, row) for row in TABLE_ETA]
    return float(np.interp(elev, TABLE_ELEVATION, per_elevation))


def load_hourly(path: str) -> list[dict]:
    """Pull the hourly records out of a cached PVGIS seriescalc response."""
    with open(path) as handle:
        blob = json.load(handle)
    if isinstance(blob, list):
        return blob
    for keys in (("outputs", "hourly"), ("hourly",)):
        node = blob
        for key in keys:
            node = node.get(key) if isinstance(node, dict) else None
            if node is None:
                break
        if isinstance(node, list):
            return node
    raise ValueError(f"{path}: no hourly records found")


def window_factor(hourly: list[dict], start_day: int | None = None,
                  n_days: int | None = None) -> tuple[float, float, int]:
    """Energy-weighted eta_camber over a window, the mission one by default.

    Returns (eta_camber, diffuse fraction, sunlit hours). Both averages are
    weighted by the hourly irradiance. start_day is a zero-based index into
    the hourly series, as in the simulation.
    """
    start_day = SIM_START_DAY if start_day is None else start_day
    n_days = SIM_N_DAYS if n_days is None else n_days
    start = start_day * 24
    window = hourly[start:start + n_days * 24]
    if len(window) < n_days * 24:
        raise ValueError("cache is shorter than the simulation window")

    weighted_eta = weighted_diffuse = total = 0.0
    sunlit = 0
    for offset, record in enumerate(window):
        beam = float(record.get("Gb(i)", 0.0))
        diffuse = float(record.get("Gd(i)", 0.0))
        reflected = float(record.get("Gr(i)", 0.0))
        total_irradiance = beam + diffuse + reflected
        if total_irradiance <= 1.0:
            continue

        hour_index = start + offset
        day_of_year = hour_index // 24 + 1
        utc_hour = record_utc_hour(record, hour_index)
        elevation = solar_elevation(day_of_year, utc_hour)
        if elevation <= 0:
            continue

        fraction = diffuse / total_irradiance
        weighted_eta += total_irradiance * eta_camber(elevation, fraction)
        weighted_diffuse += total_irradiance * fraction
        total += total_irradiance
        sunlit += 1

    return weighted_eta / total, weighted_diffuse / total, sunlit


def main() -> None:
    paths = sorted(glob.glob(os.path.join("data", "*.json")))
    if not paths:
        raise SystemExit("no cached PVGIS files found under data/")

    print("Chordwise camber factor from the cached PVGIS beam/diffuse split")
    print(f"window: day {SIM_START_DAY} for {SIM_N_DAYS} days, "
          f"{LATITUDE:.2f} N {LONGITUDE:.2f} E\n")
    print(f"  {'file':<34}{'diffuse':>10}{'sunlit h':>10}{'ETA_CAMBER':>13}")
    print("  " + "-" * 67)

    results = {}
    for path in paths:
        try:
            eta, diffuse, sunlit = window_factor(load_hourly(path))
        except (ValueError, KeyError) as exc:
            print(f"  {os.path.basename(path):<34}skipped: {exc}")
            continue
        results[path] = eta
        print(f"  {os.path.basename(path):<34}{100 * diffuse:>9.1f}%"
              f"{sunlit:>10}{eta:>13.4f}")

    if not results:
        raise SystemExit("no usable cached files")

    values = list(results.values())
    print(f"\n  spread across cached years: "
          f"{min(values):.4f} to {max(values):.4f}")

    baseline = [p for p in results if str(BASELINE_YEAR) in p]
    chosen = results[baseline[0]] if baseline else float(np.mean(values))
    label = f"baseline {BASELINE_YEAR}" if baseline else "mean of cached years"
    print(f"\n  ETA_CAMBER: float = {chosen:.4f}   # {label}")


if __name__ == "__main__":
    main()
