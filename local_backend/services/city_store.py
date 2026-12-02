"""
city_store.py  -  index of the pre-computed forecast CSVs (one per city).

Why an index? There are ~5,400 files. We scan the folder ONCE at startup and
build {normalised name -> file path}. A request can only ever open a file that
is in this dictionary, so a client-supplied city name never becomes part of a
file path (no path traversal).
"""

import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from local_backend.config import settings

_SUFFIX = "_hybrid_forecast.csv"
_PRED_COLUMNS = ("prophet_pred", "lstm_pred", "hybrid_pred")

# normalised name -> (display name, file path)
_INDEX: Dict[str, Tuple[str, Path]] = {}


def normalise(name: str) -> str:
    """'Zürich', ' zurich ' and 'Zurich' all become 'zurich'."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")


def build_index() -> int:
    """Scan the CSV folder once at startup. Returns how many cities were found."""
    folder = Path(settings.MODEL_DIR) / "hybrid_models" / "hybrid_results"
    _INDEX.clear()
    if not folder.is_dir():
        return 0
    for path in folder.glob(f"*{_SUFFIX}"):
        display = path.name[: -len(_SUFFIX)].replace("_", " ")
        _INDEX.setdefault(normalise(display), (display, path))
    return len(_INDEX)


def list_cities() -> List[str]:
    return sorted(display for display, _ in _INDEX.values())


def find_city(name: str) -> Optional[Tuple[str, Path]]:
    return _INDEX.get(normalise(name))


def load_forecast(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    for column in _PRED_COLUMNS:
        df[column] = df[column].round(2)
        # A negative AQI is impossible. Show it as missing, never as a fake 0
        # ("0" would read as perfectly clean air).
        df.loc[df[column] < 0, column] = float("nan")
    return df