import time

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.narration import FakeLLMClient
from app.store import Store
from app.tts import FakeEngine

EN_VOICE = "real_libritts_r/6594"


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Store(tmp_path), FakeLLMClient(), FakeEngine())) as c:
        yield c


def build(client, text="First line. Second line.", **form):
    data = {"mode": "verbatim", "language": "en", "voice": EN_VOICE, "speed": "1"}
    data.update(form)
    return client.post("/api/jobs", data=data, files={"file": ("doc.txt", text.encode(), "text/plain")})


def wait_for(client, job_id):
    for _ in range(100):
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_info_and_voices(client):
    info = client.get("/api/info").json()
    assert [m["key"] for m in info["modes"]] == ["verbatim", "listener", "custom"]
    assert ".pdf" in info["formats"]
    assert len(client.get("/api/voices", params={"language": "bn"}).json()) == 4


def test_voice_sample(client):
    r = client.get("/api/voices/sample", params={"voice": EN_VOICE})
    assert r.status_code == 200 and r.content[:4] == b"RIFF"
    assert client.get("/api/voices/sample", params={"voice": "x"}).status_code == 404


def test_full_build_then_library(client):
    r = build(client, title="Notes")
    assert r.status_code == 202
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "done"
    books = client.get("/api/books").json()
    assert len(books) == 1 and books[0]["title"] == "Notes" and books[0]["chunks"] == ["First line.", "Second line."]
    audio = client.get(f"/api/books/{job['book_id']}/audio", params={"download": True})
    assert audio.content[:4] == b"RIFF" and "Notes.wav" in audio.headers["content-disposition"]


def test_rename_and_delete(client):
    book_id = wait_for(client, build(client).json()["job_id"])["book_id"]
    assert client.patch(f"/api/books/{book_id}", json={"title": "Renamed"}).json()["title"] == "Renamed"
    assert client.patch(f"/api/books/{book_id}", json={"title": "  "}).status_code == 422
    assert client.delete(f"/api/books/{book_id}").status_code == 204
    assert client.get(f"/api/books/{book_id}").status_code == 404
    assert client.delete(f"/api/books/{book_id}").status_code == 404


@pytest.mark.parametrize("form, expected", [
    ({"language": "fr"}, 422),
    ({"mode": "poem"}, 422),
    ({"mode": "custom", "instructions": " "}, 422),
    ({"language": "bn"}, 422),            # English voice cannot read Bangla here
    ({"voice": "nobody"}, 422),
])
def test_bad_forms_are_rejected(client, form, expected):
    assert build(client, **form).status_code == expected


def test_bad_files_are_rejected(client):
    r = client.post("/api/jobs", data={"mode": "verbatim", "language": "en", "voice": EN_VOICE},
                    files={"file": ("pic.png", b"\x89PNG", "image/png")})
    assert r.status_code == 422 and "not supported" in r.json()["detail"]
    assert build(client, text="   ").status_code == 422


def test_limits(client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "MAX_TEXT_CHARS", 10)
    assert build(client, text="a much longer document than ten").status_code == 413
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 5)
    assert build(client, text="123456").status_code == 413


def test_revoice_makes_a_new_copy(client):
    book_id = wait_for(client, build(client, title="Notes").json()["job_id"])["book_id"]
    r = client.post(f"/api/books/{book_id}/revoice", json={"voice": "real_libritts_r/3307"})
    assert r.status_code == 202
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "done" and job["book_id"] != book_id
    titles = sorted(b["title"] for b in client.get("/api/books").json())
    assert titles == ["Notes", "Notes (US male)"]


@pytest.mark.parametrize("voice, expected", [("real_banglabox/bb_spk01", 422), ("nobody", 422)])
def test_revoice_rejects_bad_voices(client, voice, expected):
    book_id = wait_for(client, build(client).json()["job_id"])["book_id"]
    r = client.post(f"/api/books/{book_id}/revoice", json={"voice": voice})
    assert r.status_code == expected


def test_revoice_unknown_book(client):
    assert client.post("/api/books/nope/revoice", json={"voice": EN_VOICE}).status_code == 404


def test_unknown_job(client):
    assert client.get("/api/jobs/nope").status_code == 404


def test_frontend_is_served(client):
    assert "Audiobook" in client.get("/").text


def test_browsers_always_recheck_the_frontend_files(client):
    for path in ("/", "/app.js", "/styles.css"):
        assert client.get(path).headers["cache-control"] == "no-cache"
    assert "cache-control" not in client.get("/api/voices").headers


def test_default_services_pick_fakes_or_real(tmp_path, monkeypatch):
    from app import config, main
    from app.tts import OrusEngine
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "FAKE_MODE", True)
    _, llm, engine = main.default_services()
    assert isinstance(llm, FakeLLMClient) and isinstance(engine, FakeEngine)

    monkeypatch.setattr(config, "FAKE_MODE", False)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")      # no key: narration falls back, speech stays real
    monkeypatch.setattr(OrusEngine, "_instance", None)
    _, llm, engine = main.default_services()
    assert isinstance(llm, FakeLLMClient) and isinstance(engine, OrusEngine)
    monkeypatch.setattr(OrusEngine, "_instance", None)
