"""
schemas.py  —  Pydantic models for request validation and data transfer.

Why Pydantic v2?
  FastAPI automatically uses Pydantic to validate incoming JSON payloads.
  If a field has the wrong type (e.g. string instead of float) or fails a
  range check (e.g. humidity > 100%), FastAPI automatically rejects it with
  a clear 422 Unprocessable Entity error before our route logic even runs.
"""

from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field

class SensorReading(BaseModel):
    """
    Schema for incoming sensor readings sent via POST /api/readings.
    Supports both portable devices (MQ135, temp, pressure) and
    static stations (PMS7003 for PM, MH-Z19E for CO2, DHT11 for humidity).
    
    All sensor fields are optional because different hardware kits
    carry different subsets of sensors. Missing values default to None
    and are persisted as SQLite NULL.
    """
    model_config = ConfigDict(extra="forbid")
    # Required identifier
    device_id: str = Field(..., min_length=1, description="Unique hardware ID (e.g. PORTABLE-01, Vento-Station-01)")

    # Optional metadata
    device_type: Optional[str] = Field(None, description="Device variant: 'portable' or 'static'")
    city: Optional[str] = Field(None, description="City name if known or fixed")
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Reading timestamp in UTC (defaults to current time if omitted)"
    )

    # Environmental measurements with realistic physical ranges
    temperature: Optional[float] = Field(None, ge=-50.0, le=100.0, description="Temperature in °C")
    humidity: Optional[float] = Field(None, ge=0.0, le=100.0, description="Relative humidity in %")
    pressure: Optional[float] = Field(None, ge=300.0, le=1100.0, description="Atmospheric pressure in hPa")

    # Particulate matter (µg/m³)
    pm25: Optional[float] = Field(None, ge=0.0, le=1000.0, description="PM2.5 concentration in µg/m³")
    pm10: Optional[float] = Field(None, ge=0.0, le=1000.0, description="PM10 concentration in µg/m³")

    # Gases
    co2: Optional[float] = Field(None, description="Carbon dioxide in ppm")
    voc_ppm: Optional[float] = Field(None, description="Volatile Organic Compounds in ppm")
    mq135_raw: Optional[int] = Field(None, ge=0, le=4095, description="12-bit ADC raw reading from MQ135 sensor (0..4095)")
    ch2o_raw: Optional[int] = Field(None, description="Formaldehyde (CH2O) sensor raw reading")

    # Location
    latitude: Optional[float] = Field(None, description="GPS Latitude")
    longitude: Optional[float] = Field(None, description="GPS Longitude")
