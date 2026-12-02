"""
trivia.py  -  GET /api/trivia: one random fact from trivia_data.json.
"""

import json
import random
from pathlib import Path
from typing import List

from fastapi import APIRouter, HTTPException

from local_backend.config import settings

router = APIRouter(prefix="/api", tags=["trivia"])

_FACTS: List[str] = []  # loaded once, on the first request


def _repair(text: str) -> str:
    """Undo text that was UTF-8, mis-read as cp1252, and saved again ('â€”')."""
    try:
        return text.encode("cp1252").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text  # already clean; leave it alone


def _load() -> List[str]:
    path = Path(settings.MODEL_DIR) / "other_models" / "trivia_data.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return [_repair(fact) for fact in data["facts"]]


@router.get("/trivia")
def trivia():
    if not _FACTS:
        try:
            _FACTS.extend(_load())
        except (OSError, KeyError, ValueError):
            pass
    if not _FACTS:
        raise HTTPException(status_code=503, detail="Trivia data not available")
    return {"fact": random.choice(_FACTS)}