"""Speech synthesis and audio assembly.

OrusEngine is an Adapter over the private orus_tts package and a Singleton, because the model
should be loaded once per process. FakeEngine has the same interface and is used in tests and CI,
where the private model is not available.
"""
import importlib
import io
import sys
import threading
from pathlib import Path
from typing import Protocol

import numpy as np
import soundfile as sf


class SpeechEngine(Protocol):
    sample_rate: int

    def speak(self, text: str, voice: str, language: str, speed: float) -> np.ndarray:
        ...


class ModelUnavailableError(RuntimeError):
    pass


class OrusEngine:
    sample_rate = 24_000
    _instance = None
    _instance_lock = threading.Lock()

    def __init__(self, model_dir: Path, device: str = "cpu"):
        self.model_dir = Path(model_dir)
        self.device = device
        self._model = None
        self._orus = None
        self._lock = threading.Lock()   # one model, one synthesis at a time

    @classmethod
    def instance(cls, model_dir: Path, device: str = "cpu") -> "OrusEngine":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls(model_dir, device)
            return cls._instance

    def _ensure_loaded(self):
        if self._model is not None:
            return
        checkpoint = self.model_dir / "orus_tts_1.0_mini_beta.pt"
        if not checkpoint.exists():
            raise ModelUnavailableError(f"Orus checkpoint not found in {self.model_dir}. See README, 'Model setup'.")
        if str(self.model_dir) not in sys.path:
            sys.path.insert(0, str(self.model_dir))
        self._orus = importlib.import_module("orus_tts")
        self._model = self._orus.load(checkpoint, self.device)
        self.sample_rate = self._model.config.sample_rate

    def speak(self, text: str, voice: str, language: str, speed: float) -> np.ndarray:
        with self._lock:
            self._ensure_loaded()
            return self._orus.speak_long(self._model, text, voice, language, speed, pause=0.3)


class FakeEngine:
    """A quiet tone whose length follows the text, so the rest of the app can be tested end to end."""
    sample_rate = 24_000

    def speak(self, text: str, voice: str, language: str, speed: float) -> np.ndarray:
        seconds = max(0.2, 0.05 * len(text) / speed)
        t = np.arange(int(seconds * self.sample_rate)) / self.sample_rate
        return (0.05 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


PAUSE = 0.45   # seconds of silence between parts


def chunk_starts(waves: list[np.ndarray], sample_rate: int, pause: float = PAUSE) -> list[float]:
    """Start time of each part inside the stitched audio, used to highlight the transcript."""
    starts, t = [], 0.0
    for wave in waves:
        starts.append(t)
        t += len(wave) / sample_rate + pause
    return starts


def stitch(waves: list[np.ndarray], sample_rate: int, pause: float = PAUSE) -> np.ndarray:
    """Join chunk audio with a short silence between chunks."""
    if not waves:
        return np.zeros(0, dtype=np.float32)
    gap = np.zeros(int(pause * sample_rate), dtype=np.float32)
    parts = []
    for wave in waves:
        parts += [np.asarray(wave, dtype=np.float32), gap]
    return np.concatenate(parts[:-1])


def to_wav_bytes(wave: np.ndarray, sample_rate: int) -> bytes:
    buffer = io.BytesIO()
    sf.write(buffer, wave, sample_rate, format="WAV", subtype="PCM_16")
    return buffer.getvalue()
