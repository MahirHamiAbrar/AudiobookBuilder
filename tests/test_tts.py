import io
import types
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import soundfile as sf

from app.tts import FakeEngine, ModelUnavailableError, OrusEngine, chunk_starts, stitch, to_wav_bytes


def test_stitch_puts_silence_between_chunks():
    a, b = np.ones(10, np.float32), np.ones(5, np.float32)
    joined = stitch([a, b], sample_rate=100, pause=0.1)
    assert len(joined) == 10 + 10 + 5
    assert not joined[10:20].any()


def test_chunk_starts_match_the_stitched_audio():
    waves = [np.ones(10), np.ones(5), np.ones(3)]
    starts = chunk_starts(waves, sample_rate=100, pause=0.1)
    assert starts == pytest.approx([0.0, 0.2, 0.35])
    joined = stitch(waves, 100, pause=0.1)
    assert joined[int(starts[1] * 100)] == 1 and joined[int(starts[1] * 100) - 1] == 0
    assert chunk_starts([], 100) == []


def test_stitch_single_and_empty():
    assert len(stitch([np.ones(3)], 100)) == 3
    assert len(stitch([], 100)) == 0


def test_wav_bytes_round_trip():
    wave = np.zeros(2400, np.float32)
    data, rate = sf.read(io.BytesIO(to_wav_bytes(wave, 24000)))
    assert rate == 24000 and len(data) == 2400


def test_fake_engine_length_follows_text_and_speed():
    engine = FakeEngine()
    short, long_ = engine.speak("hi", "v", "en", 1.0), engine.speak("hi" * 50, "v", "en", 1.0)
    assert len(long_) > len(short)
    assert len(engine.speak("hi" * 50, "v", "en", 2.0)) < len(long_)


def test_orus_engine_is_a_singleton(tmp_path):
    OrusEngine._instance = None
    try:
        assert OrusEngine.instance(tmp_path) is OrusEngine.instance(tmp_path / "other")
    finally:
        OrusEngine._instance = None


def test_orus_engine_reports_missing_checkpoint(tmp_path):
    with pytest.raises(ModelUnavailableError):
        OrusEngine(tmp_path).speak("text", "voice", "bn", 1.0)


def test_orus_engine_loads_once_and_delegates(tmp_path):
    (tmp_path / "orus_tts_1.0_mini_beta.pt").write_bytes(b"")
    fake_model = MagicMock()
    fake_model.config.sample_rate = 22050
    fake_orus = types.SimpleNamespace(load=MagicMock(return_value=fake_model),
                                      speak_long=MagicMock(return_value=np.ones(4)))
    with patch("importlib.import_module", return_value=fake_orus):
        engine = OrusEngine(tmp_path)
        engine.speak("one", "v", "bn", 0.93)
        engine.speak("two", "v", "bn", 0.93)
    fake_orus.load.assert_called_once()
    assert fake_orus.speak_long.call_count == 2
    fake_orus.speak_long.assert_called_with(fake_model, "two", "v", "bn", 0.93, pause=0.3)
    assert engine.sample_rate == 22050
