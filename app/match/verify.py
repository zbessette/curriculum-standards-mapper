from __future__ import annotations

import json

from app.llm.client import ChatClient

_INSTRUCTION = (
    "You are checking whether a curriculum passage addresses a learning standard.\n"
    'Respond ONLY as JSON: {"verdict": "yes" | "partial" | "no", '
    '"rationale": "one short sentence"}.\n\n'
)


def verify_pair(chat_client: ChatClient, passage: str, standard_text: str) -> tuple[str, str]:
    """Ask the LLM whether the passage addresses the standard. Returns (verdict, rationale).

    Verdict is lowercased; on any parse failure returns ("", "")."""
    prompt = f"{_INSTRUCTION}STANDARD: {standard_text}\nPASSAGE: {passage}"
    raw = chat_client.complete(prompt)
    try:
        data = json.loads(raw)
        verdict = str(data.get("verdict", "")).strip().lower()
        rationale = str(data.get("rationale", "")).strip()
    except (json.JSONDecodeError, TypeError, AttributeError):
        return "", ""
    return verdict, rationale
