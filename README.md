<div align="center">

# Audiobook Builder

**Turn any document into an audiobook, in Bangla or English, on your own computer.**

[![CI](https://github.com/MahirHamiAbrar/AudiobookBuilder/actions/workflows/ci.yml/badge.svg)](https://github.com/MahirHamiAbrar/AudiobookBuilder/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![FastAPI](https://img.shields.io/badge/backend-FastAPI-009485)
![Frontend](https://img.shields.io/badge/frontend-no%20build%20step-555)
![Languages](https://img.shields.io/badge/narration-Bangla%20%7C%20English-1d6b50)

[Quick start](#quick-start) · [Full setup](#full-setup) · [How it works](#how-it-works) · [API](#http-api) · [Development](#development)

</div>

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/app-dark.png">
  <img alt="Audiobook Builder: the new audiobook form on the left and the library with a Bangla transcript on the right" src="docs/images/app-light.png">
</picture>

<br>

Audiobook Builder takes a TXT, Markdown or PDF file and gives back a single WAV file you can play, follow along
with and download. Gemini rewrites the document into a script that works well when heard rather than read, and
**Orus TTS**, a 4.6M parameter Bangla and English speech model, reads it aloud. Speech is generated locally on the
CPU, so a few minutes of audio take seconds to record. Only the document text is sent to Gemini.

## Highlights

- **Bangla and English narration.** Write the script in either language. A document in the other language is
  translated on the way.
- **Three reading styles.** Keep the text *word for word*, rewrite it for *easy listening* (lists become
  sentences, key facts stay), or give *your own instructions*, such as "a bedtime story for a six year old".
- **Eight curated voices.** Four Bangla and four English voices, chosen for clarity in listening tests. Press
  **Listen** to hear a sample before you choose.
- **Follow along.** The transcript highlights the line being spoken. Click any line to jump there.
- **Re-voice without re-writing.** Record an existing transcript again with another voice. A new copy is saved and
  Gemini is not called again.
- **A library that persists.** Every audiobook is kept on disk with its transcript. Play, rename, download or
  delete it at any time.
- **Live progress.** See the script being written and each part being recorded.
- **Light and dark themes**, a layout that works on a phone, and keyboard support (`Ctrl + Enter` builds).
- **Runs without a model or key** in demo mode, so you can try the whole interface in under a minute.

## Screenshots

<table>
  <tr>
    <td width="55%"><img alt="Build step with live progress: writing the script, recording part 10 of 22" src="docs/images/build-progress.png"></td>
    <td width="45%"><img alt="The app at phone width in light and dark themes" src="docs/images/app-mobile.png"></td>
  </tr>
  <tr>
    <td><sub>Live progress while a book is being recorded</sub></td>
    <td><sub>Phone width, light and dark</sub></td>
  </tr>
</table>

## Quick start

Try the full interface in **demo mode**. It needs no model and no API key: the script is the document split into
sentences and the audio is a test tone.

```bash
git clone https://github.com/MahirHamiAbrar/AudiobookBuilder.git
cd AudiobookBuilder
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
AUDIOBOOK_FAKE=1 uvicorn app.main:create_app --factory --port 8000
```

Open <http://localhost:8000> and upload one of the files in [`samples/`](samples/).

## Full setup

### 1. Requirements

| Requirement | Why | Install |
|---|---|---|
| Python 3.10 or newer | runs the app (CI uses 3.12) | [python.org](https://www.python.org/downloads/) |
| eSpeak NG | Orus uses it to pronounce English words | `sudo apt install espeak-ng` (Debian/Ubuntu), `brew install espeak-ng` (macOS) |
| PyTorch (CPU build) | runs the Orus model | see step 2 |
| A Gemini API key | writes the script; the free tier is enough | [Google AI Studio](https://aistudio.google.com/apikey) |

A GPU is not needed.

### 2. Install

```bash
git clone https://github.com/MahirHamiAbrar/AudiobookBuilder.git
cd AudiobookBuilder
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

### 3. Download the Orus TTS model

Orus TTS 1.0 Mini Beta is in a private beta and is not part of this repository. Once you have access:

```bash
hf download orus-research/Orus-TTS-1.0-Mini-Beta --local-dir models/orus
```

### 4. Configure

```bash
cp .env.example .env
```

Then open `.env` and set `GEMINI_API_KEY`. Real environment variables take priority over `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | (empty) | your Gemini API key |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` | the Gemini model that writes the script |
| `ORUS_TTS_DIR` | `models/orus` | folder that holds `orus_tts/` and the `.pt` checkpoint |
| `AUDIOBOOK_DATA` | `data` | where the library database and WAV files are stored |
| `AUDIOBOOK_FAKE` | `0` | `1` turns on demo mode (placeholder script and audio) |

### 5. Run

```bash
uvicorn app.main:create_app --factory --port 8000
```

Open <http://localhost:8000>. The status in the top bar reads **Gemini + Orus TTS ready** when a Gemini key is
set, or **Demo mode** when `AUDIOBOOK_FAKE=1` or no key is found (the script is then the document split into
sentences). Use `--host 0.0.0.0` to open the app from other devices on your
network.

## Using it

1. **Document.** Drop a `.txt`, `.md` or `.pdf` file (up to 5 MB and 60,000 characters). Markdown symbols and code
   blocks are removed so they are never read aloud.
2. **Reading style.** Word for word, Easy listening, or Your instructions.
3. **Narrator.** Pick the language, a voice and a speed between 0.7× and 1.3× (0.93× sounds the most natural).
4. **Build.** Give it a title or let one be suggested, then press **Build audiobook**. The finished book appears in
   the library with its transcript.

### Voices

| Bangla | | English | |
|---|---|---|---|
| Bright | higher voice, light and clear | US female | American English |
| Clear | mid-range, easy to follow | US male | American English |
| Steady | lower voice, even pace | UK female | British English |
| Deep | deepest voice, calm | UK male | British English |

## How it works

```
upload ──> text extraction ──> Gemini script (JSON list of short parts) ──> Orus TTS per part ──> one WAV ──> library
           (TXT / MD / PDF)    (style + language decide the prompt)         (chosen voice, speed)   (SQLite + files)
```

Each build runs as a background job and the browser polls `/api/jobs/{id}` for progress. Gemini returns structured
JSON, so the script always arrives as a title plus a list of short parts. Each part is spoken separately, which
keeps the model's input short and gives the transcript its timings for follow-along playback.

The code is organised around a few well-known patterns:

| Module | Responsibility | Pattern |
|---|---|---|
| `extractors.py` | text from TXT, Markdown and PDF | Factory Method |
| `narration.py` | Gemini client and the three reading styles | Adapter, Strategy |
| `tts.py` | Orus engine, demo engine, audio stitching | Adapter, Singleton |
| `pipeline.py` | the build pipeline and progress reporting | Facade, Observer |
| `jobs.py` | background job manager | |
| `store.py` | SQLite repository and audio library | Repository |
| `main.py` | HTTP routes and static file serving | |

### Tech stack

| Part | Choice |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| Frontend | plain HTML, CSS and JavaScript, no framework and no build step |
| Script writing | Google Gemini through `google-genai`, structured JSON output |
| Speech | Orus TTS 1.0 Mini Beta (PyTorch, CPU) |
| Documents | `pypdf` for PDF, regular expressions for Markdown |
| Storage | SQLite (standard library) and WAV files on disk |
| Tests | pytest, `unittest.mock`, pytest-cov, Selenium WebDriver (headless Chrome) |
| CI | GitHub Actions |

### Project layout

```
app/            backend: routes, pipeline, Gemini and Orus adapters, storage
static/         index.html, styles.css, app.js
tests/          unit tests; tests/e2e drives the real UI with Selenium
samples/        example documents in Bangla and English
docs/images/    screenshots used in this README
```

## HTTP API

Interactive documentation is served at <http://localhost:8000/docs>.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/info` | reading styles, languages, limits and which engines are active |
| GET | `/api/voices?language=bn` | voices for a language |
| GET | `/api/voices/sample?voice=...` | a short spoken sample of a voice |
| POST | `/api/jobs` | upload a document and start a build (multipart form) |
| GET | `/api/jobs/{id}` | job status and progress |
| GET | `/api/books` | the library |
| GET / PATCH / DELETE | `/api/books/{id}` | read, rename or delete an audiobook |
| POST | `/api/books/{id}/revoice` | record again with another voice of the same language, as a new copy |
| GET | `/api/books/{id}/audio` | stream the WAV; add `?download=true` to save it |

## Development

```bash
pip install -r requirements-dev.txt
pytest -m "not e2e" --cov=app --cov-report=term-missing   # unit tests with coverage
pytest -m e2e                                              # Selenium tests, needs Chrome
```

The unit tests never call Gemini or load the model; both are replaced by mocks or the demo engine, so the suite
runs in seconds. The end-to-end tests start the server in demo mode and drive the real interface in headless
Chrome: upload, build, play from a transcript line, re-voice and delete. GitHub Actions runs both suites on every
push to `main` and on every pull request, and fails below 90% coverage.

### Contributing

- `main` always works. Every change goes through a pull request from a short-lived branch named
  `feature/<name>`, `fix/<name>`, `test/<name>`, `ci/<name>` or `docs/<name>`.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `test:`,
  `docs:`, `ci:`, `refactor:`). Test commits come before the code that makes them pass.
- Never commit `.env`, API keys or model files.

## About

Audiobook Builder was built for the CSE 3206 (Software Engineering Sessional) capstone at RUET. Orus TTS was trained
as part of the author's CSE 3200 research project.

The application code in this repository is the author's own. Orus TTS 1.0 Mini Beta is a private beta model that
is not redistributed here; its training data credits are listed on its model card.
