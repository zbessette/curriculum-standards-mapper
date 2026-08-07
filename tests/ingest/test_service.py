import pytest

from app.store.db import connect, init_schema
from app.store import dao
from app.embed.fake import FakeEmbeddingClient
from app.ingest.service import UnsupportedUpload, save_and_ingest


def _conn(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    return conn


def test_saves_file_and_ingests_it(tmp_path, text_pdf):
    conn = _conn(tmp_path)
    course_id = dao.insert_course(conn, name="C")
    conn.commit()
    uploads = tmp_path / "uploads"

    document_id = save_and_ingest(
        conn, FakeEmbeddingClient(dim=8), course_id=course_id,
        filename="unit4.pdf", data=text_pdf.read_bytes(), uploads_dir=uploads,
    )

    assert (uploads / "unit4.pdf").exists()
    assert len(dao.list_chunks(conn, document_id)) == 2
    assert dao.get_document(conn, document_id).filename == "unit4.pdf"


def test_rejects_unsupported_extension(tmp_path):
    conn = _conn(tmp_path)
    course_id = dao.insert_course(conn, name="C")
    conn.commit()
    with pytest.raises(UnsupportedUpload):
        save_and_ingest(conn, FakeEmbeddingClient(dim=8), course_id=course_id,
                        filename="notes.txt", data=b"hello",
                        uploads_dir=tmp_path / "uploads")


def test_duplicate_filenames_do_not_overwrite(tmp_path, text_pdf, lesson_docx):
    conn = _conn(tmp_path)
    course_id = dao.insert_course(conn, name="C")
    conn.commit()
    uploads = tmp_path / "uploads"
    save_and_ingest(conn, FakeEmbeddingClient(dim=8), course_id=course_id,
                    filename="same.pdf", data=text_pdf.read_bytes(), uploads_dir=uploads)
    save_and_ingest(conn, FakeEmbeddingClient(dim=8), course_id=course_id,
                    filename="same.pdf", data=lesson_docx.read_bytes(), uploads_dir=uploads)
    assert len(list(uploads.glob("same*"))) == 2


def test_sanitizes_path_traversal_in_filename(tmp_path, text_pdf):
    conn = _conn(tmp_path)
    course_id = dao.insert_course(conn, name="C")
    conn.commit()
    uploads = tmp_path / "uploads"
    save_and_ingest(conn, FakeEmbeddingClient(dim=8), course_id=course_id,
                    filename="../../evil.pdf", data=text_pdf.read_bytes(),
                    uploads_dir=uploads)
    assert not (tmp_path.parent / "evil.pdf").exists()
    assert list(uploads.glob("*.pdf"))


def test_dot_only_filenames_are_replaced(tmp_path):
    # Sanitising moved to platform_util so Windows and POSIX share one rule;
    # tests/test_platform_util.py covers the Windows-specific cases.
    from app.platform_util import safe_filename
    assert safe_filename("..") == "upload"
    assert safe_filename(".") == "upload"
    assert safe_filename("") == "upload"
    assert safe_filename("../../real.pdf") == "real.pdf"
