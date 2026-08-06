# AI Providers + Settings Implementation Plan (Plan 7)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the AI provider a **setting** — local Ollama by default, Google Gemini opt-in — configurable from a browser Settings page, with a guard against mixing embedding models.

**Architecture:** Settings become layered: dataclass defaults → `data/settings.json` (written by the Settings page) → `SMT_*` env vars (env always wins). Two new clients (`GeminiEmbeddingClient`, `GeminiChatClient`) implement the existing `EmbeddingClient` / `ChatClient` protocols, so nothing downstream changes. A small `app/providers.py` factory replaces the three places that construct a real client. A `meta` table records which embedding model produced the stored vectors; switching providers raises a clear "re-import required" error instead of a dimension crash.

**Verified API shapes (fetched from current Google docs):**
- Embeddings: `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:embedContent`, header `x-goog-api-key`, body `{"content": {"parts": [{"text": ...}]}, "output_dimensionality": N}`. Response is `{"embeddings":[{"values":[...]}]}` on newer models and `{"embedding":{"values":[...]}}` on others — **parse both**.
- Generation: `POST https://generativelanguage.googleapis.com/v1beta/interactions`, body `{"model":..., "input": prompt, "generation_config": {"temperature": 0}, "response_format": {"type":"text","mime_type":"application/json"}}`. Text is at `output_text`.
- Defaults: `gemini-embedding-001` (text/RAG, stable), `gemini-3.5-flash-lite` (cheapest/fastest — our task is classification).

**Security rules (non-negotiable):** the API key is entered by the user, stored in `data/settings.json` with `0600` perms, **never logged**, and **never rendered back to the browser in full** (masked as `••••1234`). `data/` is already gitignored.

**Honest limitation:** the Gemini clients are unit-tested with `httpx.MockTransport` only — nobody here has a key to live-test with. Task 5's **Test connection** button is how a real key gets validated, and it must surface the raw error text so a shape mismatch is diagnosable.

**Tech Stack:** the Plan-1..6 modules, httpx (already a dep), pytest. **No new dependencies.**

**Conventions:** TDD; `uv run pytest`; every commit ends with a blank line then `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

---

### Task 1: Layered settings (file + env) and provider fields

**Files:**
- Modify: `app/config.py`
- Test: `tests/test_settings_file.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_settings_file.py`:
```python
import json
import os

from app.config import get_settings, load_settings_file, save_settings_file


def test_defaults_are_local(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    s = get_settings()
    assert s.provider == "ollama"
    assert s.gemini_api_key == ""
    assert s.gemini_embedding_model == "gemini-embedding-001"
    assert s.gemini_chat_model == "gemini-3.5-flash-lite"


def test_settings_file_is_read(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "gemini_api_key": "k123", "top_k": 9})
    s = get_settings()
    assert s.provider == "gemini"
    assert s.gemini_api_key == "k123"
    assert s.top_k == 9          # coerced to int


def test_env_overrides_file(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini"})
    monkeypatch.setenv("SMT_PROVIDER", "ollama")
    assert get_settings().provider == "ollama"


def test_save_is_private_and_roundtrips(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "gemini_api_key": "secret"})
    path = tmp_path / "settings.json"
    assert json.loads(path.read_text())["gemini_api_key"] == "secret"
    assert oct(path.stat().st_mode)[-3:] == "600"       # owner-only
    assert load_settings_file()["provider"] == "gemini"


def test_unknown_keys_in_file_are_ignored(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "bogus_key": "x"})
    s = get_settings()
    assert s.provider == "gemini"
    assert not hasattr(s, "bogus_key")


def test_corrupt_settings_file_falls_back_to_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text("{not json")
    assert get_settings().provider == "ollama"
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/test_settings_file.py -v` → FAIL (ImportError / missing fields).

- [ ] **Step 3: Implement** — replace the ENTIRE contents of `app/config.py` with:
```python
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields
from pathlib import Path

SETTINGS_FILENAME = "settings.json"


@dataclass
class Settings:
    db_path: Path = field(default_factory=lambda: Path("data") / "standards.db")
    uploads_dir: Path = field(default_factory=lambda: Path("data") / "uploads")
    # --- AI provider ---
    provider: str = "ollama"  # ollama | gemini
    ollama_host: str = "http://localhost:11434"
    embedding_model: str = "mxbai-embed-large"
    chat_model: str = "qwen2.5:7b"
    gemini_host: str = "https://generativelanguage.googleapis.com"
    gemini_api_key: str = ""
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_output_dimensionality: int = 768
    # --- matching ---
    default_engine_mode: str = "auto"  # auto | fast | thorough
    sim_high: float = 0.80
    sim_med: float = 0.68
    sim_floor: float = 0.55
    top_k: int = 5
    evidence_per_standard: int = 3
    # --- ingestion ---
    chunk_max_chars: int = 800
    chunk_overlap: int = 100


def data_dir() -> Path:
    return Path(os.environ.get("SMT_DATA_DIR", "data"))


def settings_path() -> Path:
    return data_dir() / SETTINGS_FILENAME


def load_settings_file() -> dict:
    """Read data/settings.json. Returns {} if absent or unreadable."""
    path = settings_path()
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def save_settings_file(values: dict) -> None:
    """Write data/settings.json owner-only (it may hold an API key)."""
    directory = data_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = settings_path()
    path.write_text(json.dumps(values, indent=2, sort_keys=True))
    os.chmod(path, 0o600)


def _coerce(default, raw):
    if isinstance(default, bool):
        return bool(raw)
    if isinstance(default, Path):
        return Path(raw)
    if isinstance(default, int):
        return int(raw)
    if isinstance(default, float):
        return float(raw)
    return str(raw)


_ENV_KEYS = {
    "SMT_PROVIDER": "provider",
    "SMT_OLLAMA_HOST": "ollama_host",
    "SMT_EMBEDDING_MODEL": "embedding_model",
    "SMT_CHAT_MODEL": "chat_model",
    "SMT_GEMINI_HOST": "gemini_host",
    "SMT_GEMINI_API_KEY": "gemini_api_key",
    "GEMINI_API_KEY": "gemini_api_key",
    "SMT_GEMINI_EMBEDDING_MODEL": "gemini_embedding_model",
    "SMT_GEMINI_CHAT_MODEL": "gemini_chat_model",
    "SMT_GEMINI_DIM": "gemini_output_dimensionality",
    "SMT_ENGINE_MODE": "default_engine_mode",
    "SMT_SIM_HIGH": "sim_high",
    "SMT_SIM_MED": "sim_med",
    "SMT_SIM_FLOOR": "sim_floor",
    "SMT_TOP_K": "top_k",
    "SMT_EVIDENCE_PER_STANDARD": "evidence_per_standard",
    "SMT_CHUNK_MAX_CHARS": "chunk_max_chars",
    "SMT_CHUNK_OVERLAP": "chunk_overlap",
}


def get_settings() -> Settings:
    """Build Settings: dataclass defaults -> data/settings.json -> SMT_* env vars."""
    defaults = {f.name: getattr(Settings(), f.name) for f in fields(Settings)}
    kwargs: dict = {}

    for key, raw in load_settings_file().items():
        if key in defaults:
            try:
                kwargs[key] = _coerce(defaults[key], raw)
            except (TypeError, ValueError):
                continue  # ignore a malformed value rather than fail to start

    for env_name, attr in _ENV_KEYS.items():
        raw = os.environ.get(env_name)
        if raw:
            try:
                kwargs[attr] = _coerce(defaults[attr], raw)
            except (TypeError, ValueError):
                continue

    directory = os.environ.get("SMT_DATA_DIR")
    if directory:
        kwargs["db_path"] = Path(directory) / "standards.db"
        kwargs["uploads_dir"] = Path(directory) / "uploads"

    return Settings(**kwargs)
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/test_settings_file.py tests/test_config.py -v` → PASS (6 new + the existing config tests). Then `uv run pytest -q` → 0 failures.

- [ ] **Step 5: Commit**

```bash
git add app/config.py tests/test_settings_file.py
git commit -m "feat: layered settings (defaults -> settings.json -> env) with provider fields"
```

---

### Task 2: Gemini clients

**Files:**
- Create: `app/embed/gemini.py`, `app/llm/gemini.py`
- Test: `tests/embed/test_gemini.py`, `tests/llm/test_gemini.py`

- [ ] **Step 1: Write failing tests**

Create `tests/embed/test_gemini.py`:
```python
import httpx
import pytest

from app.embed.gemini import GeminiEmbeddingClient


def _client(handler):
    return GeminiEmbeddingClient(
        model="gemini-embedding-001", api_key="k",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_sends_key_header_and_parses_plural_shape():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"embeddings": [{"values": [0.1, 0.2]}]})

    assert _client(handler).embed("hello") == [0.1, 0.2]
    assert seen["url"].endswith("/v1beta/models/gemini-embedding-001:embedContent")
    assert seen["key"] == "k"
    assert "hello" in seen["body"]
    assert "output_dimensionality" in seen["body"]


def test_parses_singular_shape():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embedding": {"values": [0.3]}})

    assert _client(handler).embed("x") == [0.3]


def test_unexpected_shape_raises_clear_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"nope": 1})

    with pytest.raises(ValueError, match="Unexpected"):
        _client(handler).embed("x")


def test_missing_api_key_raises_before_any_request():
    with pytest.raises(ValueError, match="API key"):
        GeminiEmbeddingClient(model="m", api_key="").embed("x")
```

Create `tests/llm/test_gemini.py`:
```python
import httpx
import pytest

from app.llm.gemini import GeminiChatClient


def _client(handler):
    return GeminiChatClient(
        model="gemini-3.5-flash-lite", api_key="k",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_posts_to_interactions_and_returns_output_text():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.read().decode()
        seen["key"] = request.headers.get("x-goog-api-key")
        return httpx.Response(200, json={"output_text": '{"verdict":"yes"}'})

    assert _client(handler).complete("prompt here") == '{"verdict":"yes"}'
    assert seen["url"].endswith("/v1beta/interactions")
    assert seen["key"] == "k"
    assert "prompt here" in seen["body"]
    assert "application/json" in seen["body"]   # JSON-forced response


def test_missing_output_text_raises_clear_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"steps": []})

    with pytest.raises(ValueError, match="output_text"):
        _client(handler).complete("x")


def test_missing_api_key_raises():
    with pytest.raises(ValueError, match="API key"):
        GeminiChatClient(model="m", api_key="").complete("x")
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/embed/test_gemini.py tests/llm/test_gemini.py -v` → FAIL.

- [ ] **Step 3: Implement** — create `app/embed/gemini.py`:
```python
from __future__ import annotations

import httpx

_DEFAULT_HOST = "https://generativelanguage.googleapis.com"


class GeminiEmbeddingClient:
    """Embeddings via the Gemini Developer API (satisfies EmbeddingClient)."""

    def __init__(self, model: str, api_key: str, host: str = _DEFAULT_HOST,
                 output_dimensionality: int = 768,
                 client: httpx.Client | None = None) -> None:
        self.model = model
        self.api_key = api_key
        self.host = host.rstrip("/")
        self.output_dimensionality = output_dimensionality
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=60.0)

    def embed(self, text: str) -> list[float]:
        if not self.api_key:
            raise ValueError("Gemini API key is not set (Settings -> API key).")
        resp = self._client.post(
            f"{self.host}/v1beta/models/{self.model}:embedContent",
            headers={"x-goog-api-key": self.api_key},
            json={
                "content": {"parts": [{"text": text}]},
                "output_dimensionality": self.output_dimensionality,
            },
        )
        resp.raise_for_status()
        return _extract_values(resp.json())

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "GeminiEmbeddingClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _extract_values(payload: dict) -> list[float]:
    """Response shape varies by model: {"embeddings":[{...}]} or {"embedding":{...}}."""
    if isinstance(payload.get("embeddings"), list) and payload["embeddings"]:
        return list(payload["embeddings"][0]["values"])
    if isinstance(payload.get("embedding"), dict):
        return list(payload["embedding"]["values"])
    raise ValueError(f"Unexpected Gemini embedding response keys: {sorted(payload)}")
```

Create `app/llm/gemini.py`:
```python
from __future__ import annotations

import httpx

_DEFAULT_HOST = "https://generativelanguage.googleapis.com"


class GeminiChatClient:
    """Text generation via the Gemini Interactions API (satisfies ChatClient)."""

    def __init__(self, model: str, api_key: str, host: str = _DEFAULT_HOST,
                 client: httpx.Client | None = None) -> None:
        self.model = model
        self.api_key = api_key
        self.host = host.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=120.0)

    def complete(self, prompt: str) -> str:
        if not self.api_key:
            raise ValueError("Gemini API key is not set (Settings -> API key).")
        resp = self._client.post(
            f"{self.host}/v1beta/interactions",
            headers={"x-goog-api-key": self.api_key},
            json={
                "model": self.model,
                "input": prompt,
                "generation_config": {"temperature": 0},
                "response_format": {"type": "text", "mime_type": "application/json"},
            },
        )
        resp.raise_for_status()
        body = resp.json()
        if "output_text" not in body:
            raise ValueError(
                f"Gemini response has no 'output_text'; keys were {sorted(body)}"
            )
        return body["output_text"]

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "GeminiChatClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/embed/test_gemini.py tests/llm/test_gemini.py -v` → PASS (4 + 3).

- [ ] **Step 5: Commit**

```bash
git add app/embed/gemini.py app/llm/gemini.py tests/embed/test_gemini.py tests/llm/test_gemini.py
git commit -m "feat: add Gemini embedding and chat clients (protocol-compatible)"
```

---

### Task 3: Provider factory + embedding-compatibility guard

**Files:**
- Modify: `app/store/db.py` (meta table), `app/store/dao.py` (meta DAO)
- Create: `app/providers.py`
- Test: `tests/test_providers.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_providers.py`:
```python
import pytest

from app.config import Settings
from app.store.db import connect, init_schema
from app.store import dao
from app.embed.client import OllamaEmbeddingClient
from app.embed.gemini import GeminiEmbeddingClient
from app.llm.client import OllamaChatClient
from app.llm.gemini import GeminiChatClient
from app.providers import (
    EmbeddingMismatch, embedding_signature, ensure_embedding_compatible,
    make_chat_client, make_embedding_client, record_embedding_signature,
)


def test_factory_returns_ollama_by_default():
    s = Settings()
    assert isinstance(make_embedding_client(s), OllamaEmbeddingClient)
    assert isinstance(make_chat_client(s), OllamaChatClient)


def test_factory_returns_gemini_when_selected():
    s = Settings(provider="gemini", gemini_api_key="k")
    assert isinstance(make_embedding_client(s), GeminiEmbeddingClient)
    assert isinstance(make_chat_client(s), GeminiChatClient)


def test_gemini_without_key_is_rejected_early():
    with pytest.raises(ValueError, match="API key"):
        make_embedding_client(Settings(provider="gemini", gemini_api_key=""))


def test_signature_tracks_provider_and_model():
    assert embedding_signature(Settings()) == "ollama:mxbai-embed-large"
    assert embedding_signature(Settings(provider="gemini")) == "gemini:gemini-embedding-001"


def test_compatibility_guard(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    local = Settings()
    gemini = Settings(provider="gemini", gemini_api_key="k")

    ensure_embedding_compatible(conn, local)      # nothing recorded yet -> ok
    record_embedding_signature(conn, local)
    conn.commit()
    ensure_embedding_compatible(conn, local)      # same provider -> ok

    with pytest.raises(EmbeddingMismatch) as err:
        ensure_embedding_compatible(conn, gemini)
    assert "mxbai-embed-large" in str(err.value)   # names what is stored
    assert "gemini" in str(err.value)              # and what was requested


def test_meta_dao_roundtrip(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    assert dao.get_meta(conn, "k") is None
    dao.set_meta(conn, "k", "v1")
    dao.set_meta(conn, "k", "v2")     # upsert
    conn.commit()
    assert dao.get_meta(conn, "k") == "v2"
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/test_providers.py -v` → FAIL.

- [ ] **Step 3: Add the meta table** — in `app/store/db.py`, append to the `SCHEMA` string (after the `suggestions` table / its index):
```sql

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
```

- [ ] **Step 4: Add meta DAO** — append to `app/store/dao.py`:
```python
def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
```

- [ ] **Step 5: Create `app/providers.py`:**
```python
from __future__ import annotations

import sqlite3

from app.config import Settings
from app.embed.client import OllamaEmbeddingClient
from app.embed.gemini import GeminiEmbeddingClient
from app.llm.client import OllamaChatClient
from app.llm.gemini import GeminiChatClient
from app.store import dao

_SIGNATURE_KEY = "embedding_signature"


class EmbeddingMismatch(RuntimeError):
    """Stored vectors came from a different embedding model than the current one."""

    def __init__(self, stored: str, requested: str) -> None:
        super().__init__(
            f"This database was built with embedding model '{stored}', but the current "
            f"provider is '{requested}'. Vectors from different models are not "
            f"comparable. Either switch back to '{stored}' in Settings, or start a "
            f"fresh data directory and re-import the framework and curricula."
        )
        self.stored = stored
        self.requested = requested


def make_embedding_client(settings: Settings):
    if settings.provider == "gemini":
        if not settings.gemini_api_key:
            raise ValueError("Gemini selected but no API key is set (Settings -> API key).")
        return GeminiEmbeddingClient(
            model=settings.gemini_embedding_model, api_key=settings.gemini_api_key,
            host=settings.gemini_host,
            output_dimensionality=settings.gemini_output_dimensionality,
        )
    return OllamaEmbeddingClient(model=settings.embedding_model, host=settings.ollama_host)


def make_chat_client(settings: Settings):
    if settings.provider == "gemini":
        if not settings.gemini_api_key:
            raise ValueError("Gemini selected but no API key is set (Settings -> API key).")
        return GeminiChatClient(
            model=settings.gemini_chat_model, api_key=settings.gemini_api_key,
            host=settings.gemini_host,
        )
    return OllamaChatClient(model=settings.chat_model, host=settings.ollama_host)


def embedding_signature(settings: Settings) -> str:
    if settings.provider == "gemini":
        return f"gemini:{settings.gemini_embedding_model}"
    return f"ollama:{settings.embedding_model}"


def ensure_embedding_compatible(conn: sqlite3.Connection, settings: Settings) -> None:
    """Raise EmbeddingMismatch if stored vectors came from a different model."""
    stored = dao.get_meta(conn, _SIGNATURE_KEY)
    requested = embedding_signature(settings)
    if stored is not None and stored != requested:
        raise EmbeddingMismatch(stored, requested)


def record_embedding_signature(conn: sqlite3.Connection, settings: Settings) -> None:
    dao.set_meta(conn, _SIGNATURE_KEY, embedding_signature(settings))
```

- [ ] **Step 6: Run — PASS**

Run: `uv run pytest tests/test_providers.py -v` → PASS (6 passed).

- [ ] **Step 7: Commit**

```bash
git add app/store/db.py app/store/dao.py app/providers.py tests/test_providers.py
git commit -m "feat: add provider factory, meta table, and embedding-compatibility guard"
```

---

### Task 4: Wire the three call sites to the factory

**Files:**
- Modify: `app/corpus/import_dese.py`, `app/ingest/ingest_cli.py`, `app/match/match_cli.py`
- Test: `tests/test_provider_wiring.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_provider_wiring.py`:
```python
import inspect

from app.corpus import import_dese
from app.ingest import ingest_cli
from app.match import match_cli


def test_entrypoints_use_the_provider_factory():
    for module in (import_dese, ingest_cli, match_cli):
        source = inspect.getsource(module)
        assert "make_embedding_client" in source or "make_chat_client" in source, module
        assert "OllamaEmbeddingClient(" not in source, module
        assert "OllamaChatClient(" not in source, module


def test_import_and_ingest_guard_embedding_compatibility():
    for module in (import_dese, ingest_cli):
        source = inspect.getsource(module)
        assert "ensure_embedding_compatible" in source, module
        assert "record_embedding_signature" in source, module
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/test_provider_wiring.py -v` → FAIL.

- [ ] **Step 3: Update `app/corpus/import_dese.py`**

Replace the import of `OllamaEmbeddingClient` with:
```python
from app.providers import (
    ensure_embedding_compatible, make_embedding_client, record_embedding_signature,
)
```
Then in `main`, replace the `with OllamaEmbeddingClient(...) as embed_client:` block so it reads:
```python
    conn = connect(settings.db_path)
    init_schema(conn)
    ensure_embedding_compatible(conn, settings)
    with make_embedding_client(settings) as embed_client:
        framework_id = load_framework(
            conn, embed_client,
            name=FRAMEWORK_NAME, source_url=SOURCE_URL, version=VERSION,
            parsed=parsed,
            imported_at=_dt.datetime.now().isoformat(timespec="seconds"),
        )
    with conn:
        record_embedding_signature(conn, settings)
    print(f"Imported framework #{framework_id} into {settings.db_path}")
    return 0
```

- [ ] **Step 4: Update `app/ingest/ingest_cli.py`**

Replace the `OllamaEmbeddingClient` import with:
```python
from app.providers import (
    ensure_embedding_compatible, make_embedding_client, record_embedding_signature,
)
```
Change `with OllamaEmbeddingClient(model=..., host=...) as embed_client:` to:
```python
    ensure_embedding_compatible(conn, settings)
    with make_embedding_client(settings) as embed_client:
```
and immediately after the `with` block (before `return exit_code`) add:
```python
    with conn:
        record_embedding_signature(conn, settings)
```

- [ ] **Step 5: Update `app/match/match_cli.py`**

Replace the `OllamaChatClient` import with `from app.providers import make_chat_client`.
Replace `chat_client = OllamaChatClient(model=settings.chat_model, host=settings.ollama_host)` with:
```python
        chat_client = make_chat_client(settings)
```
Also make availability detection provider-aware — replace the `available = _chat_model_available(...)` line with:
```python
    if settings.provider == "gemini":
        available = bool(settings.gemini_api_key)
    else:
        available = _chat_model_available(settings.ollama_host, settings.chat_model)
```

- [ ] **Step 6: Run — PASS**

Run: `uv run pytest tests/test_provider_wiring.py -v` → PASS (2 passed). Then `uv run pytest -q` → 0 failures.

- [ ] **Step 7: Commit**

```bash
git add app/corpus/import_dese.py app/ingest/ingest_cli.py app/match/match_cli.py tests/test_provider_wiring.py
git commit -m "refactor: entrypoints build AI clients via the provider factory, with compatibility guard"
```

---

### Task 5: Settings page (view, edit, test connection)

**Files:**
- Create: `app/web/templates/settings.html`
- Modify: `app/web/routes.py`, `app/web/templates/base.html`, `app/web/static/app.css`
- Test: `tests/web/test_settings_routes.py`

- [ ] **Step 1: Write failing tests**

Create `tests/web/test_settings_routes.py`:
```python
from fastapi.testclient import TestClient

from app.config import get_settings, save_settings_file
from app.main import create_app


def test_settings_page_renders_and_masks_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "gemini_api_key": "supersecret1234"})
    client = TestClient(create_app())
    resp = client.get("/settings")
    assert resp.status_code == 200
    assert "supersecret1234" not in resp.text     # never echo the key
    assert "1234" in resp.text                     # masked tail is fine
    assert "Gemini" in resp.text


def test_saving_settings_persists(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    resp = client.post("/settings", data={
        "provider": "gemini", "gemini_api_key": "newkey", "top_k": "7",
        "sim_floor": "0.5", "chat_model": "qwen2.5:7b",
        "embedding_model": "mxbai-embed-large",
        "gemini_embedding_model": "gemini-embedding-001",
        "gemini_chat_model": "gemini-3.5-flash-lite",
    }, follow_redirects=False)
    assert resp.status_code in (200, 303)
    s = get_settings()
    assert s.provider == "gemini" and s.gemini_api_key == "newkey" and s.top_k == 7


def test_blank_key_field_keeps_existing_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "gemini_api_key": "keepme"})
    client = TestClient(create_app())
    client.post("/settings", data={"provider": "gemini", "gemini_api_key": ""},
                follow_redirects=False)
    assert get_settings().gemini_api_key == "keepme"


def test_test_connection_reports_failure_clearly(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "gemini_api_key": "bad"})
    client = TestClient(create_app())
    resp = client.post("/settings/test")
    assert resp.status_code == 200
    assert "Gemini" in resp.text or "failed" in resp.text.lower()
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/web/test_settings_routes.py -v` → FAIL.

- [ ] **Step 3: Add CSS** — append to `app/web/static/app.css`:
```css
.form { max-width:640px; }
.field { margin:14px 0; }
.field label { display:block; font-weight:600; font-size:13px; margin-bottom:4px; }
.field input, .field select { width:100%; padding:8px 10px; border:1px solid var(--line);
  border-radius:9px; font:inherit; background:var(--panel); color:var(--ink); }
.field .hint { font-size:12px; color:var(--muted); margin-top:4px; }
.section-title { font-size:12px; text-transform:uppercase; letter-spacing:.04em;
  color:var(--muted); font-weight:700; margin:22px 0 6px; }
.notice { padding:10px 12px; border-radius:10px; margin:12px 0; font-size:13px; }
.notice.ok { background:var(--hi-bg); color:var(--hi); border:1px solid #a7f3d0; }
.notice.bad { background:#fff1f2; color:var(--rej); border:1px solid #fecdd3; }
.navlink { margin-left:14px; font-size:13px; color:var(--muted); }
```

- [ ] **Step 4: Add a nav link** — in `app/web/templates/base.html`, change the topbar block to add links after the title:
```html
  <div class="topbar">
    <div class="logo">S</div><b>StandardsMap</b>
    <span class="muted">{% block subtitle %}{% endblock %}</span>
    <a class="navlink" href="/" style="margin-left:auto">Courses</a>
    <a class="navlink" href="/settings">Settings</a>
  </div>
```

- [ ] **Step 5: Create `app/web/templates/settings.html`:**
```html
{% extends "base.html" %}
{% block subtitle %}· Settings{% endblock %}
{% block body %}
<div class="main form">
  <h2>Settings</h2>
  {% if saved %}<div class="notice ok">Settings saved.</div>{% endif %}
  {% if test_result %}
    <div class="notice {{ 'ok' if test_ok else 'bad' }}">{{ test_result }}</div>
  {% endif %}

  <form method="post" action="/settings">
    <div class="section-title">AI provider</div>
    <div class="field">
      <label for="provider">Provider</label>
      <select id="provider" name="provider">
        <option value="ollama" {% if s.provider == 'ollama' %}selected{% endif %}>Local (Ollama) — private, offline, free</option>
        <option value="gemini" {% if s.provider == 'gemini' %}selected{% endif %}>Google Gemini API — no model downloads</option>
      </select>
      <div class="hint">Local keeps every document on this machine. Gemini sends curriculum
        text to Google and needs an API key from Google AI Studio.</div>
    </div>

    <div class="section-title">Local (Ollama)</div>
    <div class="field"><label for="embedding_model">Embedding model</label>
      <input id="embedding_model" name="embedding_model" value="{{ s.embedding_model }}"></div>
    <div class="field"><label for="chat_model">Chat model (Thorough mode)</label>
      <input id="chat_model" name="chat_model" value="{{ s.chat_model }}"></div>

    <div class="section-title">Google Gemini</div>
    <div class="field"><label for="gemini_api_key">API key</label>
      <input id="gemini_api_key" name="gemini_api_key" type="password"
             placeholder="{{ masked_key or 'not set' }}" autocomplete="off">
      <div class="hint">Stored locally in data/settings.json (owner-only). Leave blank to keep
        the current key. Current: {{ masked_key or 'not set' }}</div></div>
    <div class="field"><label for="gemini_embedding_model">Gemini embedding model</label>
      <input id="gemini_embedding_model" name="gemini_embedding_model" value="{{ s.gemini_embedding_model }}"></div>
    <div class="field"><label for="gemini_chat_model">Gemini chat model</label>
      <input id="gemini_chat_model" name="gemini_chat_model" value="{{ s.gemini_chat_model }}"></div>

    <div class="section-title">Matching</div>
    <div class="field"><label for="sim_floor">Similarity floor (ignore matches below)</label>
      <input id="sim_floor" name="sim_floor" value="{{ s.sim_floor }}"></div>
    <div class="field"><label for="top_k">Candidates per passage</label>
      <input id="top_k" name="top_k" value="{{ s.top_k }}"></div>

    <div class="actions">
      <button class="btn accept" type="submit">Save settings</button>
      <button class="btn" type="submit" formaction="/settings/test" formmethod="post">Test connection</button>
    </div>
  </form>

  <p class="hint" style="margin-top:18px">Embeddings are currently
    <b>{{ signature }}</b>. Changing the embedding model means existing vectors can't be
    compared — you'd need to re-import into a fresh data folder.</p>
</div>
{% endblock %}
```

- [ ] **Step 6: Add routes** — in `app/web/routes.py` add imports:
```python
from fastapi import Form
from app.config import get_settings, load_settings_file, save_settings_file
from app.providers import embedding_signature, make_embedding_client
```
(`get_settings` may already be imported — don't duplicate it.) Then add:
```python
_SETTING_FIELDS = (
    "provider", "embedding_model", "chat_model",
    "gemini_embedding_model", "gemini_chat_model", "sim_floor", "top_k",
)


def _masked_key(key: str) -> str:
    return f"••••{key[-4:]}" if len(key) >= 4 else ("••••" if key else "")


def _render_settings(request: Request, *, saved: bool = False,
                     test_result: str | None = None, test_ok: bool = False):
    settings = get_settings()
    return _TEMPLATES.TemplateResponse(request, "settings.html", {
        "s": settings,
        "masked_key": _masked_key(settings.gemini_api_key),
        "signature": embedding_signature(settings),
        "saved": saved, "test_result": test_result, "test_ok": test_ok,
    })


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    return _render_settings(request)


@router.post("/settings", response_class=HTMLResponse)
async def save_settings(request: Request):
    form = await request.form()
    values = load_settings_file()
    for name in _SETTING_FIELDS:
        raw = form.get(name)
        if raw not in (None, ""):
            values[name] = raw
    api_key = form.get("gemini_api_key")
    if api_key:                       # blank means "keep the existing key"
        values["gemini_api_key"] = api_key
    save_settings_file(values)
    return _render_settings(request, saved=True)


@router.post("/settings/test", response_class=HTMLResponse)
def test_connection(request: Request):
    settings = get_settings()
    try:
        client = make_embedding_client(settings)
        try:
            vector = client.embed("connection test")
        finally:
            client.close()
    except Exception as exc:  # surface the real error so a mismatch is diagnosable
        return _render_settings(
            request,
            test_result=f"{settings.provider} connection failed: {type(exc).__name__}: {exc}",
            test_ok=False,
        )
    return _render_settings(
        request,
        test_result=f"{settings.provider} OK — embedding returned {len(vector)} dimensions.",
        test_ok=True,
    )
```

- [ ] **Step 7: Run — PASS**

Run: `uv run pytest tests/web/test_settings_routes.py -v` → PASS (4 passed). Then `uv run pytest -q` → 0 failures. Report the count.

- [ ] **Step 8: Commit**

```bash
git add app/web/routes.py app/web/templates/settings.html app/web/templates/base.html app/web/static/app.css tests/web/test_settings_routes.py
git commit -m "feat: add Settings page (provider, models, thresholds, masked key, test connection)"
```

---

### Task 6: Live verification (controller)

- [ ] **Step 1:** Full suite green — `uv run pytest -q` → 0 failures.
- [ ] **Step 2:** Launch the app; open `/settings`; confirm the page renders, the provider dropdown works, the key field shows "not set", and **Test connection** with the default local provider reports OK with a dimension count (this exercises the whole factory path against real Ollama).
- [ ] **Step 3:** Confirm the existing review + coverage pages still work (regression), and screenshot Settings.
> Gemini itself stays unverified until a user supplies a key — that is exactly what Test connection is for.

---

## Self-Review (completed)

- **Spec coverage:** provider is a setting with local default and Gemini opt-in (Tasks 1–4); a browser Settings page edits it with a masked key and a Test-connection check (Task 5); mixing embedding models is caught with an actionable error rather than a numpy dimension crash (Task 3).
- **Placeholder scan:** none — all code/tests complete.
- **Type consistency:** `GeminiEmbeddingClient.embed` / `GeminiChatClient.complete` match the existing `EmbeddingClient` / `ChatClient` protocols (so `load_framework`, `ingest_document`, `verify_pair` are unchanged); both expose `close()`/context-manager like the Ollama clients; the factory returns either implementation; `Settings` gains fields only (no renames), so every existing caller keeps working.
- **Security:** key entered by the user only; stored `0600`; never logged; never echoed to the browser (masked); blank submit preserves the stored key; `data/` is gitignored.
- **Deferred to Plan 8/9:** browser-native upload/ingest/match; the setup script and first-run wizard; per-provider cost display.
