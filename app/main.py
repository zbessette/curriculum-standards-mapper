from __future__ import annotations

from fastapi import FastAPI

from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="StandardsMap")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "engine_mode": settings.default_engine_mode}

    return app


app = create_app()
