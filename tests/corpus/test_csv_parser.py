import pytest

from app.corpus.csv_parser import CsvFormatError, parse_csv


def _write(tmp_path, text):
    path = tmp_path / "standards.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_groups_skills_under_their_standard(tmp_path):
    path = _write(tmp_path, (
        "standard_code,standard,skill,strand\n"
        "7.1,Networking basics,Configure IP addressing,Technical\n"
        "7.1,Networking basics,Diagram a topology,Technical\n"
        "8.1,Security basics,Explain incident response,Technical\n"
    ))
    parsed = parse_csv(path)
    assert [p.code for p in parsed] == ["7.1", "8.1"]
    assert parsed[0].title == "Networking basics"
    assert parsed[0].skills == ["Configure IP addressing", "Diagram a topology"]
    assert parsed[0].strand == "Technical"


def test_strand_is_optional(tmp_path):
    path = _write(tmp_path, "standard_code,standard,skill\n1.1,A,do a thing\n")
    assert parse_csv(path)[0].strand == "Other"


def test_accepts_common_header_spellings(tmp_path):
    path = _write(tmp_path, "Code,Standard,Skill,Strand\n1.1,A,do a thing,S\n")
    assert parse_csv(path)[0].code == "1.1"


def test_missing_required_columns_is_a_clear_error(tmp_path):
    path = _write(tmp_path, "foo,bar\n1,2\n")
    with pytest.raises(CsvFormatError, match="standard_code"):
        parse_csv(path)


def test_blank_rows_are_skipped(tmp_path):
    path = _write(tmp_path, (
        "standard_code,standard,skill\n"
        "1.1,A,first\n"
        ",,\n"
        "1.1,A,second\n"
    ))
    assert parse_csv(path)[0].skills == ["first", "second"]
