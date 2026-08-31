"""Derive ETA_CAMBER from the cached PVGIS beam/diffuse split.

Chordwise camber costs power only under direct beam: diffuse irradiance is
isotropic and reaches every cell row alike, so the penalty falls away as the
diffuse fraction rises. It is also worst at low solar elevation, which is
exactly when the diffuse fraction is highest. A single averaged diffuse
fraction would therefore misstate it in both directions, so this walks the
window hour by hour.

The lookup table below is the output of pdu_camber.py evaluated on a grid of
solar elevation and diffuse fraction, averaged over heading. It is embedded
rather than recomputed, and the original reason given -- that it takes minutes
to produce -- was wrong: the same grid rebuilds in about five seconds. The
producer is not in the repository, so the table cannot be regenerated as it
stands; camber_tracking.py reconstructs a generator that reproduces this
pure-beam column to 5e-4, and asserts that on every run. Interior columns of
that reconstruction sit up to 0.0023 low, always in the same direction, so it
is not used to rewrite ETA_CAMBER.

Run from the repository root:
    python src/analysis/camber_factor.py
"""
from __future__ import annotations

import glob
import json
import math
import os

import numpy as np

# Mission location and window. Kept local rather than imported so this runs
# standalone; check them against config/params.py if either ever moves.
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


def window_factor(hourly: list[dict]) -> tuple[float, float, int]:
    """Energy-weighted eta_camber over the simulation window.

    Returns (eta_camber, mean diffuse fraction, hours of usable sun). Slices
    by index rather than by date so it matches SIM_START_DAY exactly.
    """
    start = SIM_START_DAY * 24
    window = hourly[start:start + SIM_N_DAYS * 24]
    if len(window) < SIM_N_DAYS * 24:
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
        utc_hour = hour_index % 24 + 0.5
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
    print(f"\n  ETA_CAMBER: float = {chosen:.3f}   # {label}")


if __name__ == "__main__":
    main()
