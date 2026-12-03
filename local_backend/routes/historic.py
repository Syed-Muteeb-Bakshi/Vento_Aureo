"""
historic.py  -  monthly AQI history for a city, from Open-Meteo's archive.

  hourly PM -> daily mean PM -> daily AQI (our compute_aqi) -> monthly mean of daily AQI
"""

import calendar
from collections import defaultdict
from datetime import date, timedelta
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Path, Query

from local_backend.services import open_meteo
from local_backend.services.aqi import compute_aqi

router = APIRouter(prefix="/api", tags=["historic"])

_DATA_START = date(2022, 8, 1)  # Open-Meteo's global air-quality archive starts here
_MIN_HOURS = 18                 # a day needs 75% of its 24 hours, or it is skipped
_MAX_MONTHS = 60
_MONTH = r"^\d{4}-\d{2}(-\d{2})?$"  # '2024-05' or '2024-05-01'


def _first_of_month(text: str) -> date:
    try:
        return date(int(text[:4]), int(text[5:7]), 1)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Not a valid month: {text}")


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


@router.get("/historic_aqi/{city}")
async def historic_aqi(
    city: str = Path(..., min_length=1, max_length=100),
    start_date: str = Query(..., pattern=_MONTH),
    end_date: str = Query(..., pattern=_MONTH),
):
    first_month = _first_of_month(start_date)
    last_month = _first_of_month(end_date)
    yesterday = date.today() - timedelta(days=1)  # today is still incomplete

    first_day = max(first_month, _DATA_START)
    month_end = date(last_month.year, last_month.month,
                     calendar.monthrange(last_month.year, last_month.month)[1])
    last_day = min(month_end, yesterday)
    if first_day > last_day:
        raise HTTPException(status_code=422, detail="No complete days in that range")
    span = (last_day.year - first_day.year) * 12 + last_day.month - first_day.month + 1
    if span > _MAX_MONTHS:
        raise HTTPException(status_code=422, detail=f"At most {_MAX_MONTHS} months at a time")

    try:
        place = await open_meteo.geocode(city)
        hourly = await open_meteo.hourly_pm(
            place["lat"], place["lon"], first_day.isoformat(), last_day.isoformat()
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except open_meteo.OpenMeteoError as exc:
        raise HTTPException(status_code=503, detail=f"Historic AQI unavailable: {exc}")

    # 1. group the hourly values by calendar day
    by_day: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: {"pm2_5": [], "pm10": []})
    for stamp, pm25, pm10 in zip(hourly["time"], hourly["pm2_5"], hourly["pm10"]):
        if pm25 is not None:
            by_day[stamp[:10]]["pm2_5"].append(pm25)
        if pm10 is not None:
            by_day[stamp[:10]]["pm10"].append(pm10)

    # 2. daily mean PM -> daily AQI, collected per month
    by_month: Dict[str, List[float]] = defaultdict(list)
    for day, pm in by_day.items():
        if len(pm["pm2_5"]) < _MIN_HOURS or len(pm["pm10"]) < _MIN_HOURS:
            continue
        aqi, _ = compute_aqi(_mean(pm["pm2_5"]), _mean(pm["pm10"]))
        if aqi is not None:
            by_month[day[:7]].append(aqi)

    # 3. one point per month; months with no usable days stay None (a gap, never 0)
    points = []
    cursor = date(first_day.year, first_day.month, 1)
    while cursor <= last_day:
        key = cursor.strftime("%Y-%m")
        days = by_month.get(key, [])
        value = round(sum(days) / len(days), 1) if days else None
        points.append({"date": key, "predicted_aqi": value, "yhat": value, "days_used": len(days)})
        cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)

    return {
        "city": place["name"],
        "interval": "monthly",
        "forecast": points,  # same field names the frontend charts already read
        "invalid_months": sum(p["yhat"] is None for p in points),
        "method": "hourly PM -> daily mean -> daily AQI (US EPA formula) -> monthly mean of daily AQI",
        "source": "Open-Meteo, CAMS global model (about 45 km grid): modelled values, not ground-station readings",
    }