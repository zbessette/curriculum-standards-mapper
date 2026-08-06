from __future__ import annotations

import sys
from collections import Counter

import httpx

from app.config import get_settings
from app.match.matcher import match_course, resolve_engine_mode
from app.providers import make_chat_client
from app.store import dao
from app.store.db import connect, init_schema
from app.store.models import Suggestion

_VALID_MODES = {"auto", "fast", "thorough"}


def summarize_suggestions(suggestions: list[Suggestion]) -> dict[str, int]:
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
    try:
        framework_id = int(argv[1])
    except ValueError:
        print(f"error: framework id must be an integer, got {argv[1]!r}")
        return 2

    requested = "auto"
    if "--mode" in argv:
        idx = argv.index("--mode")
        if idx + 1 >= len(argv):
            print("error: --mode requires a value (auto|fast|thorough)")
            return 2
        requested = argv[idx + 1]
    if requested not in _VALID_MODES:
        print(f"error: unknown mode {requested!r}; expected auto, fast, or thorough")
        return 2

    settings = get_settings()
    conn = connect(settings.db_path)
    init_schema(conn)

    course = dao.find_course_by_name(conn, course_name)
    if course is None:
        print(f"No course named {course_name!r}. Ingest curricula first.")
        return 1
    try:
        dao.get_framework(conn, framework_id)
    except KeyError:
        print(f"No framework #{framework_id}. Import a framework first.")
        return 1

    if settings.provider == "gemini":
        available = bool(settings.gemini_api_key)
    else:
        available = _chat_model_available(settings.ollama_host, settings.chat_model)
    mode = resolve_engine_mode(requested, chat_available=available)
    print(f"Matching '{course_name}' against framework #{framework_id} in {mode} mode...")

    chat_client = None
    if mode == "thorough":
        chat_client = make_chat_client(settings)
    try:
        written = match_course(conn, course_id=course.id, framework_id=framework_id,
                               engine_mode=mode, settings=settings, chat_client=chat_client)
    finally:
        if chat_client is not None:
            chat_client.close()

    summary = summarize_suggestions(dao.list_suggestions_for_course(conn, course.id))
    print(f"Wrote {written} new suggestions. All suggestions for the course: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
