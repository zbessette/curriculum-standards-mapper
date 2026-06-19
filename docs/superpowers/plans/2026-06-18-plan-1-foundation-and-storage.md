# Foundation & Storage Implementation Plan (Plan 1 of 6)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up the project skeleton and a tested storage + embedding foundation that later phases build on.

**Architecture:** A local FastAPI service backed by a single SQLite file. Embeddings are stored as float32 BLOBs and searched in-process with numpy behind a `VectorIndex` interface (so `sqlite-vec` can drop in later). All AI access goes through an `EmbeddingClient` protocol with a deterministic fake for tests, so the suite never needs Ollama.

**Tech Stack:** Python 3.11 (managed by `uv`), FastAPI + Uvicorn, httpx, numpy, SQLite (stdlib `sqlite3`), pytest.

**Conventions:**
- Run everything through `uv run ...`.
- TDD: failing test → minimal code → green → commit.
- Every commit message ends with a trailer line: `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>` (omitted from the short examples below for brevity — add it).

---

### Task 1: Project scaffold & toolchain

**Files:**
- Create: `pyproject.toml` (via `uv`)
- Create: `app/__init__.py`, `app/store/__init__.py`, `app/embed/__init__.py`, `app/match/__init__.py`
- Create: `tests/__init__.py`, `tests/test_smoke.py`
- Create: `pytest.ini`

- [ ] **Step 1: Initialize the uv project and pin Python**

Run:
```bash
uv init --name standards-mapping --python 3.11 --no-readme
rm -f main.py        # remove the sample file uv creates
```
Expected: creates `pyproject.toml` and `.python-version` (3.11). The repo already has `.gitignore` and `docs/`.

- [ ] **Step 2: Add runtime and dev dependencies**

Run:
```bash
uv add fastapi "uvicorn[standard]" httpx numpy
uv add --dev pytest
```
Expected: dependencies resolve; `uv.lock` is created/updated; a `.venv/` appears (gitignored).

- [ ] **Step 3: Create the package directories**

Create each of these as an empty file:
- `app/__init__.py`
- `app/store/__init__.py`
- `app/embed/__init__.py`
- `app/match/__init__.py`
- `tests/__init__.py`

- [ ] **Step 4: Configure pytest**

Create `pytest.ini`:
```ini
[pytest]
testpaths = tests
addopts = -q
```

- [ ] **Step 5: Write a smoke test**

Create `tests/test_smoke.py`:
```python
def test_app_package_imports():
    import app  # noqa: F401
    assert True
```

- [ ] **Step 6: Run the smoke test**

Run: `uv run pytest tests/test_smoke.py -v`
Expected: PASS (1 passed).

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "chore: scaffold uv project, package layout, and pytest"
```

---

### Task 2: Settings module

**Files:**
- Create: `app/config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_config.py`:
```python
from pathlib import Path
from app.config import Settings, get_settings


def test_defaults_are_sensible():
    s = Settings()
    assert s.ollama_host == "http://localhost:11434"
    assert s.embedding_model == "mxbai-embed-large"
    assert s.chat_model == "qwen2.5:7b"
    assert s.default_engine_mode == "auto"
    assert s.sim_floor < s.sim_med < s.sim_high <= 1.0
    assert s.top_k >= 1
    assert isinstance(s.db_path, Path)


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("SMT_EMBEDDING_MODEL", "nomic-embed-text")
    monkeypatch.setenv("SMT_TOP_K", "8")
    s = get_settings()
    assert s.embedding_model == "nomic-embed-text"
    assert s.top_k == 8
```

- [ ] **Step 2: Run it to verify failure**

Run: `uv run pytest tests/test_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.config'`.

- [ ] **Step 3: Implement the settings**

Create `app/config.py`:
```python
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(os.environ.get("SMT_DATA_DIR", "data"))


@dataclass
class Settings:
    db_path: Path = field(default_factory=lambda: DATA_DIR / "standards.db")
    uploads_dir: Path = field(default_factory=lambda: DATA_DIR / "uploads")
    ollama_host: str = "http://localhost:11434"
    embedding_model: str = "mxbai-embed-large"
    chat_model: str = "qwen2.5:7b"
    default_engine_mode: str = "auto"  # auto | fast | thorough
    sim_high: float = 0.80
    sim_med: float = 0.68
    sim_floor: float = 0.55
    top_k: int = 5


def get_settings() -> Settings:
    """Build Settings, applying SMT_* environment overrides."""
    return Settings(
        ollama_host=os.environ.get("SMT_OLLAMA_HOST", "http://localhost:11434"),
        embedding_model=os.environ.get("SMT_EMBEDDING_MODEL", "mxbai-embed-large"),
        chat_model=os.environ.get("SMT_CHAT_MODEL", "qwen2.5:7b"),
        default_engine_mode=os.environ.get("SMT_ENGINE_MODE", "auto"),
        sim_high=float(os.environ.get("SMT_SIM_HIGH", "0.80")),
        sim_med=float(os.environ.get("SMT_SIM_MED", "0.68")),
        sim_floor=float(os.environ.get("SMT_SIM_FLOOR", "0.55")),
        top_k=int(os.environ.get("SMT_TOP_K", "5")),
    )
```

- [ ] **Step 4: Run it to verify it passes**

Run: `uv run pytest tests/test_config.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add app/config.py tests/test_config.py
git commit -m "feat: add Settings with env overrides"
```

---

### Task 3: Database connection, schema & vector (de)serialization

**Files:**
- Create: `app/store/db.py`
- Test: `tests/store/__init__.py`, `tests/store/test_db.py`

- [ ] **Step 1: Write the failing test**

Create `tests/store/__init__.py` (empty), then `tests/store/test_db.py`:
```python
import numpy as np
from app.store.db import connect, init_schema, serialize_vector, deserialize_vector


def test_schema_creates_expected_tables(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    names = {r["name"] for r in rows}
    assert {
        "frameworks", "standards", "courses",
        "documents", "chunks", "suggestions",
    } <= names


def test_foreign_keys_enforced(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    import sqlite3
    try:
        conn.execute(
            "INSERT INTO standards (framework_id, code, text) VALUES (999, 'x', 'y')"
        )
        conn.commit()
        assert False, "expected FK violation"
    except sqlite3.IntegrityError:
        pass


def test_vector_roundtrip():
    vec = [0.1, 0.2, 0.3, 0.4]
    blob = serialize_vector(vec)
    out = deserialize_vector(blob)
    assert np.allclose(out, np.array(vec, dtype=np.float32))
```

- [ ] **Step 2: Run it to verify failure**

Run: `uv run pytest tests/store/test_db.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.store.db'`.

- [ ] **Step 3: Implement the db module**

Create `app/store/db.py`:
```python
from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS frameworks (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    source_url  TEXT,
    version     TEXT,
    imported_at TEXT
);

CREATE TABLE IF NOT EXISTS standards (
    id           INTEGER PRIMARY KEY,
    framework_id INTEGER NOT NULL REFERENCES frameworks(id) ON DELETE CASCADE,
    code         TEXT NOT NULL,
    text         TEXT NOT NULL,
    strand       TEXT,
    parent_id    INTEGER REFERENCES standards(id) ON DELETE SET NULL,
    level        INTEGER NOT NULL DEFAULT 0,
    embedding    BLOB
);

CREATE TABLE IF NOT EXISTS courses (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS documents (
    id              INTEGER PRIMARY KEY,
    course_id       INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    filename        TEXT NOT NULL,
    type            TEXT,
    path            TEXT,
    file_hash       TEXT,
    extract_quality TEXT
);

CREATE TABLE IF NOT EXISTS chunks (
    id          INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    text        TEXT NOT NULL,
    location    TEXT,
    embedding   BLOB
);

CREATE TABLE IF NOT EXISTS suggestions (
    id             INTEGER PRIMARY KEY,
    course_id      INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    standard_id    INTEGER NOT NULL REFERENCES standards(id) ON DELETE CASCADE,
    chunk_id       INTEGER REFERENCES chunks(id) ON DELETE SET NULL,
    similarity     REAL,
    verdict        TEXT,
    rationale      TEXT,
    confidence_band TEXT,
    status         TEXT NOT NULL DEFAULT 'pending',
    engine_mode    TEXT,
    UNIQUE(course_id, standard_id, chunk_id)
);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def serialize_vector(vec) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def deserialize_vector(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)
```

- [ ] **Step 4: Run it to verify it passes**

Run: `uv run pytest tests/store/test_db.py -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add app/store/db.py tests/store/
git commit -m "feat: add SQLite schema, connection, and vector serialization"
```

---

### Task 4: NumpyVectorIndex

**Files:**
- Create: `app/match/vector_index.py`
- Test: `tests/match/__init__.py`, `tests/match/test_vector_index.py`

- [ ] **Step 1: Write the failing test**

Create `tests/match/__init__.py` (empty), then `tests/match/test_vector_index.py`:
```python
from app.match.vector_index import NumpyVectorIndex


def test_search_ranks_by_cosine_similarity():
    idx = NumpyVectorIndex()
    idx.add(1, [1.0, 0.0])
    idx.add(2, [0.0, 1.0])
    idx.add(3, [0.9, 0.1])

    results = idx.search([1.0, 0.0], k=2)

    ids = [r[0] for r in results]
    assert ids[0] == 1            # exact match first
    assert ids[1] == 3            # near match second
    assert results[0][1] >= results[1][1]


def test_search_on_empty_index_returns_empty():
    assert NumpyVectorIndex().search([1.0, 0.0], k=5) == []
```

- [ ] **Step 2: Run it to verify failure**

Run: `uv run pytest tests/match/test_vector_index.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.match.vector_index'`.

- [ ] **Step 3: Implement the index**

Create `app/match/vector_index.py`:
```python
from __future__ import annotations

from typing import Protocol, Sequence

import numpy as np


class VectorIndex(Protocol):
    def add(self, id: int, vector: Sequence[float]) -> None: ...
    def search(self, query: Sequence[float], k: int) -> list[tuple[int, float]]: ...


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n else v


class NumpyVectorIndex:
    """Brute-force cosine index. Adequate for small corpora; swappable later."""

    def __init__(self) -> None:
        self._ids: list[int] = []
        self._mat: np.ndarray | None = None

    def add(self, id: int, vector: Sequence[float]) -> None:
        v = _unit(np.asarray(vector, dtype=np.float32))
        self._ids.append(id)
        self._mat = v[None, :] if self._mat is None else np.vstack([self._mat, v])

    def search(self, query: Sequence[float], k: int) -> list[tuple[int, float]]:
        if self._mat is None:
            return []
        q = _unit(np.asarray(query, dtype=np.float32))
        sims = self._mat @ q
        order = np.argsort(-sims)[:k]
        return [(self._ids[i], float(sims[i])) for i in order]
```

- [ ] **Step 4: Run it to verify it passes**

Run: `uv run pytest tests/match/test_vector_index.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add app/match/vector_index.py tests/match/
git commit -m "feat: add numpy brute-force VectorIndex"
```

---

### Task 5: Embedding client (protocol, fake, Ollama)

**Files:**
- Create: `app/embed/client.py`
- Create: `app/embed/fake.py`
- Test: `tests/embed/__init__.py`, `tests/embed/test_client.py`

- [ ] **Step 1: Write the failing test**

Create `tests/embed/__init__.py` (empty), then `tests/embed/test_client.py`:
```python
import httpx
from app.embed.fake import FakeEmbeddingClient
from app.embed.client import OllamaEmbeddingClient


def test_fake_is_deterministic_and_normalized():
    c = FakeEmbeddingClient(dim=8)
    a1 = c.embed("networking")
    a2 = c.embed("networking")
    b = c.embed("cybersecurity")
    assert a1 == a2                       # deterministic
    assert a1 != b                        # different inputs differ
    assert len(a1) == 8
    assert abs(sum(x * x for x in a1) - 1.0) < 1e-5   # unit length


def test_ollama_client_parses_embedding_response():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embeddings"
        return httpx.Response(200, json={"embedding": [0.1, 0.2, 0.3]})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    c = OllamaEmbeddingClient(model="mxbai-embed-large", client=http)
    assert c.embed("hello") == [0.1, 0.2, 0.3]
```

- [ ] **Step 2: Run it to verify failure**

Run: `uv run pytest tests/embed/test_client.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.embed.fake'`.

- [ ] **Step 3: Implement the protocol + Ollama client**

Create `app/embed/client.py`:
```python
from __future__ import annotations

from typing import Protocol

import httpx


class EmbeddingClient(Protocol):
    def embed(self, text: str) -> list[float]: ...


class OllamaEmbeddingClient:
    def __init__(
        self,
        model: str,
        host: str = "http://localhost:11434",
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self._client = client or httpx.Client(timeout=60.0)

    def embed(self, text: str) -> list[float]:
        resp = self._client.post(
            f"{self.host}/api/embeddings",
            json={"model": self.model, "prompt": text},
        )
        resp.raise_for_status()
        return resp.json()["embedding"]
```

- [ ] **Step 4: Implement the deterministic fake**

Create `app/embed/fake.py`:
```python
from __future__ import annotations

import hashlib
import math


class FakeEmbeddingClient:
    """Deterministic, unit-length embeddings derived from text — for tests."""

    def __init__(self, dim: int = 8) -> None:
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        vals = [digest[i % len(digest)] / 255.0 for i in range(self.dim)]
        norm = math.sqrt(sum(v * v for v in vals)) or 1.0
        return [v / norm for v in vals]
```

- [ ] **Step 5: Run it to verify it passes**

Run: `uv run pytest tests/embed/test_client.py -v`
Expected: PASS (2 passed).

- [ ] **Step 6: Commit**

```bash
git add app/embed/ tests/embed/
git commit -m "feat: add EmbeddingClient protocol, Ollama client, and fake"
```

---

### Task 6: DAO for frameworks & standards

**Files:**
- Create: `app/store/models.py`
- Create: `app/store/dao.py`
- Test: `tests/store/test_dao.py`

- [ ] **Step 1: Write the failing test**

Create `tests/store/test_dao.py`:
```python
from app.store.db import connect, init_schema
from app.store import dao
from app.embed.fake import FakeEmbeddingClient
from app.match.vector_index import NumpyVectorIndex


def _conn(tmp_path):
    c = connect(tmp_path / "t.db")
    init_schema(c)
    return c


def test_insert_and_get_framework(tmp_path):
    conn = _conn(tmp_path)
    fid = dao.insert_framework(conn, name="MA ISSN", source_url="http://x", version="2024")
    fw = dao.get_framework(conn, fid)
    assert fw.id == fid
    assert fw.name == "MA ISSN"
    assert fw.version == "2024"


def test_standards_store_embedding_and_are_searchable(tmp_path):
    conn = _conn(tmp_path)
    emb = FakeEmbeddingClient(dim=8)
    fid = dao.insert_framework(conn, name="MA ISSN")

    s1 = dao.insert_standard(
        conn, framework_id=fid, code="2.E.02", text="network topology",
        strand="Strand 2", embedding=emb.embed("network topology"),
    )
    dao.insert_standard(
        conn, framework_id=fid, code="2.F.01", text="incident response",
        strand="Strand 2", embedding=emb.embed("incident response"),
    )

    standards = dao.list_standards(conn, fid)
    assert len(standards) == 2

    idx = NumpyVectorIndex()
    for s in standards:
        idx.add(s.id, s.embedding)
    top = idx.search(emb.embed("configure a small network topology"), k=1)
    assert top[0][0] == s1   # closest standard is the topology one
```

- [ ] **Step 2: Run it to verify failure**

Run: `uv run pytest tests/store/test_dao.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.store.dao'`.

- [ ] **Step 3: Implement the dataclasses**

Create `app/store/models.py`:
```python
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Framework:
    id: int
    name: str
    source_url: str | None = None
    version: str | None = None
    imported_at: str | None = None


@dataclass
class Standard:
    id: int
    framework_id: int
    code: str
    text: str
    strand: str | None = None
    parent_id: int | None = None
    level: int = 0
    embedding: list[float] | None = None
```

- [ ] **Step 4: Implement the DAO**

Create `app/store/dao.py`:
```python
from __future__ import annotations

import sqlite3

from app.store.db import serialize_vector, deserialize_vector
from app.store.models import Framework, Standard


def insert_framework(
    conn: sqlite3.Connection,
    name: str,
    source_url: str | None = None,
    version: str | None = None,
    imported_at: str | None = None,
) -> int:
    cur = conn.execute(
        "INSERT INTO frameworks (name, source_url, version, imported_at) "
        "VALUES (?, ?, ?, ?)",
        (name, source_url, version, imported_at),
    )
    conn.commit()
    return int(cur.lastrowid)


def get_framework(conn: sqlite3.Connection, framework_id: int) -> Framework:
    row = conn.execute(
        "SELECT * FROM frameworks WHERE id = ?", (framework_id,)
    ).fetchone()
    return Framework(
        id=row["id"], name=row["name"], source_url=row["source_url"],
        version=row["version"], imported_at=row["imported_at"],
    )


def insert_standard(
    conn: sqlite3.Connection,
    framework_id: int,
    code: str,
    text: str,
    strand: str | None = None,
    parent_id: int | None = None,
    level: int = 0,
    embedding: list[float] | None = None,
) -> int:
    blob = serialize_vector(embedding) if embedding is not None else None
    cur = conn.execute(
        "INSERT INTO standards "
        "(framework_id, code, text, strand, parent_id, level, embedding) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (framework_id, code, text, strand, parent_id, level, blob),
    )
    conn.commit()
    return int(cur.lastrowid)


def _row_to_standard(row: sqlite3.Row) -> Standard:
    emb = deserialize_vector(row["embedding"]).tolist() if row["embedding"] else None
    return Standard(
        id=row["id"], framework_id=row["framework_id"], code=row["code"],
        text=row["text"], strand=row["strand"], parent_id=row["parent_id"],
        level=row["level"], embedding=emb,
    )


def list_standards(conn: sqlite3.Connection, framework_id: int) -> list[Standard]:
    rows = conn.execute(
        "SELECT * FROM standards WHERE framework_id = ? ORDER BY id", (framework_id,)
    ).fetchall()
    return [_row_to_standard(r) for r in rows]
```

- [ ] **Step 5: Run it to verify it passes**

Run: `uv run pytest tests/store/test_dao.py -v`
Expected: PASS (2 passed).

- [ ] **Step 6: Commit**

```bash
git add app/store/models.py app/store/dao.py tests/store/test_dao.py
git commit -m "feat: add framework/standard dataclasses and DAO"
```

---

### Task 7: FastAPI app skeleton, /health, and run script

**Files:**
- Create: `app/main.py`
- Create: `tests/web/__init__.py`, `tests/web/test_health.py`
- Create: `run` (executable)

- [ ] **Step 1: Write the failing test**

Create `tests/web/__init__.py` (empty), then `tests/web/test_health.py`:
```python
from fastapi.testclient import TestClient
from app.main import create_app


def test_health_ok():
    client = TestClient(create_app())
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "engine_mode" in body
```

- [ ] **Step 2: Run it to verify failure**

Run: `uv run pytest tests/web/test_health.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.main'`.

- [ ] **Step 3: Implement the app factory**

Create `app/main.py`:
```python
from __future__ import annotations

from fastapi import FastAPI

from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="StandardsMap")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "engine_mode": settings.default_engine_mode}

    return app


app = create_app()
```

- [ ] **Step 4: Run it to verify it passes**

Run: `uv run pytest tests/web/test_health.py -v`
Expected: PASS (1 passed).

- [ ] **Step 5: Run the whole suite**

Run: `uv run pytest -v`
Expected: PASS (all tests from Tasks 1–7, ~12 passed).

- [ ] **Step 6: Create the launch script**

Create `run`:
```bash
#!/usr/bin/env bash
set -euo pipefail

# Ensure Ollama is running (Thorough mode + embeddings need it).
if ! curl -sf http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "Starting Ollama..."
  (ollama serve >/dev/null 2>&1 &) || true
  sleep 2
fi

PORT="${PORT:-8000}"
echo "StandardsMap → http://localhost:${PORT}"
( sleep 1 && (open "http://localhost:${PORT}" 2>/dev/null || true) ) &
exec uv run uvicorn app.main:app --host 127.0.0.1 --port "${PORT}"
```

Then run: `chmod +x run`

- [ ] **Step 7: Manually verify the server boots**

Run: `./run`
Expected: terminal shows `StandardsMap → http://localhost:8000`; visiting `http://localhost:8000/health` returns `{"status":"ok","engine_mode":"auto"}`. Stop with Ctrl-C.

- [ ] **Step 8: Commit**

```bash
git add app/main.py tests/web/ run
git commit -m "feat: add FastAPI app skeleton, /health endpoint, and run script"
```

---

## Self-Review (completed)

- **Spec coverage (Plan 1 scope):** scaffold/env ✓, SQLite schema for all six entities ✓, vector search foundation ✓, embedding client + fake (local-only, no cloud) ✓, app skeleton + run script ✓, engine-mode default surfaced in config + /health ✓. (Importer, ingestion, matching, UI, dashboard are Plans 2–6.)
- **Placeholder scan:** none — every code/command step is complete.
- **Type consistency:** `serialize_vector`/`deserialize_vector` (db) used by `dao`; `Standard.embedding: list[float] | None` round-trips via DAO; `NumpyVectorIndex.add/search` signatures match usage in Task 6; `EmbeddingClient.embed` matches both `OllamaEmbeddingClient` and `FakeEmbeddingClient`; `create_app()` matches the test.
- **Note:** Schema defines documents/chunks/suggestions tables now; their DAO helpers arrive in Plans 3–4 where they're first needed.
