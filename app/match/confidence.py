from __future__ import annotations


def band_from_similarity(similarity: float, *, high: float, med: float) -> str:
    if similarity >= high:
        return "high"
    if similarity >= med:
        return "med"
    return "low"


def band_from_verdict(verdict: str, similarity: float, *, high: float) -> str | None:
    """Map an LLM verdict + similarity to a confidence band. None means 'drop'.

    An empty or unrecognised verdict (including the parse-failure sentinel "" from
    verify_pair) is treated as low confidence and kept for human review, not dropped.
    """
    value = (verdict or "").strip().lower()
    if value == "no":
        return None
    if value == "yes":
        return "high" if similarity >= high else "med"
    if value == "partial":
        return "med" if similarity >= high else "low"
    return "low"
