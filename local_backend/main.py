"""
main.py  —  FastAPI application entry point for Vento Aureo (local mode).

Run from the project root (the folder that contains local_backend/) with:
    uvicorn local_backend.main:app --host 0.0.0.0 --port 8000 --reload

Architecture notes:
  - FastAPI is an async Python web framework similar to Flask but built for
    async/await.  It auto-generates /docs (Swagger UI) for free.
  - `lifespan` replaces the old @app.on_event("startup") pattern.  It runs
    setup code (DB init, model loading) before the server starts accepting
    requests, and teardown code when it shuts down.
  - StaticFiles is mounted LAST so that API and WebSocket routes take
    priority over the frontend file serving.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from local_backend.database import init_db
from local_backend.config import settings
from local_backend.routes.readings import router as readings_router
from local_backend.routes.ws import router as ws_router
from local_backend.services import city_store
from local_backend.routes.cities import router as cities_router
from local_backend.routes.trivia import router as trivia_router
from local_backend.routes.live_aqi import router as live_aqi_router
from local_backend.routes.historic import router as historic_router
# ---------------------------------------------------------------------------
# Lifespan: startup + shutdown logic
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- startup ---
    # 1. Create the SQLite database file and table (safe if already exists).
    await init_db()
    print(f"[startup] City forecast files indexed: {city_store.build_index()}")
    print(f"[startup] DB ready at {settings.DB_PATH}")
    print(f"[startup] MODEL_DIR = {settings.MODEL_DIR}")
    print(f"[startup] Frontend  = {settings.FRONTEND_DIR}")

    yield  # server is running — handle requests

    # --- shutdown (nothing to clean up yet) ---
    print("[shutdown] Server stopping.")


# ---------------------------------------------------------------------------
# Application instance
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Vento Aureo – Local Server",
    description="IoT air-quality backend running fully on your laptop.",
    version="2.0.0-local",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Routes registered here (more will be added in later steps)
# ---------------------------------------------------------------------------

@app.get("/api/health", tags=["meta"])
async def health():
    """
    Simple liveness check.  The frontend and tests use this to confirm
    the server is up before making real requests.
    """
    return {"status": "ok", "db": str(settings.DB_PATH)}


# Sensor readings router
app.include_router(readings_router)
app.include_router(ws_router)
app.include_router(cities_router)
app.include_router(trivia_router)
app.include_router(live_aqi_router)
app.include_router(historic_router)
# ---------------------------------------------------------------------------
# Static file serving — MUST be mounted LAST.
# After all API routes are registered, any URL that doesn't match an API
# route falls through to this handler, which serves index.html / JS / CSS.
# ---------------------------------------------------------------------------
if settings.FRONTEND_DIR.exists():
    app.mount(
        "/",
        StaticFiles(directory=str(settings.FRONTEND_DIR), html=True),
        name="frontend",
    )
else:
    print(f"[warning] Frontend directory not found: {settings.FRONTEND_DIR}")
