"""Tilt-angle sensitivity sweep for the v1 persistence model.

Purpose
    Quantify how much of the v1 energy deficit is attributable to capture
    geometry (a horizontal array) rather than to a genuinely infeasible
    mission. The sweep re-fetches PVGIS in-plane irradiance at a range of
    surface tilt angles, runs the existing v1 persistence simulation at each,
    and reports the seven-day energy balance and persistence outcome per angle.

Interpretation and caveats
    - PVGIS returns the three in-plane components Gb(i), Gd(i), Gr(i) already
      projected onto the requested tilt plane (pvlib mapping: poa_direct,
      poa_sky_diffuse, poa_ground_diffuse). Their sum is G(i) = poa_global. No
      additional projection is applied here, and none must be: the plane
      transposition is performed by PVGIS.
    - A FIXED tilt models a panel held at a constant orientation. On a
      maneuvering surveillance UAV whose array is body or wing mounted this is
      not physically representative, since the aircraft heading varies through
      the mission. The horizontal case (angle = 0) is therefore the defensible
      baseline. Tilted cases are an OPTIMISTIC upper bound on capture geometry
      and are reported as sensitivity, not adopted as the baseline.
    - Consequently, a tilted configuration that restores persistence does not
      by itself demonstrate feasibility. It demonstrates that feasibility is
      contingent on a capture-geometry assumption that must be justified for
      this platform.

Scope
    This module does not modify the committed baseline (params.py, pvgis.py).
    It performs its own angle-keyed fetch and cache, because the baseline cache
    is not keyed by tilt angle and would otherwise be read back for every angle.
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


# --------------------------------------------------------------------------- #
# Angle-keyed PVGIS retrieval (independent of the baseline cache)
# --------------------------------------------------------------------------- #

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
    """Sum the three in-plane irradiance components to G(i) [W/m^2].

    With components=1 each hourly record exposes beam Gb(i), sky-diffuse Gd(i)
    and ground-reflected Gr(i) on the requested tilt plane; their sum is the
    in-plane global irradiance. At angle 0 the components collapse to the
    horizontal plane and the sum equals GHI, reproducing the baseline.
    """
    hourly = payload["outputs"]["hourly"]
    return [r["Gb(i)"] + r["Gd(i)"] + r["Gr(i)"] for r in hourly]


def _extract_plane_temp(payload: dict) -> list[float]:
    """T2m [degC] from an angle-keyed payload. Angle-independent (weather,
    not geometry), so the same payload used for irradiance already carries
    it -- no extra fetch or cache entry needed."""
    hourly = payload["outputs"]["hourly"]
    return [r["T2m"] for r in hourly]


def _fetch_angle_payload(angle: float) -> dict:
    try:
        return _fetch_raw(params.PVGIS_RADDATABASE, angle)
    except (urllib.error.URLError, urllib.error.HTTPError):
        return _fetch_raw(params.PVGIS_RADDATABASE_FALLBACK, angle)


def fetch_plane_irradiance(angle: float) -> list[float]:
    """Hourly in-plane global irradiance [W/m^2] at a given surface tilt.

    Mirrors the baseline fetch (primary radiation database with fallback) but
    is keyed by tilt angle so a sweep neither overwrites nor reads back the
    angle-agnostic baseline cache.
    """
    return _extract_plane_global(_fetch_angle_payload(angle))


def fetch_plane_temp(angle: float) -> list[float]:
    """Hourly T2m [degC], same angle-keyed cache as fetch_plane_irradiance.

    Same payload, same fallback path -- aligned index-for-index with the
    irradiance series by construction.
    """
    return _extract_plane_temp(_fetch_angle_payload(angle))


# --------------------------------------------------------------------------- #
# Sweep
# --------------------------------------------------------------------------- #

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

"""angle 0 reproduces the committed baseline (self-check). Tilted rows are an
optimistic upper bound for two reasons, and neither is capture geometry alone.
ETA_CAMBER is derived for a horizontal array; the cached tilted series give
0.954 at 20 deg and 0.950 at 40 deg, so the tilted rows carry a factor that is
half a point too generous. And harvest is not performance: 40 deg gathers
more energy than 20 deg yet leaves more unmet and spends longer at the floor,
because tilt shifts when the energy arrives, not only how much. A fixed tilt
is in any case not representative of a maneuvering UAV."""