"""
open_meteo.py  -  tiny client for Open-Meteo (free, no API key, needs internet).

  geocode()     city name  -> place name, latitude, longitude
  current_pm()  lat / lon  -> current PM2.5 and PM10
  hourly_pm()   lat / lon  -> hourly PM2.5 and PM10 between two dates
The callers run the PM values through OUR OWN compute_aqi, so every AQI in the
app comes from one tested formula.
"""

import httpx

_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
_AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
_TIMEOUT = httpx.Timeout(5.0)

# Names people type that the geocoder does not map to the city they mean.
# The geocoder itself is not changed; only the query is rewritten.
_ALIASES = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "calcutta": "Kolkata",
    "madras": "Chennai",
}

class OpenMeteoError(Exception):
    """Open-Meteo could not be reached or returned an error."""


async def _get_json(url: str, params: dict, timeout: httpx.Timeout = _TIMEOUT) -> dict:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPError as exc:  # network down, timeout, or non-2xx
        raise OpenMeteoError(str(exc) or type(exc).__name__) from exc


async def geocode(city: str) -> dict:
    query = _ALIASES.get(city.strip().lower(), city)
    data = await _get_json(
        _GEOCODE_URL, {"name": query, "count": 10, "language": "en", "format": "json"}
    )
    results = data.get("results") or []
    if not results:
        raise LookupError(f"No place found for '{city}'")
    # The first hit is only the best TEXT match ("Bangalore" -> a small place called
    # "Bangalore Town"). The most populous match is almost always the city meant.
    top = max(results, key=lambda r: r.get("population") or 0)
    parts = [top.get("name"), top.get("admin1"), top.get("country")]
    label = ", ".join(dict.fromkeys(p for p in parts if p))  # drop empties and repeats
    return {"name": label, "lat": top["latitude"], "lon": top["longitude"]}


async def current_pm(lat: float, lon: float) -> dict:
    data = await _get_json(
        _AIR_URL, {"latitude": lat, "longitude": lon, "current": "pm2_5,pm10"}
    )
    current = data.get("current") or {}
    return {"pm2_5": current.get("pm2_5"), "pm10": current.get("pm10")}


async def hourly_pm(lat: float, lon: float, start_date: str, end_date: str) -> dict:
    data = await _get_json(
        _AIR_URL,
        {
            "latitude": lat,
            "longitude": lon,
            "hourly": "pm2_5,pm10",
            "start_date": start_date,
            "end_date": end_date,
            "timezone": "auto",  # so a "day" is the city's local day
        },
        timeout=httpx.Timeout(20.0),  # years of hourly data is a bigger response
    )
    hourly = data.get("hourly") or {}
    return {
        "time": hourly.get("time", []),
        "pm2_5": hourly.get("pm2_5", []),
        "pm10": hourly.get("pm10", []),
    }