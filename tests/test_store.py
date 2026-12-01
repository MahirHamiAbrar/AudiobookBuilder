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
