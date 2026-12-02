"""The audiobook pipeline.

AudiobookPipeline is a Facade over narration, synthesis and storage: the job manager and the API
call one method. It is also the subject in an Observer setup, telling every listener how far along
a job is, so progress tracking stays out of the pipeline logic.
"""
from dataclasses import dataclass, field
import logging
from typing import Protocol

from .narration import LLMClient, make_strategy
from .store import Store
from .tts import SpeechEngine, chunk_starts, stitch, to_wav_bytes
from .voices import get_voice

log = logging.getLogger("audiobook")


@dataclass
class BuildRequest:
    text: str
    source_name: str
    mode: str
    language: str
    voice: str
    speed: float = 0.93
    instructions: str = ""
    title: str = ""


class ProgressListener(Protocol):
    def on_progress(self, job_id: str, stage: str, done: int, total: int, message: str) -> None:
        ...


class StoreProgressListener:
    """Writes progress into the jobs table so the browser can poll it."""

    def __init__(self, store: Store):
        self.store = store

    def on_progress(self, job_id, stage, done, total, message):
        self.store.update_job(job_id, status="running", stage=stage, done=done, total=total, message=message)


class LogProgressListener:
    def on_progress(self, job_id, stage, done, total, message):
        log.info("job %s: %s %d/%d %s", job_id, stage, done, total, message)


@dataclass
class AudiobookPipeline:
    llm: LLMClient
    engine: SpeechEngine
    store: Store
    listeners: list = field(default_factory=list)

    def subscribe(self, listener: ProgressListener) -> None:
        self.listeners.append(listener)

    def _notify(self, job_id, stage, done=0, total=0, message=""):
        for listener in self.listeners:
            listener.on_progress(job_id, stage, done, total, message)

    def run(self, job_id: str, request: BuildRequest) -> str:
        voice = get_voice(request.voice)
        if voice.language != request.language:
            raise ValueError("The chosen voice does not speak the chosen language.")
        strategy = make_strategy(request.mode, request.instructions)

        self._notify(job_id, "writing", message="Writing the narration script")
        narration = strategy.narrate(self.llm, request.text, request.language)

        waves, total = [], len(narration.chunks)
        for index, chunk in enumerate(narration.chunks, start=1):
            self._notify(job_id, "recording", index - 1, total, f"Recording part {index} of {total}")
            waves.append(self.engine.speak(chunk, voice.id, request.language, request.speed))

        self._notify(job_id, "saving", total, total, "Putting the audiobook together")
        audio = stitch(waves, self.engine.sample_rate)
        meta = {"title": (request.title or narration.title)[:120], "source_name": request.source_name,
                "mode": request.mode, "language": request.language, "voice": voice.id,
                "speed": request.speed, "instructions": request.instructions}
        return self.store.add_book(meta, narration.chunks, len(audio) / self.engine.sample_rate,
                                   to_wav_bytes(audio, self.engine.sample_rate),
                                   timings=chunk_starts(waves, self.engine.sample_rate))
