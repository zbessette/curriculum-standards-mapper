from __future__ import annotations

import json

from app.llm.client import ChatClient

_PROMPT = (
    "You are checking whether a curriculum passage addresses a learning standard.\n"
    'Respond ONLY as JSON: {{"verdict": "yes" | "partial" | "no", '
    '"rationale": "one short sentence"}}.\n\n'
    "STANDARD: {standard}\n"
    "PASSAGE: {passage}"
)


def verify_pair(chat_client: ChatClient, passage: str, standard_text: str) -> tuple[str, str]:
    """Ask the LLM whether the passage addresses the standard. Returns (verdict, rationale).

    Verdict is lowercased; on any parse failure returns ("", "")."""
    raw = chat_client.complete(_PROMPT.format(standard=standard_text, passage=passage))
    try:
        data = json.loads(raw)
        verdict = str(data.get("verdict", "")).strip().lower()
        rationale = str(data.get("rationale", "")).strip()
    except (json.JSONDecodeError, TypeError, AttributeError):
        return "", ""
    return verdict, rationale
