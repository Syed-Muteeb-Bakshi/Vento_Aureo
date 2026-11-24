"""
test_aqi.py  —  Unit tests for EPA AQI, relative gas index, and trend calculations.

All expected values are verified against US EPA AQI breakpoint tables:
  PM2.5:
    0.0 - 9.0   ->   0 - 50   (Good)
    9.1 - 35.4  ->  51 - 100  (Moderate)
   35.5 - 55.4  -> 101 - 150  (Unhealthy for Sensitive Groups)
   55.5 - 125.4 -> 151 - 200  (Unhealthy)
  PM10:
    0 - 54      ->   0 - 50   (Good)
   55 - 154     ->  51 - 100  (Moderate)
"""

import sys
from pathlib import Path

# Ensure project root is on sys.path so tests can import local_backend
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pytest
from local_backend.services.aqi import (
    compute_aqi,
    compute_gas_index,
    compute_trend_slope,
)


def test_aqi_pm25_boundary_good():
    # 9.0 is top of 0.0-9.0 range -> exactly 50
    assert compute_aqi(9.0, None) == (50, "Good")


def test_aqi_pm25_boundary_moderate_start():
    # 9.1 is bottom of 9.1-35.4 range -> exactly 51
    assert compute_aqi(9.1, None) == (51, "Moderate")


def test_aqi_pm25_moderate_interpolation():
    # 12.0 in 9.1-35.4: (49 / 26.3) * (12.0 - 9.1) + 51 = 5.403 + 51 = 56.403 -> 56
    assert compute_aqi(12.0, None) == (56, "Moderate")


def test_aqi_pm25_boundary_moderate_end():
    # 35.4 is top of 9.1-35.4 range -> exactly 100
    assert compute_aqi(35.4, None) == (100, "Moderate")


def test_aqi_pm25_sensitive_groups():
    # 45.0 in 35.5-55.4: (49 / 19.9) * (45.0 - 35.5) + 101 = 23.392 + 101 = 124.392 -> 124
    assert compute_aqi(45.0, None) == (124, "Unhealthy for Sensitive Groups")


def test_aqi_pm25_boundary_unhealthy():
    # 55.5 is bottom of 55.5-125.4 range -> exactly 151
    assert compute_aqi(55.5, None) == (151, "Unhealthy")


def test_aqi_pm10_only():
    # PM10 = 80 in 55-154: (49 / 99) * (80 - 55) + 51 = 12.374 + 51 = 63.374 -> 63
    assert compute_aqi(None, 80) == (63, "Moderate")


def test_aqi_both_pollutants_takes_max():
    # PM2.5 = 45.0 gives 124; PM10 = 80 gives 63. Overall = max(124, 63) = 124
    assert compute_aqi(45.0, 80) == (124, "Unhealthy for Sensitive Groups")


def test_aqi_none_inputs():
    assert compute_aqi(None, None) == (None, None)


def test_gas_index():
    # 1850 / 4095 * 500 = 225.885... -> 225.9
    assert compute_gas_index(1850) == 225.9
    assert compute_gas_index(None) is None


def test_trend_slope():
    # Slope of y = x + 1 is 1.0
    assert compute_trend_slope([1, 2, 3, 4]) == 1.0
    # Fewer than 3 values returns None
    assert compute_trend_slope([1, 2]) is None
