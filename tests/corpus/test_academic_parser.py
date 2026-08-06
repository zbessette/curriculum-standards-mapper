import pymupdf
import pytest

from app.corpus.academic_parser import parse_academic_pdf


@pytest.fixture
def sample_pdf(tmp_path):
    """Mirrors the MA DLCS layout: band+strand header, [code] standards, numbered skills."""
    text = (
        "Massachusetts Curriculum Framework for Digital Literacy\n"
        "Kindergarten to Grade 2: Computational Thinking [CT]\n"
        "Abstraction [K-2.CT.a]\n"
        "1. List the attributes of a common object, for example a car.\n"
        "2. Describe a object by its parts.\n"
        "Algorithms [K-2.CT.b]\n"
        "1. Define an algorithm as a sequence of defined steps.\n"
        "Grades 3 to 5: Computing Systems [CS]\n"
        "Computing Devices [3-5.CS.a]\n"
        "1. Describe how computing devices work together in a network.\n"
    )
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(40, 40, 550, 780), text, fontsize=10)
    path = tmp_path / "sample.pdf"
    doc.save(str(path))
    doc.close()
    return path


def test_parses_standards_with_codes_and_titles(sample_pdf):
    parsed = parse_academic_pdf(sample_pdf)
    codes = [p.code for p in parsed]
    assert codes == ["K-2.CT.a", "K-2.CT.b", "3-5.CS.a"]
    assert parsed[0].title == "Abstraction"


def test_groups_skills_under_their_standard(sample_pdf):
    parsed = parse_academic_pdf(sample_pdf)
    assert len(parsed[0].skills) == 2
    assert "attributes of a common object" in parsed[0].skills[0]
    assert len(parsed[1].skills) == 1


def test_tracks_the_strand_from_the_section_header(sample_pdf):
    parsed = parse_academic_pdf(sample_pdf)
    assert "Computational Thinking" in parsed[0].strand
    assert "Computing Systems" in parsed[2].strand


def test_empty_document_yields_nothing(tmp_path):
    doc = pymupdf.open()
    doc.new_page()
    path = tmp_path / "blank.pdf"
    doc.save(str(path))
    doc.close()
    assert parse_academic_pdf(path) == []
