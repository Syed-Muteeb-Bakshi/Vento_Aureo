"""
database.py  —  SQLite setup using aiosqlite (async).

Why aiosqlite?
  FastAPI is async.  Using an async DB driver lets the event loop handle
  other requests while a DB query is running, instead of blocking.

One table: sensor_readings.
  Every field except device_id and timestamp is nullable — the portable
  device has no PM sensor, the static station has no GPS fix every time, etc.
  raw_payload stores the original JSON so nothing is ever thrown away.
"""

import aiosqlite
from local_backend.config import settings

# ---------------------------------------------------------------------------
# SQL that creates the table on first run.  IF NOT EXISTS means it is safe
# to call every time the server starts — it's a no-op if the table exists.
# ---------------------------------------------------------------------------
_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS sensor_readings (
    id            INTEGER  PRIMARY KEY AUTOINCREMENT,
    device_id     TEXT     NOT NULL,
    device_type   TEXT,
    city          TEXT,
    timestamp     TEXT     NOT NULL,   -- ISO-8601 string, UTC

    -- Environmental readings (all optional — depends on device type)
    temperature   REAL,
    humidity      REAL,
    pressure      REAL,
    pm25          REAL,
    pm10          REAL,
    co2           REAL,
    voc_ppm       REAL,
    mq135_raw     INTEGER,
    ch2o_raw      INTEGER,
    latitude      REAL,
    longitude     REAL,

    -- Computed on ingest
    aqi           REAL,          -- US EPA value, only if pm25/pm10 present
    aqi_category  TEXT,          -- e.g. "Good", "Moderate", …
    gas_index     REAL,          -- portable-only relative index (not AQI)
    trend_slope   REAL,          -- slope of last N readings (AQI or gas_index)

    raw_payload   TEXT           -- full JSON received from device
);
"""


async def init_db() -> None:
    """
    Called once at server startup (inside the FastAPI lifespan).
    Creates the database file and the sensor_readings table if they
    do not already exist.
    """
    async with aiosqlite.connect(settings.DB_PATH) as db:
        await db.execute(_CREATE_TABLE)
        await db.commit()


def get_db_path() -> str:
    """Return the DB path as a string (aiosqlite.connect takes str or Path)."""
    return str(settings.DB_PATH)
