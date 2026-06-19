# State Standards Mapping Tool — Design Spec

- **Date:** 2026-06-18
- **Status:** Draft for review
- **Owner:** (you)

## 1. Purpose

A **local, AI-assisted tool** that maps uploaded curricula / lesson plans to state
standards, **suggests** candidate mappings with supporting evidence for human review,
and produces a **comprehensive coverage view** (including gaps) across an array of
courses.

Mapping standards by hand is slow and arduous. This tool reads the curricula, finds
standards that plausibly fit, and presents them for quick accept/reject — turning the
job from *hunting* into *confirming*.

- **First framework:** MA Career/Vocational Technical Education — *Information Support
  Services & Networking*.
- **Built to expand** to other frameworks later with minimal effort.

## 2. Users & success criteria

- **Primary user:** a single educator / curriculum coordinator, running the tool on
  their own machine.
- **Success looks like:**
  - Reviewing suggested mappings is materially faster than mapping from scratch.
  - The coverage view and gap list are trustworthy enough to act on / share.
  - Adding a new standards framework is "add a source," not "rebuild."
  - Runs acceptably on modest hardware.

## 3. Constraints & environment

- **Single-user, fully local.** No curriculum content leaves the machine.
- **Local AI only** via Ollama (already installed). No cloud model calls at runtime.
- **Target hardware:** Apple M1 Pro / 16 GB (confirmed). Must **degrade gracefully** to
  weaker machines (see Engine Modes, §6).
- **System runtimes are old** (Python 3.9, Node 15) and must not be relied on:
  - Python is isolated via **`uv`** (installs its own 3.11+).
  - The frontend is **buildless** / uses the Tailwind **standalone CLI**, so Node is
    never required.
- **Only network access** anywhere in the system: (a) pulling Ollama models, and (b) a
  one-time fetch of public standards data. Neither involves curriculum content.

## 4. Architecture & stack

A single local Python service with a browser UI at `localhost`.

```
  ┌─ Browser UI (localhost) ──────────────────────┐
  │  Upload · Review · Coverage dashboard · Settings│
  └───────────────┬────────────────────────────────┘
                  │ HTTP (local only)
  ┌───────────────▼─── Python service ─────────────┐
  │ ingest → embed → match → store   (+ web/render) │
  └───────┬───────────────┬─────────────────────────┘
          │               │
      ┌───▼───┐       ┌────▼──────────────┐
      │Ollama │       │ SQLite (one file) │
      │(local)│       │  (numpy search)   │
      └───────┘       └───────────────────┘
```

**Stack**

| Concern | Choice | Notes |
|---|---|---|
| Language/runtime | Python 3.11+ via `uv` | Isolated from system 3.9 |
| Web server | FastAPI + Uvicorn | Serves UI + JSON/HTML fragments |
| AI runtime | Ollama | Embeddings + optional chat model |
| Embeddings | `mxbai-embed-large` (default), `nomic-embed-text` (light) | Swappable |
| Chat model (optional) | `qwen2.5:7b` or `llama3.1:8b` | Only for Thorough mode |
| Storage | SQLite (+ in-process numpy search) | One file; embeddings as float32 BLOBs; `VectorIndex` interface keeps `sqlite-vec` a drop-in later |
| PDF parsing | PyMuPDF | Text + layout |
| Word parsing | python-docx | Curricula **and** the standards `.docx` |
| OCR fallback | Tesseract (e.g. via `ocrmypdf`/`pytesseract`) | Scanned PDFs; flagged "verify" |
| Styling | Tailwind CSS (standalone CLI binary) | No Node build chain |
| Interactivity | HTMX + Alpine.js | Server-driven; single `<script>` drops |
| Launch | `./run` script | Ensures Ollama + models, starts server, opens browser |

**Modules** (each small, independently testable):

- `ingest` — files → cleaned text → located chunks
- `corpus` — load/structure standards frameworks (source-agnostic importer)
- `embed` — Ollama embeddings wrapper
- `match` — retrieval + optional LLM verification → suggestions
- `store` — SQLite data access (DAO)
- `web` — FastAPI routes + templates + review/coverage logic

Adding a new framework touches **only** `corpus`.

## 5. Data model

| Entity | Fields (essential) | Notes |
|---|---|---|
| **Framework** | id, name, source_url, version, imported_at | A standards set; add rows to expand |
| **Standard** | id, framework_id, code, text, strand, parent_id, level, embedding | Hierarchy via `parent_id`; leaves embedded |
| **Course** | id, name, created_at | A curriculum being analyzed |
| **Document** | id, course_id, filename, type, path, file_hash, extract_quality | One uploaded file |
| **Chunk** | id, document_id, text, location (page/section), embedding | Cited as evidence |
| **Suggestion** | id, course_id, standard_id, chunk_id, similarity, verdict, rationale (nullable), confidence_band, status (pending/accepted/rejected), engine_mode | Accepted = a mapping |

- **Coverage** is computed from `Suggestion` rows with `status = accepted`.
- `rationale`/`verdict` are **null in Fast mode** (no LLM); the card degrades gracefully.
- Provenance (source_url/version) is stored per framework for trust + re-import.

## 6. Matching pipeline & engine modes

**Pipeline**

1. **Ingest** — parse → clean → chunk (by heading/paragraph, size caps + light overlap),
   keeping each chunk's location.
2. **Embed** — embed each chunk (Ollama). Standards pre-embedded at framework import.
3. **Retrieve** — for each chunk, vector-search top-K nearest standards (in-process numpy, behind a `VectorIndex` interface).
4. **Verify + justify** *(Thorough mode only)* — local LLM judges each promising pair
   (yes/partial/no + one-sentence rationale), removing embedding false-positives.
5. **Store** suggestions (best evidence per course↔standard), `status = pending`.
6. **Review** — human accept/reject/change (§8).
7. **Coverage** — roll up accepted mappings → matrix + gaps + per-course.

**Engine modes** (new — addresses low-spec users):

- **⚡ Fast (embeddings-only):** skips step 4. Suggestions ranked by raw similarity;
  confidence bands derived directly from the similarity score; evidence card shows the
  matched passage + score, **no AI rationale**. Requires only the (small) embedding model
  — runs on minimal hardware, including **CPU-only**. Noisier candidate set, mitigated by
  thresholds + human review.
- **🧠 Thorough (embeddings + AI verification):** full pipeline incl. step 4. Higher
  precision + plain-language rationale. Needs a capable machine.

**Defaults & control**

- **Auto-detect:** if no chat model is available (or user opts out) → default **Fast**,
  with an inline "Enable AI verification in Settings" hint. With a chat model present
  (e.g. on the M1 Pro) → default **Thorough**.
- Configurable as a **global default** and a **per-analysis override**.
- **Configurable:** similarity thresholds, top-K per chunk, evidence kept per standard,
  embedding model, chat model, LLM temperature (low; results cached).
- Default thresholds (cosine, tunable): Fast — HIGH ≥ 0.80, MED 0.68–0.80,
  LOW 0.55–0.68, below 0.55 not suggested. Thorough — similarity floor 0.55 then band by
  LLM verdict (no → dropped).

## 7. Standards sourcing

- **Source-agnostic importer** in `corpus` emits `Standard` records
  (`code`, `text`, `strand`, `parent`, `level`).
- **Primary source:** the official **MA Career-Connected Learning** site
  (`macte.ns4ed.com`) — every MA CVTE framework in a **uniform HTML layout**, so a single
  parser unlocks the whole catalog (expansion = add a URL). Importer runs locally with a
  normal browser identity (the site anti-bots server-side fetchers); page can also be
  saved and parsed offline.
- **Fallback / cross-check:** the DESE **`.docx`** standards document (no machine-readable
  version is published).
- **One-time human verification** per framework (eyeball imported list vs. source; fix
  parse slips). Store source URL + version + import date. **Pre-embed** all leaf standards.
- Sources:
  - https://www.doe.mass.edu/ccte/frameworks/program/infosupport-services-networking/default.html
  - https://macte.ns4ed.com/information-support-services-and-networking-standards-and-skills/

## 8. UI / screens

Clean Tailwind look; one primary view at a time. (Approved mockups saved under
`.superpowers/brainstorm/`.)

- **Upload / course setup:** create a course, upload PDFs/Word docs, pick the framework,
  choose engine mode (⚡/🧠), run analysis.
- **Review (default = By Standard):**
  - **By Standard (worklist):** standards list grouped by strand with status pills
    (Covered / Suggested / Gap); selected standard shows candidate **evidence cards**
    (confidence badge, source breadcrumb + location, quoted passage, rationale *in
    Thorough mode*, Accept / Reject / Change) with keyboard shortcuts. Guarantees every
    standard is reviewed → gaps can't hide.
  - **By Document (feed):** read the curriculum; a side rail surfaces suggested standards
    per passage with quick ✓/✗. Available via toggle.
  - Cards adapt to engine mode (hide the rationale line in Fast mode).
- **Coverage dashboard:**
  - Stat cards (overall %, covered/total, gaps, courses), per-strand rollup bars.
  - Tabs: **Coverage matrix** (standards × courses; green = accepted, amber = suggested,
    dash = none; click cell → evidence), **Gaps** (flat printable list grouped by strand,
    with "no evidence" vs. "low-confidence candidates → review" near-misses and a toggle),
    **By course** (per-course coverage % against the framework + strongest strand).
  - **Export:** PDF coverage report, Excel `.xlsx` workbook (matrix + mappings + gaps as
    sheets), CSV (mappings + evidence); scope = whole framework or current view.
- **Settings:** default engine mode, embedding/chat models, thresholds, top-K.

## 9. Edge cases & error handling

- **Scanned/image PDFs:** detect missing text layer → local **OCR** fallback; flag doc
  "OCR — verify."
- **Google Docs:** v1 = export to PDF/Word; direct Drive importer is a future add.
- **Re-uploads / re-runs:** hash files, skip unchanged; **never overwrite human
  accept/reject decisions** — only add/refresh *pending* suggestions. Idempotent.
- **Garbled / empty extraction:** surface a "low extraction quality" warning, don't fail
  silently.
- **No good match:** standard correctly remains a **gap**.
- **Many-to-many:** one passage may map to several standards, and vice versa.
- **Missing chat model / constrained hardware:** auto-fall back to Fast mode with a hint.
- **LLM nondeterminism:** low temperature, cached; rationale is advisory only.

## 10. Privacy & data handling

- All data in one local **SQLite file** + a local uploads folder.
- Only network calls anywhere: pulling Ollama models + the one-time standards fetch.
  **No curriculum content is ever transmitted.**
- Backup = copy the SQLite file + uploads folder.

## 11. Testing strategy

- **Unit tests per module** with fixtures (sample PDF/docx, a saved standards HTML/docx,
  chunker, DAO).
- **Stubbed embedding + LLM** providers in tests → deterministic, no Ollama required.
- **Optional** Ollama-backed integration test (marked/skippable).
- **Golden test:** tiny fixture course + fixture standards → expected suggested mappings
  (rank-tolerant). Covers both engine modes.
- TDD where it fits.

## 12. Build phases (high level)

0. Scaffold + env (`uv`, deps, SQLite schema, Ollama health-check + model pull).
1. Standards importer (ns4ed HTML primary, `.docx` fallback) → loaded + embedded; verify
   Information Support Services & Networking.
2. Ingestion (PDF/Word → located chunks, OCR fallback) + embeddings.
3. Matching pipeline + **engine modes** (Fast / Thorough) → suggestions.
4. Review UI (By Standard default, By Document) — accept/reject/change + keyboard.
5. Coverage dashboard (matrix, gaps, by course) + exports (PDF/Excel/CSV).
6. `./run` launcher, settings, docs, polish.

*(The detailed, step-by-step implementation plan is produced next, in the planning step.)*

## 13. Out of scope (v1) — future

- Multi-user / hosted / accounts.
- Direct Google Drive import.
- Cloud-LLM escalation for hard cases (architecture leaves the door open).
- Frameworks beyond MA Information Support Services & Networking (architecture is ready;
  it's additive via `corpus`).
- Advanced analytics / learning from accept-reject history to tune thresholds.

## 14. Key decisions

- Fully **local**, single-user; no curriculum data egress.
- **Local web app** (Python + browser) over desktop app or CLI.
- **Embeddings for recall, optional LLM for verification, human decides.**
- **Two engine modes** (Fast embeddings-only / Thorough +LLM) with auto-detect default —
  supports low-spec machines.
- Default review lens = **By Standard** (coverage completeness).
- UI: **Tailwind (standalone CLI) + HTMX + Alpine**, buildless.
- Standards source: **ns4ed HTML primary, DESE `.docx` fallback**.
- **OCR** included as a flagged fallback for scanned PDFs.
- Exports: **PDF + Excel + CSV**.
