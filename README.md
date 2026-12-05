# StandardsMap

[![tests](https://github.com/zbessette/curriculum-standards-mapper/actions/workflows/tests.yml/badge.svg)](https://github.com/zbessette/curriculum-standards-mapper/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Platforms](https://img.shields.io/badge/runs%20on-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

Map curricula and lesson plans to state education standards. AI finds the likely
matches and shows you the evidence; **you approve every one**. Runs on your own
computer — your documents don't go anywhere unless you choose a cloud provider.

Built for the Massachusetts *Information Support Services & Networking* CVTE
framework, and designed so other frameworks can be added.

Runs on **Windows, macOS and Linux**.

---

## How it works

```mermaid
flowchart LR
    fw["Standards framework<br/>(DESE docx / CSV)"] --> parse["Parse + sync<br/>by standard code"]
    docs["Curriculum docs<br/>(PDF / Word)"] --> chunk["Extract + chunk<br/>into passages"]
    parse --> embed["Embed<br/>Ollama (local) or Gemini"]
    chunk --> embed
    embed --> retrieve["Cosine retrieval<br/>top-k passages per standard"]
    retrieve --> fast["⚡ Fast<br/>confidence from similarity"]
    retrieve --> thorough["🧠 Thorough<br/>LLM verifies each pair<br/>and explains why"]
    fast --> review["Human review<br/>accept / reject"]
    thorough --> review
    review --> coverage["Coverage matrix + gaps<br/>PDF / Excel / CSV"]
```

- **Human in the loop by design.** The AI only suggests. Re-running a match refreshes pending suggestions and never overwrites a decision you've already made, and re-importing a framework syncs by standard code so decisions survive.
- **Pluggable providers.** Embedding and chat clients sit behind small interfaces, with a local Ollama default, a Gemini option, and fakes for tests. The vector index is a brute-force NumPy cosine index behind a protocol, so it can be swapped for a real vector store if corpora grow.
- **Graceful degradation.** ⚡ Fast mode needs only an embedding model and runs on modest laptops. 🧠 Thorough adds an LLM verification pass when a chat model is available.
- **Zero-build, offline UI.** FastAPI + Jinja + HTMX with SQLite storage: no CDN, no web fonts, no Node toolchain.
- **Tested.** 300+ pytest tests run in CI against fake providers, so no models are needed.

---

## Install it (about 5 minutes)

### Windows

**1. Get the app.** Open **Command Prompt** and paste this:

```bash
git clone https://github.com/zbessette/curriculum-standards-mapper.git && cd curriculum-standards-mapper && setup.cmd
```

No git? Download the ZIP from the green **Code** button on GitHub, unzip it, open the
folder, and double-click **`setup.cmd`**. (Installing git is worth it though — without
it the app can't update itself.)

**2. Start it.** Double-click **`run.cmd`**, or run it from Command Prompt.

### macOS / Linux

**1. Get the app.** Open Terminal and paste this:

```bash
git clone https://github.com/zbessette/curriculum-standards-mapper.git && cd curriculum-standards-mapper && ./setup
```

**2. Start it.**

```bash
./run
```

### Either way

Setup checks what you're missing and tells you exactly what to install. It never
installs anything behind your back.

Your browser then opens at <http://localhost:8000>. Leave the terminal window open
while you use the app; press **Ctrl-C** there to stop it.

That's it. Everything else happens in the browser.

<details>
<summary><b>What you need installed first</b> (setup will tell you if something's missing)</summary>

| | Why | Windows | macOS |
|---|---|---|---|
| **git** | to download and update the app | [git-scm.com/download/win](https://git-scm.com/download/win) — or use the ZIP, without self-update | run `git --version` and accept the developer-tools prompt |
| **uv** | runs the Python side | `winget install --id=astral-sh.uv -e` | `brew install uv` |
| **An AI provider** | to read your documents | **Ollama** — [OllamaSetup.exe](https://ollama.com/download/windows) *or* a **Google Gemini API key** | **Ollama** — [ollama.com](https://ollama.com/download) *or* a Gemini API key |

If you'd rather not install Ollama, choose option **[2] Gemini** during setup and paste
an API key into Settings later. Nothing else to install.

You do **not** need to install Python — uv handles that.
</details>

---

## Using it

Once it's running, the home page walks you through five steps in order:

1. **Import framework** — loads the standards (14 standards / 339 skills). Takes about a
   minute, once ever.
2. **Add course** — e.g. "Networking I".
3. **Upload & ingest** — drag in PDFs or Word files: a syllabus, unit plan, or lesson plans.
4. **Find standards** — **⚡ Fast** (seconds) or **🧠 Thorough** (slower; the AI confirms
   each match and explains why).
5. **Review** — accept or reject each suggestion. Keyboard: <kbd>A</kbd> accept,
   <kbd>R</kbd> reject, <kbd>J</kbd>/<kbd>K</kbd> to move.

Then open **Coverage** for the standards × courses matrix, the list of gaps, and
per-course coverage — exportable to **PDF, Excel, or CSV**.

There's a **Help** page inside the app explaining all of this in detail.

**Want something to test with?** `examples/intro-to-python-curriculum.pdf` is a realistic
3-page course outline included in the repo — upload it and run a match to see how it works.

---

## Keeping it up to date

In the app: **Settings → Software updates → Check for updates → Update now.** It
downloads the new version, updates dependencies, and restarts itself.

Or from a terminal — `update.cmd` on Windows, `./update` on macOS and Linux:

```bash
./update
```

Updating never touches your data, and it refuses to run if you've made local edits to
the code, so nothing of yours gets overwritten.

Self-update needs the app to have been installed with `git clone`. If you used the ZIP,
the Settings page says so and you can download a fresh ZIP any time — your `data`
folder carries over if you copy it into the new one.

---

## Choosing an AI provider

| | Local (Ollama) | Google Gemini |
|---|---|---|
| Your documents | never leave your computer | sent to Google |
| Cost | free | free tier, then paid |
| Setup | install Ollama + ~700 MB model | paste an API key |
| Works offline | yes | no |
| Speed on an older laptop | slower | fast |

**Local is the default.** To switch, get a key at
<https://aistudio.google.com/apikey> and paste it into **Settings**.

> **"But we already have Gemini at school."** The Gemini inside Google Workspace — the
> assistant in Docs, Gmail and Classroom — is built for people, not for other software to
> call. To use Gemini here you need a **Gemini Developer API key** from Google AI Studio.
> That's a separate product and your district may need to approve it.

Pick your provider **before importing**, because the two describe text differently and
their results can't be mixed. The app will warn you rather than give wrong answers.

---

## Your data

Everything lives in a `data` folder next to the app:

- `data/standards.db` — standards, your documents, and every suggestion and decision
- `data/uploads/` — copies of the files you uploaded
- `data/settings.json` — your settings, including the API key if you set one.
  On macOS and Linux it's created readable only by your user account; on Windows
  it's protected by sitting inside your own user folder.

Back up by copying that folder. Start over by deleting it. It's never uploaded to
GitHub.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Yellow "Setup needed" banner | It names what's missing. Usually: start Ollama, download a model, or add an API key. |
| An uploaded PDF shows 0 passages | It's a scan — a picture of text. This app can't read those yet; OCR it first or upload the Word original. |
| Matching finds very little | Lower the **similarity floor** in Settings. |
| 🧠 Thorough fails but ⚡ Fast works | Thorough needs a chat model too: `ollama pull qwen2.5:7b`, or point Settings at a model you already have. |
| It says uv isn't installed | Run setup first (`setup.cmd` / `./setup`). |
| **Windows:** double-clicking a script flashes a window and vanishes | Open Command Prompt in the folder and run it from there so you can read the message. |
| **Windows:** "the address is already in use" | StandardsMap is already running — open <http://localhost:8000> instead of starting a second copy. |
| **Windows:** the app never says an update is available | Only a `git clone` install can self-update; a ZIP download can't. |

---

## For developers

```bash
uv run pytest                                             # 300+ tests
uv run python -m app.corpus.import_dese                   # CLI equivalents
uv run python -m app.ingest.ingest_cli "Course" file.pdf
uv run python -m app.match.match_cli "Course" 1 --mode fast
```

Settings also come from environment variables (`SMT_PROVIDER`, `SMT_TOP_K`,
`SMT_SIM_FLOOR`, `SMT_DATA_DIR`, …), which override `data/settings.json`.

No web fonts, no CDN, no build step — the interface is plain HTML, CSS and HTMX, so it
works offline. Design notes and the full implementation plans are in `docs/`.
