"""Settings read from the environment, with an optional .env file in the project root."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env_file(path: Path = ROOT / ".env") -> None:
    """Copy KEY=VALUE lines from .env into os.environ without overriding real variables."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


load_env_file()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
ORUS_TTS_DIR = (ROOT / os.getenv("ORUS_TTS_DIR", "models/orus")).resolve()
DATA_DIR = (ROOT / os.getenv("AUDIOBOOK_DATA", "data")).resolve()
FAKE_MODE = os.getenv("AUDIOBOOK_FAKE", "0") == "1"

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_TEXT_CHARS = 60_000
