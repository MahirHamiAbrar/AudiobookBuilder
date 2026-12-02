from unittest.mock import MagicMock, call

import numpy as np
import pytest

from app.jobs import JobManager
from app.narration import Narration, NarrationError
from app.pipeline import AudiobookPipeline, BuildRequest, LogProgressListener, StoreProgressListener
from app.store import Store


def make_request(**overrides):
    values = dict(text="Hello. World.", source_name="a.txt", mode="verbatim", language="en",
                  voice="real_libritts_r/6594", speed=1.0)
    values.update(overrides)
    return BuildRequest(**values)


@pytest.fixture
def parts(tmp_path):
    llm = MagicMock()
    llm.generate.return_value = Narration(title="Greeting", chunks=["Hello.", "World."])
    engine = MagicMock(sample_rate=100)
    engine.speak.return_value = np.ones(50, np.float32)
    return llm, engine, Store(tmp_path)


def test_pipeline_narrates_speaks_every_chunk_and_saves(parts):
    llm, engine, store = parts
    book_id = AudiobookPipeline(llm, engine, store).run("job1", make_request())
    assert engine.speak.call_args_list == [call("Hello.", "real_libritts_r/6594", "en", 1.0),
                                           call("World.", "real_libritts_r/6594", "en", 1.0)]
    book = store.get_book(book_id)
    assert book["title"] == "Greeting" and book["chunks"] == ["Hello.", "World."]
    assert book["duration"] == pytest.approx((50 + 45 + 50) / 100)
    assert book["timings"] == pytest.approx([0.0, 0.95])


def test_user_title_wins(parts):
    book_id = AudiobookPipeline(*parts).run("j", make_request(title="Mine"))
    assert parts[2].get_book(book_id)["title"] == "Mine"


def test_observers_hear_each_stage_in_order(parts):
    listener = MagicMock()
    pipeline = AudiobookPipeline(*parts)
    pipeline.subscribe(listener)
    pipeline.run("j", make_request())
    stages = [c.args[1:4] for c in listener.on_progress.call_args_list]
    assert stages == [("writing", 0, 0), ("recording", 0, 2), ("recording", 1, 2), ("saving", 2, 2)]


def test_voice_must_match_language(parts):
    with pytest.raises(ValueError):
        AudiobookPipeline(*parts).run("j", make_request(language="bn"))
    parts[0].generate.assert_not_called()


def test_store_listener_writes_progress(tmp_path):
    store = Store(tmp_path)
    job_id = store.create_job()
    StoreProgressListener(store).on_progress(job_id, "recording", 3, 7, "Recording part 4 of 7")
    job = store.get_job(job_id)
    assert (job["status"], job["stage"], job["done"], job["total"]) == ("running", "recording", 3, 7)
    LogProgressListener().on_progress(job_id, "saving", 1, 1, "")


def test_job_manager_marks_success(parts):
    llm, engine, store = parts
    manager = JobManager(AudiobookPipeline(llm, engine, store), store)
    job_id, future = manager.submit(make_request())
    future.result(timeout=5)
    job = store.get_job(job_id)
    assert job["status"] == "done" and store.get_book(job["book_id"])
    manager.shutdown()


def test_job_manager_reports_failures(parts):
    llm, engine, store = parts
    llm.generate.side_effect = NarrationError("quota exceeded")
    manager = JobManager(AudiobookPipeline(llm, engine, store), store)
    job_id, future = manager.submit(make_request())
    future.result(timeout=5)
    job = store.get_job(job_id)
    assert job["status"] == "failed" and "quota exceeded" in job["message"]
    manager.shutdown()
