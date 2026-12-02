"""Persistence: job progress and finished audiobooks live in SQLite, audio files in a library folder."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,            -- queued | running | done | failed
    stage TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    book_id TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS books (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    source_name TEXT NOT NULL,
    mode TEXT NOT NULL,
    language TEXT NOT NULL,
    voice TEXT NOT NULL,
    speed REAL NOT NULL,
    instructions TEXT NOT NULL DEFAULT '',
    chunks TEXT NOT NULL,            -- JSON list of narration chunks
    duration REAL NOT NULL,
    audio_file TEXT NOT NULL,
    created_at TEXT NOT NULL,
    timings TEXT NOT NULL DEFAULT '[]'   -- JSON list: start second of each chunk
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.library = self.data_dir / "library"
        self.library.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.data_dir / "audiobooks.db", check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)
            columns = {row[1] for row in self._db.execute("PRAGMA table_info(books)")}
            if "timings" not in columns:   # database made before timings existed
                self._db.execute("ALTER TABLE books ADD COLUMN timings TEXT NOT NULL DEFAULT '[]'")
            # a job that was running when the server stopped will never finish
            self._db.execute("UPDATE jobs SET status='failed', message='Interrupted by a server restart' "
                             "WHERE status IN ('queued', 'running')")
            self._db.commit()

    def close(self) -> None:
        self._db.close()

    def __del__(self):
        self._db.close()

    def _run(self, sql: str, args=()) -> sqlite3.Cursor:
        with self._lock:
            cursor = self._db.execute(sql, args)
            self._db.commit()
            return cursor

    # jobs
    def create_job(self) -> str:
        job_id = uuid.uuid4().hex[:12]
        self._run("INSERT INTO jobs (id, status, created_at) VALUES (?, 'queued', ?)", (job_id, _now()))
        return job_id

    def update_job(self, job_id: str, **fields) -> None:
        allowed = {"status", "stage", "done", "total", "message", "book_id"}
        if not fields or not set(fields) <= allowed:
            raise ValueError(f"Cannot update job fields {sorted(set(fields) - allowed)}")
        assignments = ", ".join(f"{name} = ?" for name in fields)
        self._run(f"UPDATE jobs SET {assignments} WHERE id = ?", (*fields.values(), job_id))

    def get_job(self, job_id: str) -> dict | None:
        row = self._run("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

    # books
    def add_book(self, meta: dict, chunks: list[str], duration: float, wav: bytes,
                 timings: list[float] | None = None) -> str:
        book_id = uuid.uuid4().hex[:12]
        audio_file = f"{book_id}.wav"
        (self.library / audio_file).write_bytes(wav)
        self._run(
            "INSERT INTO books (id, title, source_name, mode, language, voice, speed, instructions, chunks, "
            "duration, audio_file, created_at, timings) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (book_id, meta["title"], meta["source_name"], meta["mode"], meta["language"], meta["voice"],
             meta["speed"], meta.get("instructions", ""), json.dumps(chunks, ensure_ascii=False),
             round(duration, 2), audio_file, _now(), json.dumps([round(t, 2) for t in timings or []])))
        return book_id

    @staticmethod
    def _book(row: sqlite3.Row) -> dict:
        book = dict(row)
        book["chunks"] = json.loads(book["chunks"])
        book["timings"] = json.loads(book["timings"]) or Store._estimate(book["chunks"], book["duration"])
        return book

    @staticmethod
    def _estimate(chunks: list[str], duration: float) -> list[float]:
        """Rough start times from text length, for books saved before timings were recorded."""
        total = sum(len(c) for c in chunks) or 1
        starts, done = [], 0
        for chunk in chunks:
            starts.append(round(duration * done / total, 2))
            done += len(chunk)
        return starts

    def list_books(self) -> list[dict]:
        rows = self._run("SELECT * FROM books ORDER BY created_at DESC, rowid DESC").fetchall()
        return [self._book(r) for r in rows]

    def get_book(self, book_id: str) -> dict | None:
        row = self._run("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        return self._book(row) if row else None

    def audio_path(self, book: dict) -> Path:
        return self.library / book["audio_file"]

    def rename_book(self, book_id: str, title: str) -> bool:
        return self._run("UPDATE books SET title = ? WHERE id = ?", (title, book_id)).rowcount == 1

    def delete_book(self, book_id: str) -> bool:
        book = self.get_book(book_id)
        if not book:
            return False
        self.audio_path(book).unlink(missing_ok=True)
        self._run("DELETE FROM books WHERE id = ?", (book_id,))
        return True
