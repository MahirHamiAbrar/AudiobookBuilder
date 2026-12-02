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


def test_revoice_reuses_the_transcript_with_a_new_voice(parts):
    llm, engine, store = parts
    pipeline = AudiobookPipeline(llm, engine, store)
    original = pipeline.run("j1", make_request())
    copy_id = pipeline.revoice("j2", original, "real_libritts_r/3307")
    assert llm.generate.call_count == 1                     # no second Gemini call
    copy, first = store.get_book(copy_id), store.get_book(original)
    assert first is not None and copy_id != original
    assert copy["chunks"] == first["chunks"] and copy["voice"] == "real_libritts_r/3307"
    assert copy["title"] == "Greeting (US male)" and copy["mode"] == first["mode"]
    assert copy["timings"] == pytest.approx([0.0, 0.95])
    engine.speak.assert_called_with("World.", "real_libritts_r/3307", "en", 1.0)


def test_revoice_does_not_stack_voice_names_in_the_title(parts):
    pipeline = AudiobookPipeline(*parts)
    first = pipeline.revoice("j2", pipeline.run("j1", make_request()), "real_libritts_r/3307")
    second = pipeline.revoice("j3", first, "real_libritts_r/7839", speed=0.9)
    book = parts[2].get_book(second)
    assert book["title"] == "Greeting (UK female)" and book["speed"] == 0.9


def test_revoice_only_records_and_saves(parts):
    listener = MagicMock()
    pipeline = AudiobookPipeline(*parts)
    book_id = pipeline.run("j1", make_request())
    pipeline.subscribe(listener)
    pipeline.revoice("j2", book_id, "real_libritts_r/3307")
    assert [c.args[1] for c in listener.on_progress.call_args_list] == ["recording", "recording", "saving"]


def test_revoice_keeps_the_language_and_needs_a_book(parts):
    pipeline = AudiobookPipeline(*parts)
    book_id = pipeline.run("j1", make_request())
    with pytest.raises(ValueError, match="same language"):
        pipeline.revoice("j2", book_id, "real_banglabox/bb_spk01")
    with pytest.raises(ValueError, match="not found"):
        pipeline.revoice("j3", "missing", "real_libritts_r/3307")


def test_job_manager_runs_revoice_jobs(parts):
    llm, engine, store = parts
    pipeline = AudiobookPipeline(llm, engine, store)
    manager = JobManager(pipeline, store)
    book_id = pipeline.run("j1", make_request())
    job_id, future = manager.submit_revoice(book_id, "real_libritts_r/5181")
    future.result(timeout=5)
    job = store.get_job(job_id)
    assert job["status"] == "done" and store.get_book(job["book_id"])["voice"] == "real_libritts_r/5181"
    manager.shutdown()
