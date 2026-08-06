# Packaging & First-Run Implementation Plan (Plan 9 — final)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the repo into something a non-technical colleague can start up: `./setup` once, `./run` thereafter, with the app itself explaining what's wrong when something isn't ready.

**Architecture:** A pure `app/environment.py` reports readiness (framework loaded? provider reachable? model present?) — testable, no side effects. The web app renders that as a friendly banner, so problems are visible in the UI rather than in a traceback. `setup` is a shell script that automates only what's safe and **prints exact commands for anything requiring an install** — it never downloads and executes a remote installer on the user's behalf. `run` polls for readiness instead of sleeping a fixed 2s (a deferred item from Plan 6).

**Packaging fix (blocker found in the Plan 8 review):** `app/corpus/import_dese.py` sets `DEFAULT_DOCX = "tests/fixtures/dese-issn.docx"` — a **cwd-relative path inside `tests/`** that the production "Import framework" button now depends on. Task 1 moves the document into the package and resolves it absolutely.

**Tech Stack:** stdlib + the existing modules. **No new dependencies.**

**Conventions:** TDD for Python; `.venv/bin/python -m pytest` (the `-q` summary is unreliable here — use `-v`/`--collect-only` to confirm counts); every commit ends with a blank line then `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

---

### Task 1: Move the framework document into the package

**Files:**
- Create: `app/corpus/data/dese-issn.docx` (moved copy)
- Modify: `app/corpus/import_dese.py`
- Test: `tests/corpus/test_framework_document.py`

- [ ] **Step 1: Write the failing test**

Create `tests/corpus/test_framework_document.py`:
```python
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
    monkeypatch.chdir(tmp_path)          # simulate launching from elsewhere
    assert len(parse_docx(DEFAULT_DOCX)) == 14
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/corpus/test_framework_document.py -v` → FAIL (path is relative / inside tests).

- [ ] **Step 3: Move the document**

```bash
mkdir -p app/corpus/data
git mv tests/fixtures/dese-issn.docx app/corpus/data/dese-issn.docx
```

- [ ] **Step 4: Resolve it absolutely** — in `app/corpus/import_dese.py`, add `from pathlib import Path` to the imports (if absent) and replace the `DEFAULT_DOCX = "tests/fixtures/dese-issn.docx"` line with:
```python
# Bundled with the package so the app works from any working directory.
DEFAULT_DOCX = str(Path(__file__).parent / "data" / "dese-issn.docx")
```

- [ ] **Step 5: Repoint the tests that used the old fixture path**

Search for the old path and update it: `grep -rn "tests/fixtures/dese-issn.docx" tests/ app/`. In each hit (expected: `tests/corpus/test_docx_parser.py`, possibly others), replace the literal string with an import of the constant:
```python
from app.corpus.import_dese import DEFAULT_DOCX
```
and use `parse_docx(DEFAULT_DOCX)` instead of `parse_docx("tests/fixtures/dese-issn.docx")`.

- [ ] **Step 6: Run — PASS**

Run: `.venv/bin/python -m pytest -v` → all pass (3 new). Confirm no remaining reference to `tests/fixtures/dese-issn.docx`.

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "fix: bundle the framework document inside the package with an absolute path"
```

---

### Task 2: Environment readiness checks

**Files:**
- Create: `app/environment.py`
- Test: `tests/test_environment.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_environment.py`:
```python
import httpx
import pytest

from app.config import Settings
from app.environment import ReadinessReport, check_readiness
from app.store.db import connect, init_schema
from app.store import dao


def _conn(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    return conn


def _ollama(models):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": m} for m in models]})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_ready_when_ollama_has_the_model_and_framework_exists(tmp_path):
    conn = _conn(tmp_path)
    dao.insert_framework(conn, name="F")
    conn.commit()
    report = check_readiness(conn, Settings(), http=_ollama(["mxbai-embed-large:latest"]))
    assert isinstance(report, ReadinessReport)
    assert report.provider_ok is True
    assert report.framework_loaded is True
    assert report.ready is True
    assert report.problems == []


def test_missing_embedding_model_is_reported_with_the_pull_command(tmp_path):
    conn = _conn(tmp_path)
    report = check_readiness(conn, Settings(), http=_ollama(["something-else"]))
    assert report.provider_ok is False
    assert any("ollama pull mxbai-embed-large" in p for p in report.problems)


def test_unreachable_ollama_is_reported_not_raised(tmp_path):
    conn = _conn(tmp_path)

    def boom(request):
        raise httpx.ConnectError("refused")

    report = check_readiness(conn, Settings(),
                             http=httpx.Client(transport=httpx.MockTransport(boom)))
    assert report.provider_ok is False
    assert any("Ollama" in p for p in report.problems)
    assert report.ready is False


def test_gemini_provider_only_needs_a_key(tmp_path):
    conn = _conn(tmp_path)
    dao.insert_framework(conn, name="F")
    conn.commit()
    ok = check_readiness(conn, Settings(provider="gemini", gemini_api_key="k"), http=None)
    assert ok.provider_ok is True and ok.ready is True

    missing = check_readiness(conn, Settings(provider="gemini"), http=None)
    assert missing.provider_ok is False
    assert any("API key" in p for p in missing.problems)


def test_missing_framework_is_reported(tmp_path):
    conn = _conn(tmp_path)
    report = check_readiness(conn, Settings(provider="gemini", gemini_api_key="k"), http=None)
    assert report.framework_loaded is False
    assert report.ready is False
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/test_environment.py -v` → FAIL.

- [ ] **Step 3: Implement** — create `app/environment.py`:
```python
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

import httpx

from app.config import Settings


@dataclass
class ReadinessReport:
    provider_ok: bool
    framework_loaded: bool
    problems: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return self.provider_ok and self.framework_loaded


def _ollama_models(host: str, http: httpx.Client | None) -> list[str] | None:
    """Model names installed in Ollama, or None if Ollama can't be reached."""
    client = http or httpx.Client(timeout=3.0)
    try:
        resp = client.get(f"{host.rstrip('/')}/api/tags")
        resp.raise_for_status()
        return [m.get("name", "") for m in resp.json().get("models", [])]
    except Exception:
        return None
    finally:
        if http is None:
            client.close()


def check_readiness(conn: sqlite3.Connection, settings: Settings,
                    http: httpx.Client | None = None) -> ReadinessReport:
    """Can the app actually do useful work right now? Never raises."""
    problems: list[str] = []

    if settings.provider == "gemini":
        provider_ok = bool(settings.gemini_api_key)
        if not provider_ok:
            problems.append(
                "Google Gemini is selected but no API key is set. "
                "Add one on the Settings page."
            )
    else:
        models = _ollama_models(settings.ollama_host, http)
        if models is None:
            provider_ok = False
            problems.append(
                "Ollama isn't running or isn't installed. Start it with `ollama serve`, "
                "install it from https://ollama.com, or switch to Google Gemini on the "
                "Settings page (no local models needed)."
            )
        else:
            wanted = settings.embedding_model
            provider_ok = any(m == wanted or m.split(":")[0] == wanted for m in models)
            if not provider_ok:
                problems.append(
                    f"The embedding model '{wanted}' isn't installed. "
                    f"Run: ollama pull {wanted}"
                )

    row = conn.execute("SELECT count(*) FROM frameworks").fetchone()
    framework_loaded = bool(row[0])
    if not framework_loaded:
        problems.append("No standards framework has been imported yet.")

    return ReadinessReport(provider_ok=provider_ok,
                           framework_loaded=framework_loaded, problems=problems)
```

- [ ] **Step 4: Run — PASS**

Run: `.venv/bin/python -m pytest tests/test_environment.py -v` → PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add app/environment.py tests/test_environment.py
git commit -m "feat: add environment readiness checks with actionable messages"
```

---

### Task 3: Surface readiness in the UI

**Files:**
- Modify: `app/web/routes.py`, `app/web/templates/home.html`, `app/web/static/app.css`
- Test: `tests/web/test_readiness_banner.py`

- [ ] **Step 1: Write failing tests**

Create `tests/web/test_readiness_banner.py`:
```python
from fastapi.testclient import TestClient

from app.config import save_settings_file
from app.main import create_app


def test_home_warns_when_gemini_selected_without_a_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini"})
    client = TestClient(create_app())
    resp = client.get("/")
    assert resp.status_code == 200
    assert "API key" in resp.text
    assert "Settings" in resp.text


def test_home_renders_even_if_readiness_cannot_be_determined(tmp_path, monkeypatch):
    # Provider is local Ollama, which is very likely NOT reachable in CI —
    # the page must still render (a banner, not a crash).
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "ollama", "ollama_host": "http://127.0.0.1:9"})
    client = TestClient(create_app())
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Ollama" in resp.text
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/web/test_readiness_banner.py -v` → FAIL.

- [ ] **Step 3: Add CSS** — append to `app/web/static/app.css`:
```css
.setup { border:1px solid #fde68a; background:#fffbeb; border-radius:12px;
  padding:12px 14px; margin:12px 0; }
.setup .lbl { font-weight:700; margin-bottom:6px; }
.setup ul { margin:6px 0 0 18px; padding:0; font-size:13px; color:#78350f; }
.setup li { margin:3px 0; }
```

- [ ] **Step 4: Wire it into `home`** — in `app/web/routes.py` add `from app.environment import check_readiness`, and in the `home` route build the report and pass it to the template. The `home` route becomes:
```python
@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    with _db() as conn:
        framework_id = _first_framework_id(conn)
        courses = dao.list_courses(conn)
        readiness = check_readiness(conn, get_settings())
        return _TEMPLATES.TemplateResponse(request, "home.html", {
            "courses": courses, "framework_id": framework_id or 0,
            "readiness": readiness,
        })
```
(If the existing `home` builds `framework_id` with an inline SQL query, replace that with `_first_framework_id(conn)`.)

- [ ] **Step 5: Render the banner** — in `app/web/templates/home.html`, insert this immediately after `<h2>Courses</h2>`:
```html
  {% if readiness and readiness.problems and readiness.provider_ok is false %}
    <div class="setup">
      <div class="lbl">Setup needed before matching will work</div>
      <ul>
        {% for problem in readiness.problems %}<li>{{ problem }}</li>{% endfor %}
      </ul>
    </div>
  {% endif %}
```

- [ ] **Step 6: Run — PASS**

Run: `.venv/bin/python -m pytest tests/web/test_readiness_banner.py -v` → PASS (2). Then the full suite → 0 failures.

- [ ] **Step 7: Commit**

```bash
git add app/web/routes.py app/web/templates/home.html app/web/static/app.css tests/web/test_readiness_banner.py
git commit -m "feat: show an actionable setup banner when the app isn't ready"
```

---

### Task 4: `setup` and improved `run`

**Files:**
- Create: `setup`
- Modify: `run`

- [ ] **Step 1: Create `setup`** (then `chmod +x setup`):
```bash
#!/usr/bin/env bash
# One-time setup for StandardsMap.
# Safety: this script never downloads-and-executes an installer for you. Anything
# that needs installing is printed as an exact command for you to run yourself.
set -uo pipefail

say()  { printf "\n\033[1m%s\033[0m\n" "$1"; }
ok()   { printf "  ✓ %s\n" "$1"; }
warn() { printf "  ! %s\n" "$1"; }

say "StandardsMap setup"

# 1. uv (Python toolchain) -------------------------------------------------
if command -v uv >/dev/null 2>&1; then
  ok "uv $(uv --version 2>/dev/null | awk '{print $2}')"
else
  warn "uv is not installed. It manages Python for this app."
  echo   "    Install it, then re-run ./setup :"
  echo   "      macOS/Linux:  curl -LsSf https://astral.sh/uv/install.sh | sh"
  echo   "      or with brew: brew install uv"
  exit 1
fi

# 2. Python dependencies ---------------------------------------------------
say "Installing Python dependencies"
if uv sync --quiet; then ok "dependencies ready"; else warn "uv sync failed"; exit 1; fi

# 3. AI provider -----------------------------------------------------------
say "AI provider"
echo "  StandardsMap can use either:"
echo "    [1] Local models via Ollama — private, offline, free (downloads ~700MB)"
echo "    [2] Google Gemini API       — no downloads, needs an API key"
printf "  Choose 1 or 2 [1]: "
read -r choice || choice=1
choice="${choice:-1}"

if [ "$choice" = "2" ]; then
  ok "Gemini selected"
  echo "    Get a key at https://aistudio.google.com/apikey"
  echo "    Then start the app and paste it on the Settings page."
  echo "    (Nothing else to install.)"
else
  if command -v ollama >/dev/null 2>&1; then
    ok "ollama installed"
    if ! curl -sf http://localhost:11434/api/tags >/dev/null 2>&1; then
      warn "Ollama isn't running — starting it"
      (ollama serve >/dev/null 2>&1 &)
      for _ in $(seq 1 20); do
        curl -sf http://localhost:11434/api/tags >/dev/null 2>&1 && break
        sleep 1
      done
    fi
    if curl -sf http://localhost:11434/api/tags 2>/dev/null | grep -q "mxbai-embed-large"; then
      ok "embedding model present"
    else
      say "Downloading the embedding model (~700MB, one time)"
      ollama pull mxbai-embed-large || warn "pull failed — run 'ollama pull mxbai-embed-large' yourself"
    fi
    echo "  Optional: for AI-verified matching, also run: ollama pull qwen2.5:7b"
  else
    warn "Ollama is not installed."
    echo   "    Install it from https://ollama.com/download , then re-run ./setup"
    echo   "    — or re-run and choose [2] to use Google Gemini instead (no install)."
  fi
fi

say "Setup complete"
echo "  Start the app with:   ./run"
echo "  Then open:            http://localhost:8000"
```

- [ ] **Step 2: Replace `run`** (keep it executable):
```bash
#!/usr/bin/env bash
# Start StandardsMap and open it in your browser.
set -uo pipefail

PORT="${PORT:-8000}"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is not installed. Run ./setup first."
  exit 1
fi

# Start Ollama if this machine uses it and it isn't already up. Harmless otherwise:
# if the app is configured for Gemini it simply never contacts Ollama.
if command -v ollama >/dev/null 2>&1 \
   && ! curl -sf http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "Starting Ollama…"
  (ollama serve >/dev/null 2>&1 &)
  for _ in $(seq 1 15); do
    curl -sf http://localhost:11434/api/tags >/dev/null 2>&1 && break
    sleep 1
  done
fi

echo "StandardsMap → http://localhost:${PORT}"
# Open the browser once the server actually answers, instead of a fixed sleep.
(
  for _ in $(seq 1 40); do
    if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
      (open "http://localhost:${PORT}" 2>/dev/null \
        || xdg-open "http://localhost:${PORT}" 2>/dev/null) || true
      break
    fi
    sleep 0.5
  done
) &

exec uv run uvicorn app.main:app --host 127.0.0.1 --port "${PORT}"
```

- [ ] **Step 3: Syntax-check both**

Run: `bash -n setup && bash -n run && echo "both parse"` → prints `both parse`.

- [ ] **Step 4: Commit**

```bash
chmod +x setup run
git add setup run
git commit -m "feat: add ./setup and make ./run wait for readiness instead of sleeping"
```

---

### Task 5: README

**Files:**
- Create: `README.md`

- [ ] **Step 1: Write `README.md`:**
```markdown
# StandardsMap

Map curricula and lesson plans to state education standards — with AI suggesting the
matches and you approving them. Runs entirely on your own machine.

Built for the Massachusetts *Information Support Services & Networking* CVTE framework,
and designed so other frameworks can be added.

## What it does

1. **Imports a standards framework** (14 standards / 339 skills, embedded for search).
2. **Ingests your curricula** — PDF and Word, including tables.
3. **Suggests mappings** with a confidence level and the exact passage as evidence:
   - ⚡ **Fast** — embeddings only.
   - 🧠 **Thorough** — an AI also confirms each match and writes a one-line reason.
4. **You review** — accept or reject, standard by standard.
5. **Shows coverage** — a standards × courses matrix, a gap list, and per-course
   coverage, exportable to **PDF, Excel, or CSV**.

## Quick start

```bash
./setup     # once — installs dependencies and helps you pick an AI provider
./run       # starts the app and opens http://localhost:8000
```

Then, in the browser: **Import framework** → **Add course** → **Upload & ingest** →
**Fast match** → **Review suggestions** → **Coverage dashboard**.

## Choosing an AI provider

| | Local (Ollama) | Google Gemini |
|---|---|---|
| Privacy | Nothing leaves your machine | Curriculum text is sent to Google |
| Cost | Free | Free tier, then paid |
| Setup | Install Ollama + ~700MB model | Paste an API key |
| Works offline | Yes | No |

**Default is local.** To use Gemini, get a key at
<https://aistudio.google.com/apikey> and paste it on the **Settings** page.

> Note: "Gemini for Education" in Google Workspace is the *assistant* inside Docs and
> Gmail — it is not an API. You need a Gemini **Developer API** key, which is a separate
> product and may need approval from your district.

Switching providers changes how text is turned into vectors, so previously imported
data can't be reused — the app will tell you if you need to start a fresh data folder.

## Where your data lives

Everything is in `data/` next to the app:

- `data/standards.db` — the database (standards, curricula, suggestions)
- `data/uploads/` — copies of the files you uploaded
- `data/settings.json` — your settings, including the API key (owner-readable only)

To back up, copy that folder. To start over, delete it. It is never committed to git.

## Troubleshooting

- **"Ollama isn't running"** — run `ollama serve`, or switch to Gemini in Settings.
- **"The embedding model isn't installed"** — run `ollama pull mxbai-embed-large`.
- **A scanned PDF shows 0 passages** — it has no text layer. This app doesn't OCR yet;
  run it through an OCR tool first.
- **Matching finds nothing** — lower the similarity floor on the Settings page.

## Advanced

The command line still works if you prefer scripting:

```bash
uv run python -m app.corpus.import_dese
uv run python -m app.ingest.ingest_cli "Course name" file.pdf
uv run python -m app.match.match_cli "Course name" 1 --mode fast
```

Settings can also come from environment variables (`SMT_PROVIDER`, `SMT_TOP_K`,
`SMT_SIM_FLOOR`, `SMT_DATA_DIR`, …), which override `data/settings.json`.

Run the tests with `uv run pytest`.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add README with quick start, provider comparison, and troubleshooting"
```

---

### Task 6: Live verification (controller)

- [ ] **Step 1:** Full suite green.
- [ ] **Step 2:** `bash -n setup && bash -n run`; run `./setup` non-interactively enough to confirm it detects uv/ollama correctly and never executes a remote installer.
- [ ] **Step 3:** With a fresh `SMT_DATA_DIR`, launch via `./run`, confirm the browser opens on a ready app, the readiness banner behaves (e.g. set provider=gemini with no key → banner appears), and the framework import still works from the relocated bundled document.

---

## Self-Review (completed)

- **Spec coverage:** the packaging blocker is fixed (framework document lives in the package, absolute path — Task 1); readiness is computed purely and surfaced as an actionable banner (Tasks 2–3); `./setup` + `./run` give the two-command story and `run` no longer guesses with a fixed sleep (Task 4); the README explains the workflow, the provider trade-off, the Gemini-for-Education caveat, where data lives, and troubleshooting (Task 5).
- **Safety:** `setup` never pipes a remote script into a shell on the user's behalf — it prints the command and exits. It only runs tools the user already has (`uv sync`, `ollama pull`).
- **Placeholder scan:** none.
- **Type consistency:** `check_readiness(conn, settings, http=None) -> ReadinessReport` is used by the `home` route; the injectable `http` client keeps the tests hermetic; `DEFAULT_DOCX` remains a `str` so existing callers are unchanged.
- **Deferred (documented, not done):** OCR for scanned PDFs; job persistence across restarts; multi-framework selection in the UI; a double-clickable app bundle; `UNIQUE` on `frameworks.name`/`courses.name`; upload size cap.
