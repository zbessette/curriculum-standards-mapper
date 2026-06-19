from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.web.routes import router as web_router


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="StandardsMap")
    app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "web" / "static")),
              name="static")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "engine_mode": settings.default_engine_mode}

    app.include_router(web_router)
    return app


app = create_app()
