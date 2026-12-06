"""Hourly irradiance and air temperature from PVGIS 5.3 (seriescalc).

Responses are cached as JSON under params.PVGIS_CACHE_DIR, one file per
location, year and radiation database. The array is horizontal
(PVGIS_ANGLE = 0) and in-plane irradiance is GHI. Timestamps are UTC.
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
    """Parsed PVGIS response, from the cache if present, else the network."""
    cache = _cache_path(raddatabase)
    if cache.exists():
        with cache.open("r", encoding="utf-8") as f:
            return json.load(f)

    url = _build_url(raddatabase)
    with urllib.request.urlopen(url, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))

    # Write then rename, so that an interrupted run cannot leave a truncated
    # cache.
    tmp = cache.with_suffix(".json.part")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(payload, f)
    tmp.replace(cache)
    return payload


def _extract_ghi(payload: dict) -> list[float]:
    """Global horizontal irradiance (W/m2): beam + diffuse + reflected."""
    hourly = payload["outputs"]["hourly"]
    return [r["Gb(i)"] + r["Gd(i)"] + r["Gr(i)"] for r in hourly]


def _extract_temp(payload: dict) -> list[float]:
    """Air temperature at 2 m (degC)."""
    hourly = payload["outputs"]["hourly"]
    return [record["T2m"] for record in hourly]


def _fetch_payload() -> dict:
    """PVGIS payload from the primary database, or the fallback on failure."""
    try:
        return _fetch_raw(params.PVGIS_RADDATABASE)
    except (urllib.error.URLError, TimeoutError):
        # URLError includes HTTPError. A timeout while reading the body
        # raises TimeoutError instead.
        return _fetch_raw(params.PVGIS_RADDATABASE_FALLBACK)


def fetch_ghi_series() -> list[float]:
    """Hourly GHI (W/m2) for the mission location and year."""
    return _extract_ghi(_fetch_payload())


def fetch_temp_series() -> list[float]:
    """Hourly air temperature (degC), on the same grid as fetch_ghi_series."""
    return _extract_temp(_fetch_payload())
