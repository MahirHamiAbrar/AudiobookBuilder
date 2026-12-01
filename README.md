# Audiobook Builder

Turns documents into audiobooks using Gemini for the script and Orus TTS for the voice.

## Features

- Upload a TXT, Markdown or PDF file.
- Three modes: word for word, easy listening, or your own instructions.
- Bangla or English narration with eight voices. Press Listen to hear a voice before choosing it.
- Progress while the audiobook is built.
- A library to play, download, rename and delete audiobooks.

## Run

```bash
pip install -r requirements-dev.txt
uvicorn app.main:create_app --factory --port 8000
```
