from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

import httpx

from app import platform_util as pu
from app.config import Settings


@dataclass
class ReadinessReport:
    provider_ok: bool
    framework_loaded: bool
    problems: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return self.provider_ok and self.framework_loaded


def ollama_models(host: str, http: httpx.Client | None = None) -> list[str] | None:
    """Model names installed in Ollama, or None if Ollama can't be reached."""
    client = http or httpx.Client(timeout=3.0)
    try:
        resp = client.get(f"{host.rstrip('/')}/api/tags")
        resp.raise_for_status()
        return [m.get("name", "") for m in resp.json().get("models", [])]
    except Exception:
        return None
    finally:
        if http is None:
            client.close()


def check_readiness(conn: sqlite3.Connection, settings: Settings,
                    http: httpx.Client | None = None) -> ReadinessReport:
    """Can the app actually do useful work right now? Never raises."""
    problems: list[str] = []

    if settings.provider == "gemini":
        provider_ok = bool(settings.gemini_api_key)
        if not provider_ok:
            problems.append(
                "Google Gemini is selected but no API key is set. "
                "Add one on the Settings page."
            )
    else:
        models = ollama_models(settings.ollama_host, http)
        if models is None:
            provider_ok = False
            start_it = ("Open Ollama from the Start menu" if pu.IS_WINDOWS
                        else "Start it with `ollama serve`")
            problems.append(
                f"Ollama isn't running or isn't installed. {start_it}. "
                f"{pu.ollama_install_hint()}. Or switch to Google Gemini on the "
                "Settings page — no local models needed."
            )
        else:
            wanted = settings.embedding_model
            provider_ok = any(m == wanted or m.split(":")[0] == wanted for m in models)
            if not provider_ok:
                problems.append(
                    f"The embedding model '{wanted}' isn't installed. "
                    f"Run: ollama pull {wanted}"
                )

    row = conn.execute("SELECT count(*) FROM frameworks").fetchone()
    framework_loaded = bool(row[0])
    if not framework_loaded:
        problems.append("No standards framework has been imported yet.")

    return ReadinessReport(provider_ok=provider_ok,
                           framework_loaded=framework_loaded, problems=problems)
