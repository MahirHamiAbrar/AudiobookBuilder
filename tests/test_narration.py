from unittest.mock import MagicMock

import pytest

from app.narration import (CustomInstructionStrategy, FakeLLMClient, GeminiClient, ListenerFriendlyStrategy,
                           MODES, Narration, NarrationError, WordForWordStrategy, make_strategy)


def fake_client(*results):
    client = MagicMock()
    client.generate.side_effect = list(results)
    return client


@pytest.mark.parametrize("mode, kind", [("verbatim", WordForWordStrategy), ("listener", ListenerFriendlyStrategy)])
def test_make_strategy(mode, kind):
    assert isinstance(make_strategy(mode), kind)


def test_custom_mode_needs_instructions():
    assert make_strategy("custom", "make a quiz").request == "make a quiz"
    with pytest.raises(ValueError):
        make_strategy("custom", "   ")


def test_unknown_mode():
    with pytest.raises(ValueError):
        make_strategy("poem")


def test_modes_list_matches_strategies():
    assert [m["key"] for m in MODES] == ["verbatim", "listener", "custom"]


def test_prompt_names_the_target_language():
    client = fake_client(Narration(title="T", chunks=["a"]))
    WordForWordStrategy().narrate(client, "text", "bn")
    instructions, content = client.generate.call_args.args
    assert "Bangla" in instructions and "exactly as written" in instructions
    assert content == "text"


def test_each_mode_asks_for_something_different():
    prompts = {s.key: s.instructions("English") for s in
               (WordForWordStrategy(), ListenerFriendlyStrategy(), CustomInstructionStrategy("a haiku"))}
    assert "exactly as written" in prompts["verbatim"]
    assert "only hear it" in prompts["listener"]
    assert "a haiku" in prompts["custom"]


def test_blank_chunks_are_dropped_and_text_trimmed():
    client = fake_client(Narration(title=" Book ", chunks=[" one ", "", "  ", "two"]))
    result = ListenerFriendlyStrategy().narrate(client, "x", "en")
    assert result.title == "Book" and result.chunks == ["one", "two"]


def test_empty_narration_raises():
    with pytest.raises(NarrationError):
        ListenerFriendlyStrategy().narrate(fake_client(Narration(title="T", chunks=[])), "x", "en")


def test_unsupported_language():
    with pytest.raises(ValueError):
        WordForWordStrategy().narrate(fake_client(), "x", "fr")


def test_gemini_adapter_returns_parsed_reply():
    sdk = MagicMock()
    sdk.models.generate_content.return_value.parsed = Narration(title="T", chunks=["c"])
    result = GeminiClient("", "gemini-test", sdk_client=sdk).generate("do it", "doc")
    assert result.chunks == ["c"]
    kwargs = sdk.models.generate_content.call_args.kwargs
    assert kwargs["model"] == "gemini-test"
    assert kwargs["config"]["response_schema"] is Narration
    assert "doc" in kwargs["contents"]


def test_gemini_adapter_falls_back_to_json_text():
    sdk = MagicMock()
    sdk.models.generate_content.return_value.parsed = None
    sdk.models.generate_content.return_value.text = '{"title": "T", "chunks": ["x", "y"]}'
    assert GeminiClient("", "m", sdk_client=sdk).generate("i", "c").chunks == ["x", "y"]


def test_gemini_adapter_bad_json_and_network_errors():
    sdk = MagicMock()
    sdk.models.generate_content.return_value.parsed = None
    sdk.models.generate_content.return_value.text = "not json"
    with pytest.raises(NarrationError):
        GeminiClient("", "m", sdk_client=sdk).generate("i", "c")
    sdk.models.generate_content.side_effect = ConnectionError("offline")
    with pytest.raises(NarrationError, match="offline"):
        GeminiClient("", "m", sdk_client=sdk).generate("i", "c")


def test_gemini_needs_a_key():
    with pytest.raises(NarrationError):
        GeminiClient("", "m")


def test_fake_client_splits_sentences():
    result = FakeLLMClient().generate("", "আমি ভাত খাই। Then I sleep. Done?")
    assert result.chunks == ["আমি ভাত খাই।", "Then I sleep.", "Done?"]
