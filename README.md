# StandardsMap

Map curricula and lesson plans to state education standards. AI finds the likely
matches and shows you the evidence; **you approve every one**. Runs on your own
computer — your documents don't go anywhere unless you choose a cloud provider.

Built for the Massachusetts *Information Support Services & Networking* CVTE
framework, and designed so other frameworks can be added.

---

## Install it (about 5 minutes)

**1. Get the app.** Open Terminal and paste this:

```bash
git clone https://github.com/zbessette/curriculum-standards-mapper.git && cd curriculum-standards-mapper && ./setup
```

`./setup` checks what you're missing and tells you exactly what to install. It never
installs anything behind your back.

**2. Start it.**

```bash
./run
```

Your browser opens at <http://localhost:8000>. Leave the Terminal window open while
you use the app; press **Ctrl-C** there to stop it.

That's it. Everything else happens in the browser.

<details>
<summary><b>What you need installed first</b> (setup will tell you if something's missing)</summary>

| | Why | How |
|---|---|---|
| **git** | to download and update the app | macOS: run `git --version`, and accept the prompt to install developer tools |
| **uv** | runs the Python side | `brew install uv` — or setup prints the alternative |
| **An AI provider** | to read your documents | either **Ollama** (free, private, local — [ollama.com](https://ollama.com/download)) *or* a **Google Gemini API key** (no download) |

If you'd rather not install Ollama, choose option **[2] Gemini** during setup and paste
an API key into Settings later. Nothing else to install.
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

Or from Terminal:

```bash
./update
```

Updating never touches your data, and it refuses to run if you've made local edits to
the code, so nothing of yours gets overwritten.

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
- `data/settings.json` — your settings, including the API key if you set one
  (readable only by your user account)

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
| `./run` says uv isn't installed | Run `./setup` first. |

---

## For developers

```bash
uv run pytest                                             # 193 tests
uv run python -m app.corpus.import_dese                   # CLI equivalents
uv run python -m app.ingest.ingest_cli "Course" file.pdf
uv run python -m app.match.match_cli "Course" 1 --mode fast
```

Settings also come from environment variables (`SMT_PROVIDER`, `SMT_TOP_K`,
`SMT_SIM_FLOOR`, `SMT_DATA_DIR`, …), which override `data/settings.json`.

No web fonts, no CDN, no build step — the interface is plain HTML, CSS and HTMX, so it
works offline. Design notes and the full implementation plans are in `docs/`.
