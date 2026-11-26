"""
simulator.py  -  fake ESP32 for testing Vento Aureo without hardware.

Sends readings from two pretend devices to POST /api/readings:
  - SIM-STATION-01: static station with PM sensors (drives the AQI)
  - SIM-PORTABLE-01: portable device, MQ135 only (drives the gas index)

Run (server must already be running):
    python simulator.py                       # forever, one tick every 2 s
    python simulator.py --count 5 --interval 1 --seed 42
"""

import argparse
import random
import time

import requests

from local_backend.config import settings

URL = "http://localhost:8000/api/readings"


def clamp(value: float, low: float, high: float) -> float:
    """Keep value inside [low, high] so we never send out-of-range data."""
    return max(low, min(high, value))


def static_reading(state: dict, rng: random.Random) -> dict:
    """Random walk: each tick moves a little from the previous value."""
    state["pm25"] = clamp(state["pm25"] + rng.uniform(-4, 4), 2, 150)
    state["temperature"] = clamp(state["temperature"] + rng.uniform(-0.3, 0.3), 15, 40)
    state["humidity"] = clamp(state["humidity"] + rng.uniform(-1, 1), 20, 90)
    state["co2"] = clamp(state["co2"] + rng.uniform(-20, 20), 400, 2000)
    return {
        "device_id": "SIM-STATION-01",
        "device_type": "static",
        "pm25": round(state["pm25"], 1),
        "pm10": round(state["pm25"] * rng.uniform(1.3, 1.8), 1),  # PM10 >= PM2.5
        "temperature": round(state["temperature"], 1),
        "humidity": round(state["humidity"], 1),
        "co2": round(state["co2"], 0),
    }


def portable_reading(state: dict, rng: random.Random) -> dict:
    state["mq135_raw"] = clamp(state["mq135_raw"] + rng.uniform(-60, 60), 200, 3500)
    state["temperature"] = clamp(state["temperature"] + rng.uniform(-0.3, 0.3), 15, 40)
    return {
        "device_id": "SIM-PORTABLE-01",
        "device_type": "portable",
        "mq135_raw": int(state["mq135_raw"]),  # schema wants an int (12-bit ADC)
        "temperature": round(state["temperature"], 1),
        "pressure": 1008.0,
    }


def send(payload: dict, headers: dict) -> None:
    """POST one reading and print a one-line result. Never crashes the loop."""
    try:
        resp = requests.post(URL, json=payload, headers=headers, timeout=5)
    except requests.exceptions.RequestException as exc:
        print(f"[error] cannot reach server: {exc}")
        return

    if resp.status_code == 201:
        body = resp.json()
        print(
            f"[ok] {payload['device_id']} id={body['id']} "
            f"aqi={body['aqi']} gas_index={body['gas_index']} "
            f"slope={body['trend_slope']}"
        )
    else:
        print(f"[fail] {resp.status_code} {resp.text}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fake ESP32 for Vento Aureo")
    parser.add_argument("--interval", type=float, default=2.0, help="seconds between ticks")
    parser.add_argument("--count", type=int, default=0, help="number of ticks (0 = forever)")
    parser.add_argument("--seed", type=int, default=None, help="fix the randomness for repeatable runs")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    headers = {"X-API-Key": settings.API_KEY}  # same key the server checks; never printed

    static_state = {"pm25": 20.0, "temperature": 27.0, "humidity": 55.0, "co2": 600.0}
    portable_state = {"mq135_raw": 1200.0, "temperature": 28.0}

    ticks = 0
    try:
        while args.count == 0 or ticks < args.count:
            send(static_reading(static_state, rng), headers)
            send(portable_reading(portable_state, rng), headers)
            ticks += 1
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n[stopped]")


if __name__ == "__main__":
    main()
    