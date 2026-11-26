"""
readings.py  —  Endpoints for receiving and processing IoT sensor readings.

Key learning points for FastAPI / Python backend development:
  1. Header-based authentication: We extract `X-API-Key` using FastAPI's
     `Header()` dependency and verify it with `secrets.compare_digest()`.
     Using `compare_digest` prevents timing attacks where an attacker could
     deduce characters of the secret based on how long string comparison takes.
  2. Request validation: FastAPI parses incoming JSON into our `SensorReading`
     Pydantic model. If a required field is missing or a type is incorrect,
     FastAPI returns an informative 422 HTTP error automatically.
  3. In-memory windowing: We keep an in-memory `collections.deque` per device
     bounded to `settings.MAX_READINGS_IN_MEMORY`. This allows calculating the
     real-time pollution rate of change (trend slope) without running heavy
     database aggregate queries on every single incoming sensor tick.
"""

import collections
import secrets
from typing import Dict, Optional

import aiosqlite
from fastapi import APIRouter, Header, HTTPException, Query, Request, status

from local_backend.config import settings
from local_backend.models.schemas import SensorReading
from local_backend.services.ws_manager import manager
from local_backend.services.aqi import (
    compute_aqi,
    compute_gas_index,
    compute_trend_slope,
)

router = APIRouter(prefix="/api", tags=["readings"])

# ---------------------------------------------------------------------------
# In-memory ring buffer of recent readings per device.
# Used to calculate trend slope without repeated DB queries.
# Key: device_id (str) -> Value: deque of float (max length MAX_READINGS_IN_MEMORY)
# ---------------------------------------------------------------------------
_device_windows: Dict[str, collections.deque] = {}


def _get_device_window(device_id: str) -> collections.deque:
    """Returns or initialises the bounded ring buffer for a given device."""
    if device_id not in _device_windows:
        _device_windows[device_id] = collections.deque(
            maxlen=settings.MAX_READINGS_IN_MEMORY
        )
    return _device_windows[device_id]


@router.post("/readings", status_code=status.HTTP_201_CREATED)
async def create_reading(
    reading: SensorReading,
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
):
    """
    Ingest a new sensor reading from an ESP32 or simulator.

    Flow:
      1. Verify X-API-Key header against settings.API_KEY.
      2. Calculate EPA AQI and category (if PM2.5/PM10 provided).
      3. Calculate relative gas index (if MQ135 provided).
      4. Update in-memory device buffer and compute trend slope.
      5. Persist reading and raw JSON to SQLite.
      6. Return summary JSON with assigned database row ID.
    """
    # 1. API Key validation
    if not x_api_key or not secrets.compare_digest(x_api_key, settings.API_KEY):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing API key",
        )

    # 2. Extract original raw JSON payload to store unmodified
    raw_payload_bytes = await request.body()
    raw_payload = raw_payload_bytes.decode("utf-8", errors="replace")

    # 3. Compute derived metrics using pure functions
    aqi, aqi_category = compute_aqi(reading.pm25, reading.pm10)
    gas_index = compute_gas_index(reading.mq135_raw, reading.temperature)

    # 4. In-memory window update for trend slope
    # Use AQI if available (static station), otherwise use relative gas index (portable)
    window = _get_device_window(reading.device_id)
    if aqi is not None:
        window.append(float(aqi))
    elif gas_index is not None:
        window.append(float(gas_index))

    trend_slope = compute_trend_slope(list(window))

    # 5. Persist to SQLite
    async with aiosqlite.connect(settings.DB_PATH) as db:
        cursor = await db.execute(
            """
            INSERT INTO sensor_readings (
                device_id, device_type, city, timestamp,
                temperature, humidity, pressure,
                pm25, pm10, co2, voc_ppm,
                mq135_raw, ch2o_raw,
                latitude, longitude,
                aqi, aqi_category, gas_index, trend_slope,
                raw_payload
            ) VALUES (
                ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?,
                ?, ?,
                ?, ?, ?, ?,
                ?
            )
            """,
            (
                reading.device_id,
                reading.device_type,
                reading.city,
                reading.timestamp.isoformat(),
                reading.temperature,
                reading.humidity,
                reading.pressure,
                reading.pm25,
                reading.pm10,
                reading.co2,
                reading.voc_ppm,
                reading.mq135_raw,
                reading.ch2o_raw,
                reading.latitude,
                reading.longitude,
                aqi,
                aqi_category,
                gas_index,
                trend_slope,
                raw_payload,
            ),
        )
        await db.commit()
        row_id = cursor.lastrowid

        # Push the saved reading to every connected browser. Same shape as the
    # rows from /api/history, so the frontend can treat both the same way.
    message = reading.model_dump(mode="json")
    message.update(
        id=row_id,
        timestamp=reading.timestamp.isoformat(),
        aqi=aqi,
        aqi_category=aqi_category,
        gas_index=gas_index,
        trend_slope=trend_slope,
    )
    await manager.broadcast(message)

    # 6. Response
    return {
        "status": "stored",
        "id": row_id,
        "device_id": reading.device_id,
        "aqi": aqi,
        "aqi_category": aqi_category,
        "gas_index": gas_index,
        "trend_slope": trend_slope,
    }

@router.get("/history")
async def get_history(
    limit: int = Query(100, ge=1, le=1000, description="Max rows to return"),
    device_id: Optional[str] = Query(None, description="Only rows from this device"),
):
    """
    Return the most recent readings, oldest first, so the chart can plot
    them left-to-right without re-sorting. Seeds the chart on page load;
    the WebSocket (Step 7) appends new points after that.
    """
    sql = """
        SELECT id, device_id, device_type, city, timestamp,
               temperature, humidity, pressure, pm25, pm10, co2, voc_ppm,
               mq135_raw, ch2o_raw, latitude, longitude,
               aqi, aqi_category, gas_index, trend_slope
        FROM sensor_readings
    """
    params: list = []

    if device_id is not None:
        sql += " WHERE device_id = ?"
        params.append(device_id)

    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    async with aiosqlite.connect(settings.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(sql, params)
        rows = await cursor.fetchall()

    return [dict(row) for row in reversed(rows)]
    