"""
aqi.py  —  Pure functions for air quality index calculation and sensor indexing.

Design philosophy:
  1. Pure functions: No database access, no network calls, no global state.
     Everything needed is passed as arguments, making these functions completely
     deterministic and easy to unit test.
  2. Standards-compliant: Follows US EPA Air Quality Index (AQI) breakpoints for
     particulate matter (PM2.5 and PM10).
  3. Honest metrics: MQ135 produces a 12-bit analog voltage reading that reflects
     broad oxidising/reducing gases. We compute a "Relative gas index (uncalibrated)"
     from it, NOT an AQI, because without lab calibration curves it is physically
     incorrect to report analog sensor voltage as an official EPA AQI.
"""

from typing import Optional, Tuple
import numpy as np


# ---------------------------------------------------------------------------
# US EPA Breakpoint Tables
# Format: (BP_low, BP_high, I_low, I_high)
# ---------------------------------------------------------------------------

PM25_BREAKPOINTS = [
    (0.0, 9.0, 0, 50),
    (9.1, 35.4, 51, 100),
    (35.5, 55.4, 101, 150),
    (55.5, 125.4, 151, 200),
    (125.5, 225.4, 201, 300),
    (225.5, 325.4, 301, 500),
]

PM10_BREAKPOINTS = [
    (0, 54, 0, 50),
    (55, 154, 51, 100),
    (155, 254, 101, 150),
    (255, 354, 151, 200),
    (355, 424, 201, 300),
    (425, 604, 301, 500),
]


def _interpolate_sub_index(c: float, breakpoints: list[tuple[float, float, int, int]]) -> int:
    """
    Standard EPA linear interpolation formula:
        Ip = ((I_hi - I_lo) / (BP_hi - BP_lo)) * (Cp - BP_lo) + I_lo
    Capped between 0 and 500.
    """
    if c <= breakpoints[0][0]:
        return breakpoints[0][2]

    for bp_lo, bp_hi, i_lo, i_hi in breakpoints:
        if bp_lo <= c <= bp_hi:
            val = round(((i_hi - i_lo) / (bp_hi - bp_lo)) * (c - bp_lo) + i_lo)
            return min(500, max(0, val))

    # If concentration exceeds the highest defined breakpoint, cap at 500 (Hazardous)
    if c > breakpoints[-1][1]:
        return 500

    return 0


def get_aqi_category(aqi: int) -> str:
    """
    Returns the official EPA health advisory category for a given AQI integer.
    """
    if aqi <= 50:
        return "Good"
    elif aqi <= 100:
        return "Moderate"
    elif aqi <= 150:
        return "Unhealthy for Sensitive Groups"
    elif aqi <= 200:
        return "Unhealthy"
    elif aqi <= 300:
        return "Very Unhealthy"
    else:
        return "Hazardous"


def compute_aqi(
    pm25: Optional[float],
    pm10: Optional[float]
) -> Tuple[Optional[int], Optional[str]]:
    """
    Compute overall US EPA AQI from PM2.5 and PM10 concentrations.

    Steps:
      1. Truncate PM2.5 concentration to 1 decimal place.
      2. Truncate PM10 concentration to an integer.
      3. Compute sub-index for each available pollutant using breakpoint interpolation.
      4. Overall AQI = max(available sub-indices), capped at 500.
      5. Map AQI to EPA category string.
      6. If neither PM2.5 nor PM10 is provided, returns (None, None).
    """
    sub_indices: list[int] = []

    if pm25 is not None:
        # Truncate PM2.5 to 1 decimal place BEFORE breakpoint lookup
        c_pm25 = int(pm25 * 10) / 10.0
        sub_indices.append(_interpolate_sub_index(c_pm25, PM25_BREAKPOINTS))

    if pm10 is not None:
        # Truncate PM10 to integer BEFORE breakpoint lookup
        c_pm10 = int(pm10)
        sub_indices.append(_interpolate_sub_index(c_pm10, PM10_BREAKPOINTS))

    if not sub_indices:
        return None, None

    final_aqi = min(500, max(sub_indices))
    category = get_aqi_category(final_aqi)
    return final_aqi, category


def compute_gas_index(
    mq135_raw: Optional[int],
    temperature: Optional[float] = None
) -> Optional[float]:
    """
    Compute a relative gas index (0.0 .. 500.0) from MQ135 12-bit ADC raw output.

    Note on naming and physics:
      This is an UNCALIBRATED RELATIVE GAS INDEX, not an AQI.
      MQ135 resistance varies with NH3, NOx, alcohol, benzene, smoke, and CO2,
      as well as ambient temperature and humidity. Without chamber calibration curves,
      calling this 'AQI' would be inaccurate.
      
      temperature parameter is accepted for future temperature-humidity compensation,
      but currently unused (no calibrated compensation model yet).
    """
    if mq135_raw is None:
        return None

    # MQ135 is on an ESP32 12-bit ADC (range 0 to 4095).
    # Normalised to a 0..500 scale for intuitive display alongside AQI charts.
    index = (mq135_raw / 4095.0) * 500.0
    return round(index, 1)


def compute_trend_slope(values: list[float]) -> Optional[float]:
    """
    Calculate the linear trend slope (rate of change per reading) over recent readings.
    
    Uses numpy.polyfit(deg=1) over the last up to 30 readings.
    Returns:
      - None if fewer than 3 values are available (insufficient data for trend).
      - float rounded to 3 decimal places (positive = rising pollution, negative = clearing).
    """
    if len(values) < 3:
        return None

    # Take the most recent 30 values at most
    recent = values[-30:]
    n = len(recent)
    x = np.arange(n)
    y = np.array(recent, dtype=float)

    # First-order polynomial fit: y = slope * x + intercept
    slope, _ = np.polyfit(x, y, 1)
    return round(float(slope), 3)
