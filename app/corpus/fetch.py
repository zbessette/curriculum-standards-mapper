"""Download a framework document from its publisher and parse it."""
from __future__ import annotations

from pathlib import Path

import httpx

from app.corpus.academic_parser import parse_academic_pdf
from app.corpus.catalog import FrameworkSource
from app.corpus.docx_parser import parse_docx
from app.corpus.models import ParsedStandard

# A browser-ish UA: doe.mass.edu serves differently to unknown agents.
_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# Publishers sometimes answer with HTTP 200 and an HTML page (a maintenance or
# "moved" notice) instead of the document. raise_for_status() can't see that, so
# check the payload actually looks like the file type we asked for.
_MAGIC = {".docx": b"PK", ".pdf": b"%PDF"}


class DownloadError(RuntimeError):
    pass


def download_source(source: FrameworkSource, directory: str | Path, *,
                    client: httpx.Client | None = None) -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    suffix = ".pdf" if source.kind == "academic_pdf" else ".docx"
    target = directory / f"{source.slug}{suffix}"

    owned = client is None
    client = client or httpx.Client(timeout=120.0, follow_redirects=True,
                                    headers={"User-Agent": _UA})
    try:
        response = client.get(source.url)
        response.raise_for_status()
        content = response.content
        expected = _MAGIC.get(suffix)
        if expected and not content.startswith(expected):
            looks_like_page = content.lstrip()[:15].lower().startswith((b"<!doctype", b"<html"))
            raise DownloadError(
                f"The publisher returned a web page instead of the "
                f"'{source.name}' document"
                + (" — their site may be down for maintenance. Try again later."
                   if looks_like_page else
                   " — the file may have moved or been replaced.")
            )
        target.write_bytes(content)
    except httpx.HTTPStatusError as exc:
        raise DownloadError(
            f"'{source.name}' couldn't be downloaded (the publisher returned "
            f"{exc.response.status_code}). The document may have moved."
        ) from exc
    except httpx.HTTPError as exc:
        raise DownloadError(
            f"Couldn't reach the publisher to download '{source.name}'. "
            f"Check your internet connection."
        ) from exc
    finally:
        if owned:
            client.close()
    return target


def parse_downloaded(source: FrameworkSource, path: str | Path) -> list[ParsedStandard]:
    if source.kind == "academic_pdf":
        return parse_academic_pdf(path)
    return parse_docx(path)
