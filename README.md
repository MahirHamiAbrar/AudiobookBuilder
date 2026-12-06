# Audiobook Builder

[![CI](https://github.com/MahirHamiAbrar/AudiobookBuilder/actions/workflows/ci.yml/badge.svg)](https://github.com/MahirHamiAbrar/AudiobookBuilder/actions/workflows/ci.yml)

Audiobook Builder turns a document into an audiobook you can play or download. You upload a TXT, Markdown or PDF
file, choose how it should be read, pick a language and a voice, and the app gives back one WAV file.

The script is written by Gemini (a Flash-Lite model on the free tier) and the speech comes from **Orus TTS 1.0 Mini
Beta**, a 4.6M parameter Bangla and English text-to-speech model that I trained for my CSE 3200 research project. The
model runs on the CPU of the same machine, so a few minutes of audio take only a few seconds to record.

This project was built for the CSE 3206 (Software Engineering Sessional) capstone at RUET.

## Features

- **Upload** a `.txt`, `.md` or `.pdf` file (up to 5 MB and 60,000 characters). Markdown symbols and code blocks are
  stripped so they are never read aloud.
- **Three ways to read it**
  - *Word for word*: the text is kept as written, and translated if you pick the other language.
  - *Easy listening*: the content is rewritten so it can be followed by ear, with lists turned into sentences and
    the key facts kept.
  - *Your instructions*: you say what to make, for example "a bedtime story for a six year old".
- **Narration language**: Bangla or English. The script is written in the chosen language.
- **Eight voices**, four Bangla and four English, chosen from the clearest Orus voices. Press **Listen** next to a
  voice to hear a short sample before you choose.
- **Speed control** from 0.7x to 1.3x (0.93x sounds the most natural).
- **Live progress** while the script is written and each part is recorded.
- **Library** that survives restarts: play, download, rename or delete each audiobook.
- **Follow along**: the transcript highlights the part being spoken, and clicking a line plays from there.
- **Change voice**: record the same transcript again with another voice of the same language. A new copy is saved
  and Gemini is not called again.
- **Light and dark themes**: follows the system setting by default. The Auto / Light / Dark switch in the top bar
  overrides it and is remembered in the browser.

## How it works

```
upload ──> text extraction ──> Gemini script (JSON list of short parts) ──> Orus TTS per part ──> one WAV ──> library
           (TXT / MD / PDF)    (mode + language decide the prompt)          (chosen voice, speed)   (SQLite + files)
```

The build runs as a background job. The browser polls `/api/jobs/{id}` to show progress.

## Tech stack

| Part | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, Uvicorn |
| Frontend | Plain HTML, CSS and JavaScript (no framework, no build step) |
| Script writing | Google Gemini API through `google-genai`, structured JSON output |
| Speech | Orus TTS 1.0 Mini Beta (PyTorch, CPU) |
| Documents | `pypdf` for PDF, regular expressions for Markdown |
| Storage | SQLite (`sqlite3` from the standard library) and WAV files on disk |
| Tests | pytest, `unittest.mock`, pytest-cov, Selenium WebDriver (headless Chrome) |
| CI | GitHub Actions |

## Project layout

```
app/
  main.py         FastAPI routes and static file serving
  config.py       settings from environment variables and .env
  extractors.py   text extraction (Factory Method)
  narration.py    Gemini adapter and the three conversion modes (Adapter, Strategy)
  tts.py          Orus TTS adapter, fake engine, audio stitching (Adapter, Singleton)
  pipeline.py     the build pipeline and progress listeners (Facade, Observer)
  jobs.py         background job manager
  store.py        SQLite repository and audio library
  voices.py       the voice catalogue
static/           index.html, styles.css, app.js
tests/            unit tests, and tests/e2e for Selenium
samples/          example documents to try
```

## Running it locally

1. Install Python 3.10 or newer and eSpeak NG (`sudo apt install espeak-ng`), which Orus uses for English words.
2. Install the Python packages:

   ```bash
   pip install -r requirements-dev.txt
   pip install torch --index-url https://download.pytorch.org/whl/cpu
   ```

3. **Model setup.** The Orus checkpoint is private and is not part of this repository. With access granted:

   ```bash
   hf download orus-research/Orus-TTS-1.0-Mini-Beta --local-dir models/orus
   ```

4. Copy `.env.example` to `.env` and add your Gemini API key.
5. Start the server and open http://localhost:8000:

   ```bash
   uvicorn app.main:create_app --factory --port 8000
   ```

Without the model or a key you can still try the whole interface in demo mode, which uses placeholder narration and
a test tone instead of speech:

```bash
AUDIOBOOK_FAKE=1 uvicorn app.main:create_app --factory --port 8000
```

## Tests

```bash
pytest -m "not e2e" --cov=app --cov-report=term-missing   # unit tests with coverage
pytest -m e2e                                              # Selenium tests, needs Chrome
```

The unit tests never call Gemini or load the model. Both are replaced with mocks or the fake engine, so the suite
runs in a couple of seconds and works in CI. GitHub Actions runs both suites on every push to `main` and on every
pull request.

## Git workflow

- `main` is always working. Every change goes through a pull request from a short-lived branch.
- Branch names follow `feature/<name>`, `fix/<name>`, `test/<name>`, `ci/<name>` and `docs/<name>`.
- Commit messages follow Conventional Commits (`feat:`, `test:`, `fix:`, `docs:`, `ci:`, `refactor:`). Test commits
  come before the code that makes them pass.

## API

FastAPI publishes interactive documentation at http://localhost:8000/docs.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/info` | modes, languages, limits and which engines are active |
| GET | `/api/voices?language=bn` | voices for a language |
| GET | `/api/voices/sample?voice=...` | a short spoken sample of a voice |
| POST | `/api/jobs` | upload a document and start a build (multipart form) |
| GET | `/api/jobs/{id}` | job status and progress |
| GET | `/api/books` | the library |
| GET / PATCH / DELETE | `/api/books/{id}` | read, rename or delete an audiobook |
| POST | `/api/books/{id}/revoice` | re-record with another voice of the same language, as a new copy |
| GET | `/api/books/{id}/audio` | stream the WAV, add `?download=true` to save it |

## Licence notes

The application code in this repository is mine. Orus TTS 1.0 Mini Beta is a private beta model that is not
redistributed here. Its training data credits are listed on its model card.
