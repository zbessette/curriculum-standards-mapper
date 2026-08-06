from pathlib import Path

from app.corpus.import_dese import DEFAULT_DOCX
from app.corpus.docx_parser import parse_docx


def test_bundled_framework_document_is_inside_the_package():
    path = Path(DEFAULT_DOCX)
    assert path.is_absolute(), "must not depend on the working directory"
    assert path.exists(), f"bundled framework document missing: {path}"
    assert "tests" not in path.parts, "production code must not read from tests/"


def test_bundled_document_parses_to_the_expected_framework():
    parsed = parse_docx(DEFAULT_DOCX)
    assert len(parsed) == 14
    assert sum(len(s.skills) for s in parsed) > 300


def test_import_works_from_any_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert len(parse_docx(DEFAULT_DOCX)) == 14
