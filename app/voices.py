"""The small set of Orus voices offered in the app, picked for clarity in listening tests."""
from dataclasses import asdict, dataclass

LANGUAGES = {"bn": "Bangla", "en": "English"}


@dataclass(frozen=True)
class Voice:
    id: str
    language: str
    label: str
    description: str
    sample: str           # the line spoken when a user presses Listen


VOICES = [
    Voice("real_banglabox/bb_spk18", "bn", "Bright", "Higher voice, light and clear",
          "আসসালামু আলাইকুম। আমি আপনার বইটি পড়ে শোনাব, চলুন শুরু করি।"),
    Voice("real_banglabox/bb_spk01", "bn", "Clear", "Mid-range voice, easy to follow",
          "শুভেচ্ছা রইল। আজ আমি আপনার জন্য এই লেখাটি পড়ব।"),
    Voice("real_banglabox/bb_spk14", "bn", "Steady", "Lower voice, even pace",
          "সালাম নেবেন। আরাম করে বসুন, আমরা এখনই শুরু করছি।"),
    Voice("real_banglabox/bb_spk12", "bn", "Deep", "Deepest voice, calm",
          "স্বাগতম। আপনার গল্পটি শোনার জন্য তৈরি তো?"),
    Voice("real_libritts_r/6594", "en", "US female", "American English, female",
          "Hello, I will be reading your book today. Let's begin."),
    Voice("real_libritts_r/3307", "en", "US male", "American English, male",
          "Hi there. Sit back and I will read this one to you."),
    Voice("real_libritts_r/7839", "en", "UK female", "British English, female",
          "Welcome. Your audiobook is ready whenever you are."),
    Voice("real_libritts_r/5181", "en", "UK male", "British English, male",
          "Good to have you here. Shall we start reading?"),
]
_BY_ID = {voice.id: voice for voice in VOICES}


def voices_for(language: str | None = None) -> list[dict]:
    return [asdict(v) for v in VOICES if language in (None, "", v.language)]


def get_voice(voice_id: str) -> Voice:
    try:
        return _BY_ID[voice_id]
    except KeyError:
        raise ValueError(f"Unknown voice '{voice_id}'") from None
