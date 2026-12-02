"""
open_meteo.py  -  tiny client for Open-Meteo (free, no API key, needs internet).

Two calls:
  1. geocoding:   city name -> latitude / longitude
  2. air quality: latitude / longitude -> current PM2.5 and PM10
The caller then runs the PM values through OUR OWN compute_aqi (the same EPA
function the device readings use), so every AQI in the app comes from one
tested formula.
"""

import httpx

_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
_AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
_TIMEOUT = httpx.Timeout(5.0)  # never let a slow third party hang our server


class OpenMeteoError(Exception):
    """Open-Meteo could not be reached or returned an error."""


async def _get_json(url: str, params: dict) -> dict:
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPError as exc:  # network down, timeout, or non-2xx
        raise OpenMeteoError(str(exc) or type(exc).__name__) from exc


async def geocode(city: str) -> dict:
    data = await _get_json(
        _GEOCODE_URL, {"name": city, "count": 1, "language": "en", "format": "json"}
    )
    results = data.get("results") or []
    if not results:
        raise LookupError(f"No place found for '{city}'")
    top = results[0]
    return {"name": top["name"], "lat": top["latitude"], "lon": top["longitude"]}


async def current_pm(lat: float, lon: float) -> dict:
    data = await _get_json(
        _AIR_URL, {"latitude": lat, "longitude": lon, "current": "pm2_5,pm10"}
    )
    current = data.get("current") or {}
    return {"pm2_5": current.get("pm2_5"), "pm10": current.get("pm10")}