# Vento Aureo

A local air-quality dashboard. An ESP32 (or the included simulator) POSTs sensor
readings to a FastAPI server, which validates them, computes the US EPA AQI, stores
them in SQLite and pushes each new reading to the browser over a WebSocket. City AQI
and monthly history come live from Open-Meteo.

```
ESP32 / simulator.py --POST /api/readings (X-API-Key)--> FastAPI --> SQLite
                                                           |-- WebSocket /ws --> browser (Chart.js)
browser --> /api/city_aqi, /api/historic_aqi --> FastAPI --> Open-Meteo
```

## What it does
- Live device readings: validation, AQI and trend slope, saved to SQLite, pushed instantly.
- Device status: Online/Offline follows whether data is actually arriving.
- Live city AQI and monthly AQI history from Open-Meteo, computed with our own EPA formula.
- Saved forecast series per city (demo only, see Limits) and a trivia endpoint.

## Stack
Python 3.10, FastAPI, Uvicorn, Pydantic v2, aiosqlite (SQLite), httpx, pandas, pytest.
Frontend: plain HTML/JS, Chart.js, Leaflet, Tailwind (CDN), served by FastAPI.

## Run it (Windows)
```
py -3.10 -m venv .venv
.venv\Scripts\activate
pip install -r local_backend\requirements.txt
copy .env.example .env
```
Edit `.env`: set `API_KEY` (generate one with
`python -c "import secrets; print(secrets.token_hex(24))"`), plus `MODEL_DIR` and `DB_PATH`.
```
python -m uvicorn local_backend.main:app --host 0.0.0.0 --port 8000
python simulator.py            # second terminal: fake ESP32
```
Open http://localhost:8000. Tests: `python -m pytest -q`.

## API
| Method | Path | Notes |
|---|---|---|
| POST | /api/readings | Needs `X-API-Key`. Validated, AQI computed, saved, broadcast. |
| GET | /api/history | Latest readings; `limit`, `device_id`. No key (the browser uses it). |
| WS | /ws | Receives each new reading as JSON. |
| GET | /api/city_aqi/{city}, /api/live_aqi_coords | Live PM2.5/PM10 from Open-Meteo, AQI computed locally. |
| GET | /api/historic_aqi/{city} | Monthly mean of daily AQI from Open-Meteo (Aug 2022 on). |
| GET | /api/list_cities, /api/get_forecast/{city} | Saved forecast series. |
| POST | /api/hybrid_forecast, /api/prophet_forecast, /api/short_term_forecast | `{city, horizon_months}`, saved series. |
| GET | /api/trivia, /api/health | |

## Design decisions
- Save first, then broadcast, so a slow or dead browser never loses a reading.
- The API key is checked with `secrets.compare_digest`; it is never in browser code.
- SQL is parameterised. City names are looked up in an index built at startup and never
  become part of a file path.
- Blocking work (files, pandas) is in plain `def` routes; network calls are `async`.
- Missing or invalid values are `null`, never 0.
- The AQI formula has unit tests with hand-calculated values.

## Limits (please read)
- Open-Meteo values are modelled (CAMS, about a 45 km grid), not ground-station readings.
  The live card applies the EPA formula to the current value; the official PM AQI uses
  24-hour averaging. Monthly history uses daily means.
- The saved forecasts are demo output: each city's Prophet and LSTM models were trained on
  12 monthly values, the period (Dec 2023 – Nov 2025) is already past, and many months are
  invalid and shown as gaps. They need the `models/` folder, which is not in this repo;
  without it the forecast and trivia endpoints return empty or 503.
- `simulator.py` generates random-walk data. Its devices are named `SIM-*` and the UI
  labels them "simulated".
- The page loads Tailwind, Chart.js, Leaflet and fonts from CDNs, so it needs internet.
- SQLite is single-process, and the in-memory trend window resets on restart.
- An earlier cloud version used placeholder values and models that did not predict AQI.
  Those were removed.

## Future work
Retrain forecasts on real Open-Meteo history with a time-based test split and compare
against a "same month last year" baseline; ESP32 firmware over plain HTTP with credentials in
a git-ignored `secrets.h`; cache live AQI calls; authenticate the WebSocket; vendor the CDN files.

## Credits
Air-quality data: Open-Meteo.com (CC BY 4.0). Reverse geocoding: OpenStreetMap Nominatim.