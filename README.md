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
