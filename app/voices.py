"""The small set of Orus voices offered in the app, picked for clarity in listening tests."""
from dataclasses import asdict, dataclass

LANGUAGES = {"bn": "Bangla", "en": "English"}


@dataclass(frozen=True)
class Voice:
    id: str
    language: str
    label: str
    description: str


VOICES = [
    Voice("real_banglabox/bb_spk18", "bn", "Bright", "Higher voice, light and clear"),
    Voice("real_banglabox/bb_spk01", "bn", "Clear", "Mid-range voice, easy to follow"),
    Voice("real_banglabox/bb_spk14", "bn", "Steady", "Lower voice, even pace"),
    Voice("real_banglabox/bb_spk12", "bn", "Deep", "Deepest voice, calm"),
    Voice("real_libritts_r/6594", "en", "US female", "American English, female"),
    Voice("real_libritts_r/3307", "en", "US male", "American English, male"),
    Voice("real_libritts_r/7839", "en", "UK female", "British English, female"),
    Voice("real_libritts_r/5181", "en", "UK male", "British English, male"),
]
_BY_ID = {voice.id: voice for voice in VOICES}

SAMPLE_LINES = {
    "bn": "নমস্কার, আমি আপনার বইটি পড়ে শোনাব। চলুন শুরু করি।",
    "en": "Hello, I will be reading your book today. Let's begin.",
}


def voices_for(language: str | None = None) -> list[dict]:
    return [asdict(v) for v in VOICES if language in (None, "", v.language)]


def get_voice(voice_id: str) -> Voice:
    try:
        return _BY_ID[voice_id]
    except KeyError:
        raise ValueError(f"Unknown voice '{voice_id}'") from None
