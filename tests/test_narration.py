from unittest.mock import MagicMock

import pytest

from app.narration import (CustomInstructionStrategy, FakeLLMClient, GeminiClient, ListenerFriendlyStrategy,
                           MODES, Narration, NarrationError, WordForWordStrategy, make_strategy,
                           split_sections)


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


def test_split_sections_keeps_paragraphs_together():
    text = "\n\n".join(["a" * 40] * 5)
    sections = split_sections(text, limit=100)
    assert sections == ["a" * 40 + "\n\n" + "a" * 40] * 2 + ["a" * 40]
    assert split_sections("short", limit=100) == ["short"]


def test_split_sections_cuts_a_huge_paragraph_at_sentence_ends():
    sections = split_sections("এক দুই তিন। " * 30, limit=50)
    assert all(len(s) <= 50 for s in sections)
    assert all(s.endswith("।") for s in sections[:-1])


def test_word_for_word_sends_long_documents_in_parts():
    client = MagicMock()
    client.generate.side_effect = lambda task, section: Narration(title="Long", chunks=[section[:5]])
    text = "\n\n".join(["x" * 4000, "y" * 4000, "z" * 4000])
    result = WordForWordStrategy().narrate(client, text, "en")
    assert client.generate.call_count == 3
    assert result.title == "Long" and result.chunks == ["xxxxx", "yyyyy", "zzzzz"]


def test_rewriting_modes_send_the_document_once():
    client = fake_client(Narration(title="T", chunks=["c"]))
    ListenerFriendlyStrategy().narrate(client, "\n\n".join(["x" * 4000] * 3), "en")
    assert client.generate.call_count == 1
