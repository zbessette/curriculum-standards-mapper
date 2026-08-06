"""Import or re-import a framework without destroying the user's work.

Standards are matched by code. Re-importing therefore keeps the same row ids, so
every accepted or rejected suggestion still points at the right standard. Only
genuinely changed text is re-embedded, so a resync is cheap.
"""
from __future__ import annotations

import datetime as _dt
import sqlite3
from dataclasses import dataclass

from app.corpus.models import ParsedStandard
from app.embed.client import EmbeddingClient
from app.store import dao

RETIRED_PREFIX = "[retired] "


@dataclass
class SyncResult:
    framework_id: int
    created: bool = False
    added_standards: int = 0
    added_skills: int = 0
    updated_skills: int = 0
    retired_skills: int = 0

    @property
    def summary(self) -> str:
        if self.created:
            return f"Imported {self.added_standards} standards and {self.added_skills} skills."
        parts = []
        if self.added_skills:
            parts.append(f"{self.added_skills} new")
        if self.updated_skills:
            parts.append(f"{self.updated_skills} updated")
        if self.retired_skills:
            parts.append(f"{self.retired_skills} retired")
        return "Refreshed — " + (", ".join(parts) if parts else "no changes") + "."


def _parent_code(standard: ParsedStandard) -> str:
    return standard.code or f"Standard {standard.number}"


def _skill_code(standard: ParsedStandard, index: int) -> str:
    base = standard.code or str(standard.number)
    return f"{base}.{index}"


def sync_framework(conn: sqlite3.Connection, embed_client: EmbeddingClient, *,
                   name: str, source_url: str | None, version: str | None,
                   parsed: list[ParsedStandard]) -> SyncResult:
    existing = dao.find_framework_by_name(conn, name)
    stamp = _dt.datetime.now().isoformat(timespec="seconds")

    # Embed before opening the write transaction (network work stays out of the lock).
    wanted: dict[str, tuple[ParsedStandard, int | None, str]] = {}
    for standard in parsed:
        wanted[_parent_code(standard)] = (standard, None, standard.title)
        for index, skill in enumerate(standard.skills, start=1):
            wanted[_skill_code(standard, index)] = (standard, index, skill)

    if existing is None:
        with conn:
            framework_id = dao.insert_framework(conn, name=name, source_url=source_url,
                                                version=version, imported_at=stamp)
        result = SyncResult(framework_id=framework_id, created=True)
        vectors = {
            code: embed_client.embed(text)
            for code, (_s, idx, text) in wanted.items() if idx is not None
        }
        with conn:
            for standard in parsed:
                parent_id = dao.insert_standard(
                    conn, framework_id=framework_id, code=_parent_code(standard),
                    text=standard.title, strand=standard.strand, level=0, embedding=None)
                result.added_standards += 1
                for index, skill in enumerate(standard.skills, start=1):
                    dao.insert_standard(
                        conn, framework_id=framework_id,
                        code=_skill_code(standard, index), text=skill,
                        strand=standard.strand, parent_id=parent_id, level=1,
                        embedding=vectors[_skill_code(standard, index)])
                    result.added_skills += 1
        return result

    framework_id = existing.id
    result = SyncResult(framework_id=framework_id)
    current = {s.code: s for s in dao.list_standards(conn, framework_id)}

    # Only embed what is new or actually reworded.
    to_embed = {
        code: text for code, (_s, idx, text) in wanted.items()
        if idx is not None and (code not in current or current[code].text != text)
    }
    vectors = {code: embed_client.embed(text) for code, text in to_embed.items()}

    with conn:
        parent_ids: dict[str, int] = {}
        for standard in parsed:
            code = _parent_code(standard)
            row = current.get(code)
            if row is None:
                parent_ids[code] = dao.insert_standard(
                    conn, framework_id=framework_id, code=code, text=standard.title,
                    strand=standard.strand, level=0, embedding=None)
                result.added_standards += 1
            else:
                parent_ids[code] = row.id
                if row.text != standard.title:
                    dao.update_standard_text(conn, row.id, standard.title, None)

            for index, skill in enumerate(standard.skills, start=1):
                skill_code = _skill_code(standard, index)
                row = current.get(skill_code)
                if row is None:
                    dao.insert_standard(
                        conn, framework_id=framework_id, code=skill_code, text=skill,
                        strand=standard.strand, parent_id=parent_ids[code], level=1,
                        embedding=vectors[skill_code])
                    result.added_skills += 1
                elif row.text != skill:
                    dao.update_standard_text(conn, row.id, skill, vectors[skill_code])
                    result.updated_skills += 1

        # Anything no longer published upstream.
        for code, row in current.items():
            if code in wanted or row.level != 1:
                continue
            if dao.standard_is_referenced(conn, row.id):
                if not row.text.startswith(RETIRED_PREFIX):
                    dao.update_standard_text(conn, row.id,
                                             RETIRED_PREFIX + row.text, None)
                result.retired_skills += 1
            else:
                dao.delete_standard(conn, row.id)

        dao.update_framework_version(conn, framework_id, version, stamp)
    return result
