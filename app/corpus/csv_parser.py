"""Import standards from a spreadsheet.

This is how frameworks we don't parse natively get in — another state's standards,
a district's own list, or a CASE Network export saved as CSV.

Required columns: standard_code, standard, skill.  Optional: strand.
One row per skill; repeat the standard columns for each of its skills.
"""
from __future__ import annotations

import csv
from pathlib import Path

from app.corpus.models import ParsedStandard

REQUIRED = ("standard_code", "standard", "skill")

_ALIASES = {
    "standard_code": {"standard_code", "code", "standard code", "id"},
    "standard": {"standard", "standard_text", "standard title", "title", "standard name"},
    "skill": {"skill", "skill_text", "objective", "indicator", "descriptor"},
    "strand": {"strand", "domain", "category", "cluster", "section"},
}


class CsvFormatError(ValueError):
    pass


def _map_headers(fieldnames: list[str] | None) -> dict[str, str]:
    found: dict[str, str] = {}
    for raw in fieldnames or []:
        key = (raw or "").strip().lower()
        for canonical, spellings in _ALIASES.items():
            if key in spellings:
                found.setdefault(canonical, raw)
    missing = [c for c in REQUIRED if c not in found]
    if missing:
        raise CsvFormatError(
            "This file is missing required column(s): " + ", ".join(missing)
            + ". Expected at least: standard_code, standard, skill."
        )
    return found


def parse_csv(path: str | Path) -> list[ParsedStandard]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = _map_headers(reader.fieldnames)
        order: list[str] = []
        by_code: dict[str, ParsedStandard] = {}

        for row in reader:
            code = (row.get(columns["standard_code"]) or "").strip()
            title = (row.get(columns["standard"]) or "").strip()
            skill = (row.get(columns["skill"]) or "").strip()
            if not code or not skill:
                continue
            strand = "Other"
            if "strand" in columns:
                strand = (row.get(columns["strand"]) or "").strip() or "Other"

            if code not in by_code:
                by_code[code] = ParsedStandard(
                    number=len(order) + 1, title=title or code,
                    strand=strand, code=code,
                )
                order.append(code)
            by_code[code].skills.append(skill)

    return [by_code[c] for c in order]
