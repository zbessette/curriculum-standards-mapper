from app.corpus.models import ParsedStandard


def test_parsed_standard_defaults():
    s = ParsedStandard(number=7, title="Networking", strand="Tech")
    assert s.number == 7
    assert s.title == "Networking"
    assert s.strand == "Tech"
    assert s.objective == ""
    assert s.skills == []


def test_parsed_standard_skills_are_independent():
    a = ParsedStandard(number=1, title="A", strand="S")
    b = ParsedStandard(number=2, title="B", strand="S")
    a.skills.append("x")
    assert b.skills == []   # no shared mutable default
