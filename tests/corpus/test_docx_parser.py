from app.corpus.docx_parser import parse_docx


def test_only_standards_sections_are_parsed(sample_docx):
    out = parse_docx(sample_docx)
    assert [s.title for s in out] == [
        "Fundamentals of Networking",
        "Fundamentals of Cybersecurity",
    ]
    # The "Sample Performance Tasks" duplicate of Standard 7 is excluded.
    assert len(out) == 2


def test_captures_number_strand_objective_and_skills(sample_docx):
    net = parse_docx(sample_docx)[0]
    assert net.number == 7
    assert net.strand == "Technical & Integrated Academic Standards"
    assert net.objective == "Students will be able to configure small office networks."
    assert net.skills == [
        "Configure IP addressing and subnetting.",
        "Diagram a small network topology.",
    ]  # "Aligned Credentials:" and the "Skills:" label are excluded


def test_parses_real_dese_framework():
    out = parse_docx("tests/fixtures/dese-issn.docx")
    assert len(out) == 14   # 14 real standards (decoy sections excluded)
    strands = {s.strand for s in out}
    assert {
        "Health & Safety Standards",
        "Technical & Integrated Academic Standards",
        "Employability Standards",
        "Entrepreneurship Standards",
        "Digital Literacy & Computer Science Standards",
    } <= strands
    assert all("Sample Performance" not in s.strand for s in out)
    assert sum(len(s.skills) for s in out) > 100   # many skills overall
