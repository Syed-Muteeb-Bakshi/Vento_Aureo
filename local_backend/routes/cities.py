"""
cities.py  -  city list and the pre-computed forecast series.

These routes are plain `def`, not `async def`, on purpose: they read files and
use pandas (blocking work). FastAPI runs `def` routes in a worker thread, so
they cannot stall the event loop that the WebSocket and POST routes share.
"""

import math
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from local_backend.services import city_store

router = APIRouter(prefix="/api", tags=["cities"])

# Which CSV column each endpoint serves.
_COLUMN = {"hybrid": "hybrid_pred", "prophet": "prophet_pred", "short_term": "lstm_pred"}


def _series(city, column, start=None, end=None, limit=None) -> dict:
    found = city_store.find_city(city)
    if found is None:
        raise HTTPException(status_code=404, detail=f"Unknown city: {city}")
    display, path = found

    df = city_store.load_forecast(path)
    if start:  # compare on 'YYYY-MM' so the whole end month is included
        df = df[df["date"].str[:7] >= start[:7]]
    if end:
        df = df[df["date"].str[:7] <= end[:7]]
    if limit:
        df = df.head(limit)

    points = []
    for date, value in zip(df["date"], df[column]):
        clean = None if math.isnan(value) else value
        points.append({"date": date, "predicted_aqi": clean, "yhat": clean})
    missing = sum(p["yhat"] is None for p in points)

    return {
        "city": display,
        "model": column,
        "forecast": points,
        "forecast_horizon_months": len(points),
        "invalid_months": missing,
        "note": "Model output below 0 is not a valid AQI; those months are returned as null.",
    }


@router.get("/list_cities")
def list_cities():
    return city_store.list_cities()


@router.get("/get_forecast/{city}")
def get_forecast(
    city: str,
    start_date: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}(-\d{2})?$"),
    end_date: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}(-\d{2})?$"),
):
    """Historic tab: the hybrid series for a city, optionally between two months."""
    return _series(city, _COLUMN["hybrid"], start_date, end_date)


class ForecastRequest(BaseModel):
    city: str = Field(..., min_length=1, max_length=100)
    horizon_months: int = Field(12, ge=1, le=120)


@router.post("/hybrid_forecast")
def hybrid_forecast(req: ForecastRequest):
    return _series(req.city, _COLUMN["hybrid"], limit=req.horizon_months)


@router.post("/prophet_forecast")
def prophet_forecast(req: ForecastRequest):
    return _series(req.city, _COLUMN["prophet"], limit=req.horizon_months)


@router.post("/short_term_forecast")
def short_term_forecast(req: ForecastRequest):
    return _series(req.city, _COLUMN["short_term"], limit=req.horizon_months)