"""Persistence against a fixed tilt of the array.

Separates the part of the deficit that comes from capture geometry (a
horizontal array) from the part due to the mission itself. PVGIS is fetched at each tilt and
the v1 persistence simulation is run on it.

PVGIS returns Gb(i), Gd(i) and Gr(i) already transposed to the requested plane
(pvlib: poa_direct, poa_sky_diffuse, poa_ground_diffuse). Their sum is the
plane-of-array irradiance, and no further projection is applied.

Angle 0 reproduces the baseline. The tilted rows are an optimistic bound:
  - a fixed tilt does not represent a manoeuvring aircraft whose heading
    changes through the mission;
  - ETA_CAMBER is derived for a horizontal array, and the cached tilted series
    give 0.955 at 20 deg and 0.952 at 40 deg against 0.960 at 0 deg;
  - harvest is not persistence: 40 deg gathers more than 20 deg yet leaves
    more unmet energy and more hours at the floor, because tilt shifts when
    the energy arrives.

Since the baseline PVGIS cache is not keyed by angle, this module keeps its
own.
"""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from config import params
from src.model.simulation import pvgis_daily_profiles, simulate_persistence


# Angle-keyed PVGIS retrieval, separate from the baseline cache.
def _cache_path(raddatabase: str, angle: float) -> Path:
    cache_dir = Path(params.PVGIS_CACHE_DIR)
    cache_dir.mkdir(parents=True, exist_ok=True)
    name = (
        f"pvgis_{params.LATITUDE:.4f}_{params.LONGITUDE:.4f}"
        f"_{params.PVGIS_START_YEAR}_{raddatabase}_ang{angle:g}.json"
    )
    return cache_dir / name


def _build_url(raddatabase: str, angle: float) -> str:
    query = {
        "lat": params.LATITUDE,
        "lon": params.LONGITUDE,
        "startyear": params.PVGIS_START_YEAR,
        "endyear": params.PVGIS_END_YEAR,
        "angle": angle,
        "aspect": params.PVGIS_ASPECT,
        "pvcalculation": params.PVGIS_PVCALCULATION,
        "components": params.PVGIS_COMPONENTS,
        "raddatabase": raddatabase,
        "outputformat": params.PVGIS_OUTPUTFORMAT,
    }
    return f"{params.PVGIS_ENDPOINT}?{urllib.parse.urlencode(query)}"


def _fetch_raw(raddatabase: str, angle: float) -> dict:
    """Return the parsed PVGIS response for a tilt angle, from cache if present."""
    cache = _cache_path(raddatabase, angle)
    if cache.exists():
        with cache.open("r", encoding="utf-8") as f:
            return json.load(f)

    url = _build_url(raddatabase, angle)
    with urllib.request.urlopen(url, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))

    with cache.open("w", encoding="utf-8") as f:
        json.dump(payload, f)
    return payload


def _extract_plane_global(payload: dict) -> list[float]:
    """In-plane global irradiance G(i) = Gb(i) + Gd(i) + Gr(i) [W/m^2]."""
    hourly = payload["outputs"]["hourly"]
    return [r["Gb(i)"] + r["Gd(i)"] + r["Gr(i)"] for r in hourly]


def _extract_plane_temp(payload: dict) -> list[float]:
    """Air temperature T2m [degC], independent of the angle."""
    hourly = payload["outputs"]["hourly"]
    return [r["T2m"] for r in hourly]


def _fetch_angle_payload(angle: float) -> dict:
    try:
        return _fetch_raw(params.PVGIS_RADDATABASE, angle)
    except (urllib.error.URLError, urllib.error.HTTPError):
        return _fetch_raw(params.PVGIS_RADDATABASE_FALLBACK, angle)


def fetch_plane_irradiance(angle: float) -> list[float]:
    """Hourly in-plane global irradiance [W/m^2] at a given surface tilt."""
    return _extract_plane_global(_fetch_angle_payload(angle))


def fetch_plane_temp(angle: float) -> list[float]:
    """Hourly T2m [degC], from the same payload as fetch_plane_irradiance."""
    return _extract_plane_temp(_fetch_angle_payload(angle))


def run_angle(angle: float, n_days: int) -> dict:
    """Run the v1 persistence simulation at a single tilt angle."""
    irradiance = fetch_plane_irradiance(angle)
    temp = fetch_plane_temp(angle)
    profiles = pvgis_daily_profiles(irradiance, temp, params.SIM_START_DAY, n_days)
    result = simulate_persistence(profiles)

    harvested = sum(d["generated_wh"] for d in result["per_day"])
    consumption = params.LOAD_POWER_W * params.DAY_HOURS * n_days
    return {
        "angle": angle,
        "harvested_wh": harvested,
        "consumption_wh": consumption,
        "net_wh": harvested - consumption,
        "min_margin": result["min_margin"],
        "hours_at_floor": result["hours_at_floor"],
        "unmet_wh": result["unmet_wh"],
        "persistent": result["persistent"],
    }


def print_sweep(rows: list[dict], n_days: int) -> None:
    """Print the angle sweep as a comparison table."""
    consumption = rows[0]["consumption_wh"] if rows else 0.0
    print(f"=== TILT SENSITIVITY  ({n_days}-day window, "
          f"aspect={params.PVGIS_ASPECT:g} deg, load={params.LOAD_POWER_W:g} W, "
          f"consumption={consumption:.1f} Wh) ===")
    print(f"{'angle':>6}{'harvest Wh':>13}{'net Wh':>11}{'min margin':>12}"
          f"{'floor h':>10}{'unmet Wh':>11}{'persist':>9}")
    print("-" * 72)
    for r in rows:
        print(f"{r['angle']:>6.0f}{r['harvested_wh']:>13.1f}{r['net_wh']:>+11.1f}"
              f"{r['min_margin']:>12.4f}{r['hours_at_floor']:>10.2f}"
              f"{r['unmet_wh']:>11.1f}{str(r['persistent']):>9}")
    print("-" * 72)
    print("angle 0 reproduces the committed baseline (self-check). Tilted rows "
          "are an optimistic")
    print("capture-geometry upper bound for a fixed panel, not a new baseline; "
          "a fixed tilt is not")
    print("physically representative of a maneuvering UAV and must be justified "
          "before adoption.")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Tilt-angle sensitivity sweep for v1 persistence."
    )
    ap.add_argument(
        "--angles", type=float, nargs="+", default=[0.0, 20.0, 40.0],
        help="Surface tilt angles in degrees (default: 0 20 40).",
    )
    ap.add_argument(
        "--n-days", type=int, default=params.SIM_N_DAYS,
        help="Simulation window length in days (default: params.SIM_N_DAYS).",
    )
    args = ap.parse_args()

    print(f"location: Pampilhosa ({params.LATITUDE}, {params.LONGITUDE}), "
          f"start day {params.SIM_START_DAY}, {args.n_days} days")
    rows = [run_angle(a, args.n_days) for a in args.angles]
    print_sweep(rows, args.n_days)


if __name__ == "__main__":
    main()
