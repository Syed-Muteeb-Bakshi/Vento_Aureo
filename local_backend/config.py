"""
config.py  —  centralised settings for the Vento Aureo local server.

All other modules import `settings` from here.  Values come from the .env
file at the project root; .env is git-ignored so secrets stay off disk.

Path rules (per approved spec):
  - MODEL_DIR  : must be an absolute path set in .env (the models/ folder
                 lives *outside* the repo, so we can't derive it).
  - DB_PATH    : defaults to <project_root>/vento_local.db; if the value in
                 .env is relative it is resolved against the project root,
                 not the working directory.
  - FRONTEND_DIR : always derived from __file__ (no env override needed).
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Locate the project root (the directory that contains local_backend/).
# This works regardless of where uvicorn is launched from.
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent  # …/Project code/

# Load .env from the project root.
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")


class Settings:
    # ---- API security ------------------------------------------------------
    # ESP32 and simulator must send this value in the X-API-Key header for
    # POST /api/readings.  The browser JS never sends it.
    API_KEY: str = os.getenv("API_KEY", "change-me")

    # ---- Paths -------------------------------------------------------------
    # Absolute path to the trained models folder (set in .env, lives outside
    # the repo).  No default because it cannot be derived from __file__.
    MODEL_DIR: Path = Path(
        os.getenv("MODEL_DIR", str(PROJECT_ROOT / "models"))
    )

    # SQLite database file.  If the value in .env is relative, it is resolved
    # against the project root (not the cwd).
    _db_raw: str = os.getenv("DB_PATH", "vento_local.db")
    DB_PATH: Path = (
        Path(_db_raw) if Path(_db_raw).is_absolute()
        else PROJECT_ROOT / _db_raw
    )

    # The frontend folder is always next to the project root; no env override.
    FRONTEND_DIR: Path = PROJECT_ROOT / "frontend"

    # ---- Behaviour ---------------------------------------------------------
    # How many recent readings to keep in memory per device (for trend slope).
    MAX_READINGS_IN_MEMORY: int = int(
        os.getenv("MAX_READINGS_IN_MEMORY", "30")
    )


# Single shared instance — import like:  from local_backend.config import settings
settings = Settings()
