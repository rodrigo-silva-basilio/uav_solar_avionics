"""PVGIS hourly irradiance retrieval for the v1 generation model.

Fetches global horizontal irradiance (GHI) time series from the PVGIS 5.3
seriescalc endpoint, caches the raw response on disk, and exposes an hourly
irradiance profile for the energy simulation. Plane-of-array equals GHI here
because the array is modelled horizontal (PVGIS_ANGLE = 0).
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from config import params


def _cache_path(raddatabase: str) -> Path:
    cache_dir = Path(params.PVGIS_CACHE_DIR)
    cache_dir.mkdir(parents=True, exist_ok=True)
    name = (
        f"pvgis_{params.LATITUDE:.4f}_{params.LONGITUDE:.4f}"
        f"_{params.PVGIS_START_YEAR}_{raddatabase}.json"
    )
    return cache_dir / name


def _build_url(raddatabase: str) -> str:
    query = {
        "lat": params.LATITUDE,
        "lon": params.LONGITUDE,
        "startyear": params.PVGIS_START_YEAR,
        "endyear": params.PVGIS_END_YEAR,
        "angle": params.PVGIS_ANGLE,
        "aspect": params.PVGIS_ASPECT,
        "pvcalculation": params.PVGIS_PVCALCULATION,
        "components": params.PVGIS_COMPONENTS,
        "raddatabase": raddatabase,
        "outputformat": params.PVGIS_OUTPUTFORMAT,
    }
    return f"{params.PVGIS_ENDPOINT}?{urllib.parse.urlencode(query)}"


def _fetch_raw(raddatabase: str) -> dict:
    """Return the parsed PVGIS response, from cache if present else network."""
    cache = _cache_path(raddatabase)
    if cache.exists():
        with cache.open("r", encoding="utf-8") as f:
            return json.load(f)

    url = _build_url(raddatabase)
    with urllib.request.urlopen(url, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))

    with cache.open("w", encoding="utf-8") as f:
        json.dump(payload, f)
    return payload


def _extract_ghi(payload: dict) -> list[float]:
    """Pull the global irradiance series (W/m^2) from a PVGIS payload.

    With components=1 the hourly record exposes beam (Gb), diffuse (Gd) and
    reflected (Gr) on the horizontal plane; their sum is GHI.
    """
    hourly = payload["outputs"]["hourly"]
    ghi: list[float] = []
    for record in hourly:
        ghi.append(record["Gb(i)"] + record["Gd(i)"] + record["Gr(i)"])
    return ghi


def _extract_temp(payload: dict) -> list[float]:
    """Pull the 2m air temperature series (degC) from a PVGIS payload."""
    hourly = payload["outputs"]["hourly"]
    return [record["T2m"] for record in hourly]


def _fetch_payload() -> dict:
    """Return the cached/fetched PVGIS payload, primary db with fallback."""
    try:
        return _fetch_raw(params.PVGIS_RADDATABASE)
    except (urllib.error.URLError, urllib.error.HTTPError):
        return _fetch_raw(params.PVGIS_RADDATABASE_FALLBACK)


def fetch_ghi_series() -> list[float]:
    """Hourly GHI series (W/m^2) for the mission location.

    Tries the primary radiation database, falls back to the secondary one on
    any network or HTTP failure. Raises if both fail.
    """
    return _extract_ghi(_fetch_payload())


def fetch_temp_series() -> list[float]:
    """Hourly 2m air temperature series (degC), same grid as fetch_ghi_series.

    Same cache, same fallback path, so the two series are always aligned
    index-for-index -- required for the NOCT cell-temperature model.
    """
    return _extract_temp(_fetch_payload())
