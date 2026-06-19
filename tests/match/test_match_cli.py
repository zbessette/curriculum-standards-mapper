from app.store.models import Suggestion
from app.match.match_cli import summarize_suggestions


def _s(band):
    return Suggestion(id=1, course_id=1, standard_id=1, chunk_id=1, similarity=0.9,
                      verdict=None, rationale=None, confidence_band=band,
                      status="pending", engine_mode="fast")


def test_summarize_suggestions_counts_by_band():
    out = summarize_suggestions([_s("high"), _s("high"), _s("med"), _s("low")])
    assert out == {"total": 4, "high": 2, "med": 1, "low": 1}
