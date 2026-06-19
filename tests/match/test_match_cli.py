from app.store.models import Suggestion
from app.match.match_cli import summarize_suggestions


def _s(band):
    return Suggestion(id=1, course_id=1, standard_id=1, chunk_id=1, similarity=0.9,
                      verdict=None, rationale=None, confidence_band=band,
                      status="pending", engine_mode="fast")


def test_summarize_suggestions_counts_by_band():
    out = summarize_suggestions([_s("high"), _s("high"), _s("med"), _s("low")])
    assert out == {"total": 4, "high": 2, "med": 1, "low": 1}


def test_chat_model_available_true_and_false(monkeypatch):
    from app.match import match_cli

    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"models": [{"name": "qwen2.5:3b"}]}

    monkeypatch.setattr(match_cli.httpx, "get", lambda *a, **k: _Resp())
    assert match_cli._chat_model_available("http://x", "qwen2.5:3b") is True
    assert match_cli._chat_model_available("http://x", "absent") is False


def test_chat_model_available_handles_errors(monkeypatch):
    from app.match import match_cli

    def boom(*a, **k):
        raise RuntimeError("ollama down")

    monkeypatch.setattr(match_cli.httpx, "get", boom)
    assert match_cli._chat_model_available("http://x", "m") is False
