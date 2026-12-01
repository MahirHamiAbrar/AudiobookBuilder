import pytest

from app.voices import LANGUAGES, SAMPLE_LINES, get_voice, voices_for


def test_four_voices_per_language():
    assert len(voices_for("bn")) == 4
    assert len(voices_for("en")) == 4
    assert len(voices_for()) == 8


def test_filter_only_returns_that_language():
    assert {v["language"] for v in voices_for("en")} == {"en"}


def test_get_voice_and_unknown_voice():
    assert get_voice("real_libritts_r/7839").label == "UK female"
    with pytest.raises(ValueError):
        get_voice("nobody")


def test_every_language_has_a_sample_line():
    assert set(SAMPLE_LINES) == set(LANGUAGES)
