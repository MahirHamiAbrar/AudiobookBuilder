import pytest

from app.store import Store

META = {"title": "My Book", "source_name": "a.txt", "mode": "verbatim", "language": "bn",
        "voice": "real_banglabox/bb_spk01", "speed": 0.93}


def test_job_lifecycle(tmp_path):
    store = Store(tmp_path)
    job_id = store.create_job()
    assert store.get_job(job_id)["status"] == "queued"
    store.update_job(job_id, status="running", stage="recording", done=2, total=5)
    job = store.get_job(job_id)
    assert (job["status"], job["done"], job["total"]) == ("running", 2, 5)
    assert store.get_job("missing") is None


def test_update_job_rejects_unknown_columns(tmp_path):
    store = Store(tmp_path)
    with pytest.raises(ValueError):
        store.update_job(store.create_job(), id="hack")


def test_book_saved_listed_and_deleted(tmp_path):
    store = Store(tmp_path)
    book_id = store.add_book(META, ["এক।", "দুই।"], 3.456, b"RIFFdata")
    book = store.get_book(book_id)
    assert book["title"] == "My Book" and book["chunks"] == ["এক।", "দুই।"] and book["duration"] == 3.46
    assert store.audio_path(book).read_bytes() == b"RIFFdata"
    assert [b["id"] for b in store.list_books()] == [book_id]
    assert store.delete_book(book_id)
    assert not store.audio_path(book).exists()
    assert store.list_books() == [] and not store.delete_book(book_id)


def test_rename(tmp_path):
    store = Store(tmp_path)
    book_id = store.add_book(META, ["x"], 1, b"")
    assert store.rename_book(book_id, "New name")
    assert store.get_book(book_id)["title"] == "New name"
    assert not store.rename_book("missing", "x")


def test_data_survives_a_restart_and_stale_jobs_fail(tmp_path):
    store = Store(tmp_path)
    book_id = store.add_book(META, ["x"], 1, b"")
    job_id = store.create_job()
    reopened = Store(tmp_path)
    assert reopened.get_book(book_id)["title"] == "My Book"
    assert reopened.get_job(job_id)["status"] == "failed"


def test_timings_are_saved_with_the_book(tmp_path):
    store = Store(tmp_path)
    book_id = store.add_book(META, ["one", "two"], 3.0, b"", timings=[0.0, 1.456])
    assert store.get_book(book_id)["timings"] == [0.0, 1.46]


def test_books_without_timings_get_an_estimate_by_length(tmp_path):
    store = Store(tmp_path)
    book_id = store.add_book(META, ["aaaa", "bbbbbbbbbbbb"], 8.0, b"")
    assert store.get_book(book_id)["timings"] == [0.0, 2.0]


def test_old_databases_gain_the_timings_column(tmp_path):
    import sqlite3
    db = sqlite3.connect(tmp_path / "audiobooks.db")
    db.execute("CREATE TABLE books (id TEXT PRIMARY KEY, title TEXT NOT NULL, source_name TEXT NOT NULL, "
               "mode TEXT NOT NULL, language TEXT NOT NULL, voice TEXT NOT NULL, speed REAL NOT NULL, "
               "instructions TEXT NOT NULL DEFAULT '', chunks TEXT NOT NULL, duration REAL NOT NULL, "
               "audio_file TEXT NOT NULL, created_at TEXT NOT NULL)")
    db.execute("INSERT INTO books VALUES ('old', 'Old', 'a.txt', 'verbatim', 'bn', 'v', 1, '', '[\"ab\", \"ab\"]', 4, 'old.wav', '2026')")
    db.commit()
    db.close()
    assert Store(tmp_path).get_book("old")["timings"] == [0.0, 2.0]
