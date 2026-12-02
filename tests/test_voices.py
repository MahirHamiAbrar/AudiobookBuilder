import pytest

from app.voices import VOICES, get_voice, voices_for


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


def test_every_voice_has_its_own_greeting():
    samples = [v.sample for v in VOICES]
    assert all(s.strip() for s in samples)
    assert len(set(samples)) == len(samples)


def test_bangla_greetings_mix_salam_and_neutral_and_avoid_nomoshkar():
    bangla = [v.sample for v in VOICES if v.language == "bn"]
    assert not any("নমস্কার" in s for s in bangla)
    with_salam = [s for s in bangla if "সালাম" in s]
    assert 0 < len(with_salam) < len(bangla)
