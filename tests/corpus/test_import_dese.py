from app.corpus.models import ParsedStandard
from app.corpus.import_dese import summarize


def test_summarize_counts_by_strand():
    parsed = [
        ParsedStandard(number=1, title="A", strand="Health & Safety Standards",
                       skills=["x"]),
        ParsedStandard(number=7, title="B", strand="Technical & Integrated Academic Standards",
                       skills=["y", "z"]),
        ParsedStandard(number=8, title="C", strand="Technical & Integrated Academic Standards",
                       skills=["w"]),
    ]
    s = summarize(parsed)
    assert s["standards"] == 3
    assert s["skills"] == 4
    assert s["by_strand"]["Technical & Integrated Academic Standards"] == 2
    assert s["by_strand"]["Health & Safety Standards"] == 1
