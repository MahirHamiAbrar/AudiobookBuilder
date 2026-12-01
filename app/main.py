"""HTTP API and static frontend."""
from contextlib import asynccontextmanager
import logging
from pathlib import Path
import re

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config
from .extractors import ExtractorFactory, extract_text
from .jobs import JobManager
from .narration import MODES, FakeLLMClient, GeminiClient, NarrationError
from .pipeline import AudiobookPipeline, BuildRequest, LogProgressListener, StoreProgressListener
from .store import Store
from .tts import FakeEngine, OrusEngine, to_wav_bytes
from .voices import LANGUAGES, SAMPLE_LINES, get_voice, voices_for

STATIC = Path(__file__).resolve().parent.parent / "static"


class Rename(BaseModel):
    title: str


def default_services():
    store = Store(config.DATA_DIR)
    if config.FAKE_MODE:
        return store, FakeLLMClient(), FakeEngine()
    try:
        llm = GeminiClient(config.GEMINI_API_KEY, config.GEMINI_MODEL)
    except NarrationError as error:
        logging.getLogger("audiobook").warning("%s Falling back to fake narration.", error)
        llm = FakeLLMClient()
    return store, llm, OrusEngine.instance(config.ORUS_TTS_DIR)


def create_app(store=None, llm=None, engine=None) -> FastAPI:
    if store is None:
        store, llm, engine = default_services()
    pipeline = AudiobookPipeline(llm, engine, store)
    pipeline.subscribe(StoreProgressListener(store))
    pipeline.subscribe(LogProgressListener())
    manager = JobManager(pipeline, store)

    @asynccontextmanager
    async def lifespan(_):
        yield
        manager.shutdown()
        store.close()

    app = FastAPI(title="Audiobook Builder", lifespan=lifespan)
    app.state.manager = manager

    def book_or_404(book_id):
        book = store.get_book(book_id)
        if not book:
            raise HTTPException(404, "Audiobook not found")
        return book

    @app.get("/api/info")
    def info():
        return {"languages": LANGUAGES, "modes": MODES, "formats": ExtractorFactory.supported(),
                "max_upload_mb": config.MAX_UPLOAD_BYTES // 2**20, "max_chars": config.MAX_TEXT_CHARS,
                "narrator": type(llm).__name__, "engine": type(engine).__name__}

    @app.get("/api/voices")
    def voices(language: str = ""):
        return voices_for(language)

    @app.get("/api/voices/sample")
    def voice_sample(voice: str, speed: float = 0.93):
        try:
            chosen = get_voice(voice)
        except ValueError as error:
            raise HTTPException(404, str(error))
        wave = engine.speak(SAMPLE_LINES[chosen.language], chosen.id, chosen.language, min(1.3, max(0.7, speed)))
        return Response(to_wav_bytes(wave, engine.sample_rate), media_type="audio/wav")

    @app.post("/api/jobs", status_code=202)
    async def create_job(file: UploadFile = File(...), mode: str = Form(...), language: str = Form(...),
                         voice: str = Form(...), speed: float = Form(0.93), instructions: str = Form(""),
                         title: str = Form("")):
        data = await file.read(config.MAX_UPLOAD_BYTES + 1)
        if len(data) > config.MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"File is larger than {config.MAX_UPLOAD_BYTES // 2**20} MB.")
        if language not in LANGUAGES:
            raise HTTPException(422, "Pick Bangla or English.")
        if mode not in {m["key"] for m in MODES}:
            raise HTTPException(422, "Unknown conversion mode.")
        if mode == "custom" and not instructions.strip():
            raise HTTPException(422, "Write what you want made from this document.")
        try:
            if get_voice(voice).language != language:
                raise ValueError("That voice does not speak the chosen language.")
            text = extract_text(file.filename, data)
        except ValueError as error:
            raise HTTPException(422, str(error))
        if len(text) > config.MAX_TEXT_CHARS:
            raise HTTPException(413, f"The document has {len(text):,} characters. The limit is {config.MAX_TEXT_CHARS:,}.")
        request = BuildRequest(text=text, source_name=file.filename, mode=mode, language=language, voice=voice,
                               speed=min(1.3, max(0.7, speed)), instructions=instructions.strip(),
                               title=title.strip())
        job_id, _ = manager.submit(request)
        return {"job_id": job_id, "characters": len(text)}

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str):
        found = store.get_job(job_id)
        if not found:
            raise HTTPException(404, "Job not found")
        return found

    @app.get("/api/books")
    def books():
        return store.list_books()

    @app.get("/api/books/{book_id}")
    def book(book_id: str):
        return book_or_404(book_id)

    @app.patch("/api/books/{book_id}")
    def rename(book_id: str, body: Rename):
        title = body.title.strip()[:120]
        if not title:
            raise HTTPException(422, "Title cannot be empty.")
        book_or_404(book_id)
        store.rename_book(book_id, title)
        return store.get_book(book_id)

    @app.get("/api/books/{book_id}/audio")
    def audio(book_id: str, download: bool = False):
        found = book_or_404(book_id)
        name = re.sub(r"[^\w\- ]+", "", found["title"]).strip() or "audiobook"
        return FileResponse(store.audio_path(found), media_type="audio/wav",
                            filename=f"{name}.wav" if download else None)

    @app.get("/api/books/{book_id}/mp3")
    def mp3(book_id: str):
        from pydub import AudioSegment   # calls ffmpeg under the hood
        found = book_or_404(book_id)
        out = store.audio_path(found).with_suffix(".mp3")
        if not out.exists():
            AudioSegment.from_wav(store.audio_path(found)).export(out, format="mp3", bitrate="64k")
        return FileResponse(out, media_type="audio/mpeg", filename=f"{found['title']}.mp3")

    @app.delete("/api/books/{book_id}", status_code=204)
    def delete(book_id: str):
        if not store.delete_book(book_id):
            raise HTTPException(404, "Audiobook not found")

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app

