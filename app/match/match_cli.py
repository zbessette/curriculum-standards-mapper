from __future__ import annotations

import sys
from collections import Counter

import httpx

from app.config import get_settings
from app.llm.client import OllamaChatClient
from app.match.matcher import match_course, resolve_engine_mode
from app.store import dao
from app.store.db import connect, init_schema
from app.store.models import Suggestion


def summarize_suggestions(suggestions: list[Suggestion]) -> dict:
    bands = Counter(s.confidence_band for s in suggestions)
    return {
        "total": len(suggestions),
        "high": bands.get("high", 0),
        "med": bands.get("med", 0),
        "low": bands.get("low", 0),
    }


def _chat_model_available(host: str, model: str) -> bool:
    try:
        resp = httpx.get(f"{host.rstrip('/')}/api/tags", timeout=5.0)
        resp.raise_for_status()
        names = {m.get("name", "") for m in resp.json().get("models", [])}
        return model in names
    except Exception:
        return False


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: python -m app.match.match_cli <course name> <framework id> "
              "[--mode auto|fast|thorough]")
        return 2

    course_name = argv[0]
    framework_id = int(argv[1])
    requested = "auto"
    if "--mode" in argv:
        requested = argv[argv.index("--mode") + 1]

    settings = get_settings()
    conn = connect(settings.db_path)
    init_schema(conn)

    course = dao.find_course_by_name(conn, course_name)
    if course is None:
        print(f"No course named {course_name!r}. Ingest curricula first.")
        return 1

    available = _chat_model_available(settings.ollama_host, settings.chat_model)
    mode = resolve_engine_mode(requested, chat_available=available)
    print(f"Matching '{course_name}' against framework #{framework_id} in {mode} mode...")

    chat_client = None
    if mode == "thorough":
        chat_client = OllamaChatClient(model=settings.chat_model, host=settings.ollama_host)
    try:
        written = match_course(conn, course_id=course.id, framework_id=framework_id,
                               engine_mode=mode, settings=settings, chat_client=chat_client)
    finally:
        if chat_client is not None:
            chat_client.close()

    summary = summarize_suggestions(dao.list_suggestions_for_course(conn, course.id))
    print(f"Wrote {written} new suggestions. Current totals: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
