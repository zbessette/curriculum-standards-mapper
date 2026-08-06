from __future__ import annotations

import datetime as _dt
import sys
from collections import Counter
from pathlib import Path

from app.config import get_settings
from app.corpus.docx_parser import parse_docx
from app.corpus.importer import load_framework
from app.corpus.models import ParsedStandard
from app.providers import (
    ensure_embedding_compatible, make_embedding_client, record_embedding_signature,
)
from app.store.db import connect, init_schema

FRAMEWORK_NAME = "MA Information Support Services & Networking"
SOURCE_URL = (
    "https://www.doe.mass.edu/ccte/frameworks/program/"
    "infosupport-services-networking/"
)
VERSION = "Next Generation"
# Bundled with the package so the app works from any working directory.
DEFAULT_DOCX = str(Path(__file__).parent / "data" / "dese-issn.docx")


def summarize(parsed: list[ParsedStandard]) -> dict:
    by_strand = Counter(s.strand for s in parsed)
    return {
        "standards": len(parsed),
        "skills": sum(len(s.skills) for s in parsed),
        "by_strand": dict(by_strand),
    }


def main(argv: list[str]) -> int:
    docx_path = argv[0] if argv else DEFAULT_DOCX
    settings = get_settings()

    parsed = parse_docx(docx_path)
    summary = summarize(parsed)
    print(f"Parsed {summary['standards']} standards, {summary['skills']} skills:")
    for strand, count in summary["by_strand"].items():
        print(f"  - {strand}: {count} standards")

    conn = connect(settings.db_path)
    init_schema(conn)
    ensure_embedding_compatible(conn, settings)
    with conn:
        record_embedding_signature(conn, settings)
    with make_embedding_client(settings) as embed_client:
        framework_id = load_framework(
            conn, embed_client,
            name=FRAMEWORK_NAME, source_url=SOURCE_URL, version=VERSION,
            parsed=parsed,
            imported_at=_dt.datetime.now().isoformat(timespec="seconds"),
        )
    print(f"Imported framework #{framework_id} into {settings.db_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
