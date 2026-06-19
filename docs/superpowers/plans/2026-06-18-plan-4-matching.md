# Matching Engine Implementation Plan (Plan 4 of 6)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Match a course's ingested curriculum chunks against an imported framework's standards and write reviewable, confidence-scored **suggestions** — in two engine modes (⚡ Fast = embeddings only; 🧠 Thorough = + local-LLM verification).

**Architecture:** Standards and chunks are already embedded (Plans 2–3), so matching reads stored vectors — no re-embedding. `retrieve_candidates` builds a `NumpyVectorIndex` of leaf standards and finds each chunk's nearest standards above a floor. Fast mode bands by similarity; Thorough mode asks a local LLM (`ChatClient`) to verify each pair (yes/partial/no + one-line rationale) and bands by verdict. The matcher keeps the top-N evidence chunks per standard and stores suggestions **idempotently** — re-running refreshes only `pending` rows and never overwrites human accept/reject decisions.

**Tech Stack:** Python 3.11 (`uv`), the Plan-1/2/3 modules, Ollama chat (`/api/chat`, verified: `{model, messages, stream:false, format:"json", options:{temperature:0}}` → `message.content` is JSON), pytest.

**Conventions:** TDD; `uv run pytest`; every commit ends with a blank line then `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

---

### Task 1: Suggestion model, DAO, course-chunk query, evidence setting

**Files:**
- Modify: `app/config.py`, `app/store/models.py`, `app/store/dao.py`
- Test: `tests/store/test_dao_suggestions.py`, `tests/test_config.py`

- [ ] **Step 1: Write failing tests**

Add to `tests/test_config.py`:
```python
def test_evidence_per_standard_setting(monkeypatch):
    from app.config import get_settings
    assert get_settings().evidence_per_standard == 3
    monkeypatch.setenv("SMT_EVIDENCE_PER_STANDARD", "5")
    assert get_settings().evidence_per_standard == 5
```

Create `tests/store/test_dao_suggestions.py`:
```python
from app.store.db import connect, init_schema
from app.store import dao


def _setup(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    sid = dao.insert_standard(conn, framework_id=fid, code="1.1", text="skill", level=1)
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    chid = dao.insert_chunk(conn, document_id=did, text="passage", location="p.1",
                            embedding=[0.1] * 4)
    conn.commit()
    return conn, cid, sid, chid


def test_insert_and_list_suggestions(tmp_path):
    conn, cid, sid, chid = _setup(tmp_path)
    dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=chid,
                          similarity=0.83, verdict="yes", rationale="because",
                          confidence_band="high", status="pending", engine_mode="thorough")
    conn.commit()
    sugg = dao.list_suggestions_for_course(conn, cid)
    assert len(sugg) == 1
    assert sugg[0].standard_id == sid and sugg[0].chunk_id == chid
    assert sugg[0].confidence_band == "high" and sugg[0].status == "pending"


def test_delete_pending_preserves_decisions(tmp_path):
    conn, cid, sid, chid = _setup(tmp_path)
    dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=chid,
                          similarity=0.7, verdict=None, rationale=None,
                          confidence_band="med", status="accepted", engine_mode="fast")
    # a second pending suggestion on a different (null) chunk
    dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=None,
                          similarity=0.6, verdict=None, rationale=None,
                          confidence_band="low", status="pending", engine_mode="fast")
    conn.commit()
    removed = dao.delete_pending_suggestions_for_course(conn, cid)
    conn.commit()
    assert removed == 1
    remaining = dao.list_suggestions_for_course(conn, cid)
    assert [s.status for s in remaining] == ["accepted"]


def test_list_course_chunks_spans_documents(tmp_path):
    conn, cid, sid, chid = _setup(tmp_path)
    did2 = dao.insert_document(conn, course_id=cid, filename="g", doc_type="pdf",
                               path="/g", file_hash="h2", extract_quality="ok")
    dao.insert_chunk(conn, document_id=did2, text="p2", location="p.1", embedding=[0.2] * 4)
    conn.commit()
    chunks = dao.list_course_chunks(conn, cid)
    assert len(chunks) == 2
    assert {c.text for c in chunks} == {"passage", "p2"}
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/store/test_dao_suggestions.py tests/test_config.py::test_evidence_per_standard_setting -v` → FAIL.

- [ ] **Step 3: Add the setting** (`app/config.py`)

Add field after `chunk_overlap`:
```python
    evidence_per_standard: int = 3
```
In `get_settings()` kwargs block:
```python
    if v := os.environ.get("SMT_EVIDENCE_PER_STANDARD"):
        kwargs["evidence_per_standard"] = int(v)
```

- [ ] **Step 4: Add the `Suggestion` model** (`app/store/models.py`)

```python
@dataclass
class Suggestion:
    id: int
    course_id: int
    standard_id: int
    chunk_id: int | None
    similarity: float | None
    verdict: str | None
    rationale: str | None
    confidence_band: str | None
    status: str
    engine_mode: str | None
```

- [ ] **Step 5: Add DAO** (`app/store/dao.py`)

Update the models import to add `Suggestion`. Append:
```python
def list_course_chunks(conn: sqlite3.Connection, course_id: int) -> list[Chunk]:
    rows = conn.execute(
        "SELECT c.* FROM chunks c JOIN documents d ON c.document_id = d.id "
        "WHERE d.course_id = ? ORDER BY c.id",
        (course_id,),
    ).fetchall()
    out = []
    for r in rows:
        emb = deserialize_vector(r["embedding"]).tolist() if r["embedding"] else None
        out.append(Chunk(id=r["id"], document_id=r["document_id"], text=r["text"],
                         location=r["location"], embedding=emb))
    return out


def insert_suggestion(conn: sqlite3.Connection, *, course_id: int, standard_id: int,
                      chunk_id: int | None, similarity: float | None,
                      verdict: str | None, rationale: str | None,
                      confidence_band: str | None, status: str,
                      engine_mode: str | None) -> int:
    cur = conn.execute(
        "INSERT INTO suggestions (course_id, standard_id, chunk_id, similarity, verdict, "
        "rationale, confidence_band, status, engine_mode) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (course_id, standard_id, chunk_id, similarity, verdict, rationale,
         confidence_band, status, engine_mode),
    )
    return int(cur.lastrowid)


def delete_pending_suggestions_for_course(conn: sqlite3.Connection, course_id: int) -> int:
    cur = conn.execute(
        "DELETE FROM suggestions WHERE course_id = ? AND status = 'pending'", (course_id,)
    )
    return cur.rowcount


def _row_to_suggestion(row: sqlite3.Row) -> Suggestion:
    return Suggestion(
        id=row["id"], course_id=row["course_id"], standard_id=row["standard_id"],
        chunk_id=row["chunk_id"], similarity=row["similarity"], verdict=row["verdict"],
        rationale=row["rationale"], confidence_band=row["confidence_band"],
        status=row["status"], engine_mode=row["engine_mode"],
    )


def list_suggestions_for_course(conn: sqlite3.Connection, course_id: int) -> list[Suggestion]:
    rows = conn.execute(
        "SELECT * FROM suggestions WHERE course_id = ? ORDER BY id", (course_id,)
    ).fetchall()
    return [_row_to_suggestion(r) for r in rows]
```

- [ ] **Step 6: Run — PASS**

Run: `uv run pytest tests/store/test_dao_suggestions.py tests/test_config.py -v` → PASS (dao 3 + config 5).

- [ ] **Step 7: Commit**

```bash
git add app/config.py app/store/models.py app/store/dao.py tests/store/test_dao_suggestions.py tests/test_config.py
git commit -m "feat: add Suggestion model, suggestion DAO, course-chunk query, evidence setting"
```

---

### Task 2: Chat client (Ollama + fake)

**Files:**
- Create: `app/llm/__init__.py`, `app/llm/client.py`, `app/llm/fake.py`
- Test: `tests/llm/__init__.py`, `tests/llm/test_client.py`

- [ ] **Step 1: Write failing tests**

Create `tests/llm/__init__.py` (empty), then `tests/llm/test_client.py`:
```python
import httpx
from app.llm.client import OllamaChatClient
from app.llm.fake import FakeChatClient


def test_fake_returns_configured_response():
    c = FakeChatClient('{"verdict": "yes", "rationale": "ok"}')
    assert c.complete("anything") == '{"verdict": "yes", "rationale": "ok"}'


def test_fake_accepts_callable():
    c = FakeChatClient(lambda prompt: "PARTIAL" if "net" in prompt else "NO")
    assert c.complete("a net thing") == "PARTIAL"
    assert c.complete("other") == "NO"


def test_ollama_chat_client_parses_message_content():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        body = request.read().decode()
        assert "format" in body  # JSON-constrained
        return httpx.Response(200, json={"message": {"role": "assistant",
                                                     "content": '{"verdict":"yes"}'}})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    c = OllamaChatClient(model="qwen2.5:3b", client=http)
    assert c.complete("hi") == '{"verdict":"yes"}'
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/llm/test_client.py -v` → FAIL.

- [ ] **Step 3: Implement**

Create `app/llm/__init__.py` (empty), then `app/llm/client.py`:
```python
from __future__ import annotations

from typing import Protocol

import httpx


class ChatClient(Protocol):
    def complete(self, prompt: str) -> str: ...


class OllamaChatClient:
    def __init__(self, model: str, host: str = "http://localhost:11434",
                 client: httpx.Client | None = None) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=120.0)

    def complete(self, prompt: str) -> str:
        resp = self._client.post(
            f"{self.host}/api/chat",
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "format": "json",
                "options": {"temperature": 0},
            },
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "OllamaChatClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
```

Create `app/llm/fake.py`:
```python
from __future__ import annotations

from typing import Callable


class FakeChatClient:
    """Deterministic chat client for tests. Pass a fixed string or a callable."""

    def __init__(self, response: str | Callable[[str], str]) -> None:
        self._response = response

    def complete(self, prompt: str) -> str:
        if callable(self._response):
            return self._response(prompt)
        return self._response
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/llm/test_client.py -v` → PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add app/llm/ tests/llm/
git commit -m "feat: add ChatClient protocol, Ollama chat client, and fake"
```

---

### Task 3: Candidate retrieval + confidence bands

**Files:**
- Create: `app/match/candidates.py`, `app/match/confidence.py`
- Test: `tests/match/test_candidates.py`, `tests/match/test_confidence.py`

- [ ] **Step 1: Write failing tests**

Create `tests/match/test_candidates.py`:
```python
from app.store.models import Standard, Chunk
from app.match.candidates import retrieve_candidates, Candidate


def _std(id, vec):
    return Standard(id=id, framework_id=1, code=str(id), text=f"s{id}", level=1, embedding=vec)


def _chunk(id, vec):
    return Chunk(id=id, document_id=1, text=f"c{id}", location="p.1", embedding=vec)


def test_retrieves_nearest_standards_above_floor():
    standards = [_std(10, [1.0, 0.0]), _std(20, [0.0, 1.0])]
    chunks = [_chunk(1, [1.0, 0.05])]   # closest to standard 10
    cands = retrieve_candidates(chunks, standards, top_k=2, floor=0.5)
    top = max(cands, key=lambda c: c.similarity)
    assert top.standard_id == 10 and top.chunk_id == 1
    # standard 20 is near-orthogonal -> below floor, excluded
    assert all(c.standard_id != 20 for c in cands)


def test_skips_items_without_embeddings():
    standards = [_std(10, [1.0, 0.0]), _std(20, None)]
    chunks = [_chunk(1, [1.0, 0.0]), _chunk(2, None)]
    cands = retrieve_candidates(chunks, standards, top_k=5, floor=0.1)
    assert {(c.standard_id, c.chunk_id) for c in cands} == {(10, 1)}
```

Create `tests/match/test_confidence.py`:
```python
from app.match.confidence import band_from_similarity, band_from_verdict


def test_band_from_similarity():
    assert band_from_similarity(0.9, high=0.8, med=0.68) == "high"
    assert band_from_similarity(0.7, high=0.8, med=0.68) == "med"
    assert band_from_similarity(0.6, high=0.8, med=0.68) == "low"


def test_band_from_verdict():
    assert band_from_verdict("no", 0.99, high=0.8) is None        # dropped
    assert band_from_verdict("yes", 0.85, high=0.8) == "high"
    assert band_from_verdict("yes", 0.7, high=0.8) == "med"
    assert band_from_verdict("partial", 0.9, high=0.8) == "med"
    assert band_from_verdict("partial", 0.6, high=0.8) == "low"
    assert band_from_verdict("", 0.9, high=0.8) == "low"          # unparseable kept low
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/match/test_candidates.py tests/match/test_confidence.py -v` → FAIL.

- [ ] **Step 3: Implement**

Create `app/match/candidates.py`:
```python
from __future__ import annotations

from dataclasses import dataclass

from app.match.vector_index import NumpyVectorIndex
from app.store.models import Chunk, Standard


@dataclass
class Candidate:
    standard_id: int
    chunk_id: int
    similarity: float


def retrieve_candidates(chunks: list[Chunk], standards: list[Standard], *,
                        top_k: int, floor: float) -> list[Candidate]:
    index = NumpyVectorIndex()
    for standard in standards:
        if standard.embedding is not None:
            index.add(standard.id, standard.embedding)

    candidates: list[Candidate] = []
    for chunk in chunks:
        if chunk.embedding is None:
            continue
        for standard_id, similarity in index.search(chunk.embedding, top_k):
            if similarity >= floor:
                candidates.append(Candidate(standard_id=standard_id,
                                            chunk_id=chunk.id, similarity=similarity))
    return candidates
```

Create `app/match/confidence.py`:
```python
from __future__ import annotations


def band_from_similarity(similarity: float, *, high: float, med: float) -> str:
    if similarity >= high:
        return "high"
    if similarity >= med:
        return "med"
    return "low"


def band_from_verdict(verdict: str, similarity: float, *, high: float) -> str | None:
    """Map an LLM verdict + similarity to a confidence band. None means 'drop'."""
    value = (verdict or "").strip().lower()
    if value == "no":
        return None
    if value == "yes":
        return "high" if similarity >= high else "med"
    if value == "partial":
        return "med" if similarity >= high else "low"
    return "low"  # unknown/unparseable -> keep for human review at low confidence
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/match/test_candidates.py tests/match/test_confidence.py -v` → PASS (candidates 2 + confidence 2).

- [ ] **Step 5: Commit**

```bash
git add app/match/candidates.py app/match/confidence.py tests/match/test_candidates.py tests/match/test_confidence.py
git commit -m "feat: add candidate retrieval and confidence banding"
```

---

### Task 4: LLM verification

**Files:**
- Create: `app/match/verify.py`
- Test: `tests/match/test_verify.py`

- [ ] **Step 1: Write failing tests**

Create `tests/match/test_verify.py`:
```python
from app.llm.fake import FakeChatClient
from app.match.verify import verify_pair


def test_parses_verdict_and_rationale():
    chat = FakeChatClient('{"verdict": "Partial", "rationale": "Mentions it briefly."}')
    verdict, rationale = verify_pair(chat, "passage", "standard")
    assert verdict == "partial"               # normalized to lowercase
    assert rationale == "Mentions it briefly."


def test_includes_passage_and_standard_in_prompt():
    seen = {}

    def capture(prompt: str) -> str:
        seen["prompt"] = prompt
        return '{"verdict": "yes", "rationale": "x"}'

    verify_pair(FakeChatClient(capture), "PASSAGE_TEXT", "STANDARD_TEXT")
    assert "PASSAGE_TEXT" in seen["prompt"]
    assert "STANDARD_TEXT" in seen["prompt"]


def test_unparseable_response_yields_empty_verdict():
    verdict, rationale = verify_pair(FakeChatClient("not json at all"), "p", "s")
    assert verdict == "" and rationale == ""
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/match/test_verify.py -v` → FAIL.

- [ ] **Step 3: Implement**

Create `app/match/verify.py`:
```python
from __future__ import annotations

import json

from app.llm.client import ChatClient

_PROMPT = (
    "You are checking whether a curriculum passage addresses a learning standard.\n"
    'Respond ONLY as JSON: {{"verdict": "yes" | "partial" | "no", '
    '"rationale": "one short sentence"}}.\n\n'
    "STANDARD: {standard}\n"
    "PASSAGE: {passage}"
)


def verify_pair(chat_client: ChatClient, passage: str, standard_text: str) -> tuple[str, str]:
    """Ask the LLM whether the passage addresses the standard. Returns (verdict, rationale).

    Verdict is lowercased; on any parse failure returns ("", "")."""
    raw = chat_client.complete(_PROMPT.format(standard=standard_text, passage=passage))
    try:
        data = json.loads(raw)
        verdict = str(data.get("verdict", "")).strip().lower()
        rationale = str(data.get("rationale", "")).strip()
    except (json.JSONDecodeError, TypeError, AttributeError):
        return "", ""
    return verdict, rationale
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/match/test_verify.py -v` → PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add app/match/verify.py tests/match/test_verify.py
git commit -m "feat: add LLM pair verification with JSON parsing and fallback"
```

---

### Task 5: The matcher

**Files:**
- Create: `app/match/matcher.py`
- Test: `tests/match/test_matcher.py`

- [ ] **Step 1: Write failing tests**

Create `tests/match/test_matcher.py`:
```python
import pytest

from app.store.db import connect, init_schema
from app.store import dao
from app.llm.fake import FakeChatClient
from app.match.matcher import match_course, resolve_engine_mode


class _Settings:
    sim_high = 0.8
    sim_med = 0.68
    sim_floor = 0.5
    top_k = 5
    evidence_per_standard = 3


def _seed(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    s_net = dao.insert_standard(conn, framework_id=fid, code="1.1",
                                text="network topology", level=1, embedding=[1.0, 0.0])
    dao.insert_standard(conn, framework_id=fid, code="1.2",
                        text="cryptography", level=1, embedding=[0.0, 1.0])
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    dao.insert_chunk(conn, document_id=did, text="configure a network",
                     location="p.1", embedding=[1.0, 0.02])
    conn.commit()
    return conn, fid, cid, s_net


def test_resolve_engine_mode():
    assert resolve_engine_mode("auto", chat_available=True) == "thorough"
    assert resolve_engine_mode("auto", chat_available=False) == "fast"
    assert resolve_engine_mode("fast", chat_available=True) == "fast"


def test_fast_mode_writes_pending_suggestions_no_llm(tmp_path):
    conn, fid, cid, s_net = _seed(tmp_path)
    written = match_course(conn, course_id=cid, framework_id=fid,
                           engine_mode="fast", settings=_Settings())
    assert written == 1
    sugg = dao.list_suggestions_for_course(conn, cid)
    assert len(sugg) == 1
    assert sugg[0].standard_id == s_net and sugg[0].status == "pending"
    assert sugg[0].engine_mode == "fast"
    assert sugg[0].verdict is None and sugg[0].rationale is None
    assert sugg[0].confidence_band == "high"   # similarity ~1.0


def test_thorough_mode_uses_llm_and_drops_no(tmp_path):
    conn, fid, cid, s_net = _seed(tmp_path)
    chat = FakeChatClient('{"verdict": "no", "rationale": "unrelated"}')
    written = match_course(conn, course_id=cid, framework_id=fid,
                           engine_mode="thorough", settings=_Settings(), chat_client=chat)
    assert written == 0                         # LLM said no -> dropped
    assert dao.list_suggestions_for_course(conn, cid) == []


def test_thorough_mode_keeps_verified(tmp_path):
    conn, fid, cid, s_net = _seed(tmp_path)
    chat = FakeChatClient('{"verdict": "yes", "rationale": "Directly configures a network."}')
    match_course(conn, course_id=cid, framework_id=fid,
                 engine_mode="thorough", settings=_Settings(), chat_client=chat)
    sugg = dao.list_suggestions_for_course(conn, cid)
    assert len(sugg) == 1
    assert sugg[0].verdict == "yes"
    assert sugg[0].rationale == "Directly configures a network."
    assert sugg[0].engine_mode == "thorough"


def test_rerun_preserves_human_decisions(tmp_path):
    conn, fid, cid, s_net = _seed(tmp_path)
    match_course(conn, course_id=cid, framework_id=fid, engine_mode="fast", settings=_Settings())
    # human accepts the suggestion
    conn.execute("UPDATE suggestions SET status='accepted' WHERE course_id=?", (cid,))
    conn.commit()
    # re-run matching
    match_course(conn, course_id=cid, framework_id=fid, engine_mode="fast", settings=_Settings())
    sugg = dao.list_suggestions_for_course(conn, cid)
    statuses = [s.status for s in sugg]
    assert statuses.count("accepted") == 1      # decision preserved
    # not duplicated: the accepted (standard,chunk) pair was skipped on re-run
    assert len(sugg) == 1
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/match/test_matcher.py -v` → FAIL (ImportError).

- [ ] **Step 3: Implement**

Create `app/match/matcher.py`:
```python
from __future__ import annotations

import sqlite3
from collections import defaultdict

from app.match.candidates import retrieve_candidates
from app.match.confidence import band_from_similarity, band_from_verdict
from app.match.verify import verify_pair
from app.store import dao


def resolve_engine_mode(requested: str, *, chat_available: bool) -> str:
    if requested == "auto":
        return "thorough" if chat_available else "fast"
    return requested


def match_course(conn: sqlite3.Connection, *, course_id: int, framework_id: int,
                 engine_mode: str, settings, chat_client=None) -> int:
    """Match a course's chunks to a framework's leaf standards and store suggestions.

    Idempotent: refreshes only `pending` rows; never overwrites accept/reject decisions.
    Returns the number of suggestions written.
    """
    standards = [s for s in dao.list_standards(conn, framework_id)
                 if s.level == 1 and s.embedding is not None]
    chunks = [c for c in dao.list_course_chunks(conn, course_id) if c.embedding is not None]

    candidates = retrieve_candidates(chunks, standards,
                                     top_k=settings.top_k, floor=settings.sim_floor)

    standard_text = {s.id: s.text for s in standards}
    chunk_text = {c.id: c.text for c in chunks}

    # Build records: (standard_id, chunk_id, similarity, verdict, rationale, band)
    records: list[tuple] = []
    for cand in candidates:
        if engine_mode == "thorough":
            verdict, rationale = verify_pair(
                chat_client, chunk_text[cand.chunk_id], standard_text[cand.standard_id]
            )
            band = band_from_verdict(verdict, cand.similarity, high=settings.sim_high)
            if band is None:
                continue
            records.append((cand.standard_id, cand.chunk_id, cand.similarity,
                            verdict, rationale, band))
        else:  # fast
            band = band_from_similarity(cand.similarity, high=settings.sim_high,
                                        med=settings.sim_med)
            records.append((cand.standard_id, cand.chunk_id, cand.similarity,
                            None, None, band))

    # Keep the top-N evidence chunks per standard (by similarity).
    by_standard: dict[int, list[tuple]] = defaultdict(list)
    for record in records:
        by_standard[record[0]].append(record)
    kept: list[tuple] = []
    for standard_records in by_standard.values():
        standard_records.sort(key=lambda r: r[2], reverse=True)
        kept.extend(standard_records[: settings.evidence_per_standard])

    written = 0
    with conn:
        dao.delete_pending_suggestions_for_course(conn, course_id)
        decided = {(s.standard_id, s.chunk_id)
                   for s in dao.list_suggestions_for_course(conn, course_id)}
        for standard_id, chunk_id, similarity, verdict, rationale, band in kept:
            if (standard_id, chunk_id) in decided:
                continue  # human already accepted/rejected this exact pair
            dao.insert_suggestion(
                conn, course_id=course_id, standard_id=standard_id, chunk_id=chunk_id,
                similarity=similarity, verdict=verdict, rationale=rationale,
                confidence_band=band, status="pending", engine_mode=engine_mode,
            )
            written += 1
    return written
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/match/test_matcher.py -v` → PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add app/match/matcher.py tests/match/test_matcher.py
git commit -m "feat: add course matcher with Fast/Thorough modes and idempotent storage"
```

---

### Task 6: Match CLI + live verification

**Files:**
- Create: `app/match/match_cli.py`
- Test: `tests/match/test_match_cli.py`

- [ ] **Step 1: Write failing test (pure helpers)**

Create `tests/match/test_match_cli.py`:
```python
from app.store.models import Suggestion
from app.match.match_cli import summarize_suggestions


def _s(band):
    return Suggestion(id=1, course_id=1, standard_id=1, chunk_id=1, similarity=0.9,
                      verdict=None, rationale=None, confidence_band=band,
                      status="pending", engine_mode="fast")


def test_summarize_suggestions_counts_by_band():
    out = summarize_suggestions([_s("high"), _s("high"), _s("med"), _s("low")])
    assert out == {"total": 4, "high": 2, "med": 1, "low": 1}
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/match/test_match_cli.py -v` → FAIL.

- [ ] **Step 3: Implement**

Create `app/match/match_cli.py`:
```python
from __future__ import annotations

import sys
from collections import Counter

import httpx

from app.config import get_settings
from app.llm.client import OllamaChatClient
from app.match.matcher import match_course, resolve_engine_mode
from app.store import dao
from app.store.db import connect, init_schema
from app.store.models import Suggestion


def summarize_suggestions(suggestions: list[Suggestion]) -> dict:
    bands = Counter(s.confidence_band for s in suggestions)
    return {
        "total": len(suggestions),
        "high": bands.get("high", 0),
        "med": bands.get("med", 0),
        "low": bands.get("low", 0),
    }


def _chat_model_available(host: str, model: str) -> bool:
    try:
        resp = httpx.get(f"{host.rstrip('/')}/api/tags", timeout=5.0)
        resp.raise_for_status()
        names = {m.get("name", "") for m in resp.json().get("models", [])}
        return model in names
    except Exception:
        return False


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: python -m app.match.match_cli <course name> <framework id> "
              "[--mode auto|fast|thorough]")
        return 2

    course_name = argv[0]
    framework_id = int(argv[1])
    requested = "auto"
    if "--mode" in argv:
        requested = argv[argv.index("--mode") + 1]

    settings = get_settings()
    conn = connect(settings.db_path)
    init_schema(conn)

    course = dao.find_course_by_name(conn, course_name)
    if course is None:
        print(f"No course named {course_name!r}. Ingest curricula first.")
        return 1

    available = _chat_model_available(settings.ollama_host, settings.chat_model)
    mode = resolve_engine_mode(requested, chat_available=available)
    print(f"Matching '{course_name}' against framework #{framework_id} in {mode} mode...")

    chat_client = None
    if mode == "thorough":
        chat_client = OllamaChatClient(model=settings.chat_model, host=settings.ollama_host)
    try:
        written = match_course(conn, course_id=course.id, framework_id=framework_id,
                               engine_mode=mode, settings=settings, chat_client=chat_client)
    finally:
        if chat_client is not None:
            chat_client.close()

    summary = summarize_suggestions(dao.list_suggestions_for_course(conn, course.id))
    print(f"Wrote {written} new suggestions. Current totals: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/match/test_match_cli.py -v` → PASS (1 passed).

- [ ] **Step 5: Run the FULL suite**

Run: `uv run pytest -q` → 0 failures (~67 passed; report the actual number).

- [ ] **Step 6: Manual live verification (requires Ollama + models)**

```bash
# Fresh DB: import the framework, ingest a lesson, then match.
rm -rf /tmp/smt-match
uv run --with pymupdf python -c "
import pymupdf
d=pymupdf.open(); d.new_page().insert_text((72,72),'Students configure a small office network, assign static IP addresses, and diagram the topology. They also configure a firewall and discuss incident response.')
d.save('/tmp/match_lesson.pdf')"
SMT_DATA_DIR=/tmp/smt-match uv run python -m app.corpus.import_dese
SMT_DATA_DIR=/tmp/smt-match uv run python -m app.ingest.ingest_cli "Networking I" /tmp/match_lesson.pdf
# Fast mode (no LLM):
SMT_DATA_DIR=/tmp/smt-match uv run python -m app.match.match_cli "Networking I" 1 --mode fast
# Thorough mode (LLM verification; uses a small chat model):
SMT_DATA_DIR=/tmp/smt-match SMT_CHAT_MODEL=qwen2.5:3b uv run python -m app.match.match_cli "Networking I" 1 --mode thorough
```
Expected: Fast prints a non-zero suggestion count with a band breakdown; Thorough prints suggestions with verdicts/rationales (and may drop some the LLM rejects). Inspect a few:
```bash
SMT_DATA_DIR=/tmp/smt-match uv run python -c "
from app.store.db import connect
c=connect('/tmp/smt-match/standards.db')
for r in c.execute('SELECT standard_id, confidence_band, verdict, substr(rationale,1,60) FROM suggestions LIMIT 5'):
    print(tuple(r))"
```
> If models are unavailable, note this step pending; the automated suite covers both modes with the fake chat client.

- [ ] **Step 7: Commit**

```bash
git add app/match/match_cli.py tests/match/test_match_cli.py
git commit -m "feat: add match CLI with auto/fast/thorough mode selection"
```

---

## Self-Review (completed)

- **Spec coverage:** retrieval over stored embeddings (Task 3); Fast (similarity bands) and Thorough (LLM verify + rationale, drop "no") modes (Tasks 4–5); auto-detect mode from chat-model availability (Tasks 5–6); confidence-scored suggestions stored idempotently, preserving human accept/reject (Task 5); top-N evidence per standard (Task 5, `evidence_per_standard`). Suggestion persistence completes the Plan-1 schema's DAO.
- **Placeholder scan:** none — all code/commands complete.
- **Type consistency:** `Candidate`(standard_id, chunk_id, similarity) flows retrieval → matcher; `ChatClient.complete` used by `verify_pair` and the matcher; `Suggestion` fields match the schema columns; `dao.insert_suggestion` keyword-only; the matcher reads stored embeddings (no embed client needed). The `_Settings` test stub mirrors the real `Settings` attributes used.
- **Deferred:** the review UI to accept/reject these suggestions (Plan 5); the coverage dashboard (Plan 6); query-prefix tuning for the embedding model and threshold calibration (future).
