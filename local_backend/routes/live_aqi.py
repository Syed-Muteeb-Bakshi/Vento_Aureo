"""
live_aqi.py  -  current AQI for a city name or a lat/lon pair.

The response keeps the field names the frontend already reads
(latest_aqi, city_matched, pollutants.pm2_5 / pm10).
"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Path, Query

from local_backend.services import open_meteo
from local_backend.services.aqi import compute_aqi

router = APIRouter(prefix="/api", tags=["live-aqi"])


def _response(requested: str, matched: Optional[str], lat: float, lon: float, pm: dict) -> dict:
    aqi, category = compute_aqi(pm["pm2_5"], pm["pm10"])
    return {
        "city_requested": requested,
        "city_matched": matched,
        "latest_aqi": aqi,
        "aqi_category": category,
        "pollutants": {"pm2_5": pm["pm2_5"], "pm10": pm["pm10"]},
        "latitude": lat,
        "longitude": lon,
        "source": "Open-Meteo (CAMS model); AQI computed locally with the US EPA formula",
    }


@router.get("/city_aqi/{city}")
async def city_aqi(city: str = Path(..., min_length=1, max_length=100)):
    try:
        place = await open_meteo.geocode(city)
        pm = await open_meteo.current_pm(place["lat"], place["lon"])
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except open_meteo.OpenMeteoError as exc:
        raise HTTPException(status_code=503, detail=f"Live AQI unavailable: {exc}")
    return _response(city, place["name"], place["lat"], place["lon"], pm)


@router.get("/live_aqi_coords")
async def live_aqi_coords(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
):
    try:
        pm = await open_meteo.current_pm(lat, lon)
    except open_meteo.OpenMeteoError as exc:
        raise HTTPException(status_code=503, detail=f"Live AQI unavailable: {exc}")
    # city_matched stays None: the page then uses the name it got from its own lookup.
    return _response("coordinates", None, lat, lon, pm)