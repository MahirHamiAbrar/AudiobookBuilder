"""Transcript generation: Gemini turns extracted text into narration chunks.

Each conversion mode is a Strategy (it decides the prompt and how the document is fed in).
GeminiClient is an Adapter: the rest of the app only sees `generate(instructions, content)`.
"""
from abc import ABC, abstractmethod
import re
from typing import Protocol

from pydantic import BaseModel, Field

from .voices import LANGUAGES


class Narration(BaseModel):
    title: str = Field(description="A short title for the audiobook")
    chunks: list[str] = Field(description="The narration, in reading order, one or two sentences per item")


class NarrationError(RuntimeError):
    pass


class LLMClient(Protocol):
    def generate(self, instructions: str, content: str) -> Narration:
        ...


SPOKEN_RULES = """Rules for every chunk:
- Write plain spoken text only. No markdown, bullet symbols, emojis, URLs, tables or code.
- Each chunk is one or two complete sentences and stays under 300 characters.
- Spell out symbols, units and abbreviations the way a person would say them.
- When writing Bangla, use Bangla script throughout. Write English terms the way they are pronounced, in Bangla script.
- Keep the chunks in reading order and do not repeat content."""


class NarrationStrategy(ABC):
    key: str
    label: str

    @abstractmethod
    def instructions(self, language: str) -> str:
        """The task description sent to the model."""

    def sections(self, text: str) -> list[str]:
        return [text]

    def narrate(self, client: LLMClient, text: str, language: str) -> Narration:
        if language not in LANGUAGES:
            raise ValueError(f"Unsupported language '{language}'")
        task = f"{self.instructions(LANGUAGES[language])}\n\n{SPOKEN_RULES}"
        title, chunks = "", []
        for section in self.sections(text):
            result = client.generate(task, section)
            title = title or result.title.strip()
            chunks += [c.strip() for c in result.chunks if c and c.strip()]
        if not chunks:
            raise NarrationError("The model returned an empty narration. Try again or change the mode.")
        return Narration(title=title or "Untitled audiobook", chunks=chunks)


def split_sections(text: str, limit: int = 6000) -> list[str]:
    """Cut long text at paragraph breaks so each request stays well inside the model's output limit."""
    sections, current = [], ""
    for paragraph in text.split("\n\n"):
        while len(paragraph) > limit:          # one huge paragraph: cut at the last sentence end
            cut = max(paragraph.rfind(mark, 0, limit) for mark in "।.?!") + 1 or limit
            sections.append(paragraph[:cut].strip())
            paragraph = paragraph[cut:].strip()
        if current and len(current) + len(paragraph) + 2 > limit:
            sections.append(current)
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current.strip():
        sections.append(current)
    return sections


class WordForWordStrategy(NarrationStrategy):
    """Verbatim output is as long as the input, so long documents are sent in sections."""
    key, label = "verbatim", "Word for word"

    def sections(self, text):
        return split_sections(text)

    def instructions(self, language):
        return (f"You are preparing a document to be read aloud as an audiobook in {language}. "
                f"Keep the wording exactly as written. If the document is not in {language}, translate it "
                f"faithfully without adding or removing anything. Only drop things that cannot be read aloud, "
                f"such as page numbers, figure markers and stray symbols. Split the text into chunks.")


class ListenerFriendlyStrategy(NarrationStrategy):
    key, label = "listener", "Easy listening"

    def instructions(self, language):
        return (f"You are a narrator turning a document into an audiobook in {language} for someone who will only "
                f"hear it, never see it. Rewrite it so it makes sense by ear: start with what the piece is about, "
                f"explain the main points in a natural order, turn lists and tables into sentences, summarise "
                f"repetitive parts and connect ideas with short transitions. Keep every important fact. "
                f"Split the result into chunks.")


class CustomInstructionStrategy(NarrationStrategy):
    key, label = "custom", "Your instructions"

    def __init__(self, request: str):
        request = (request or "").strip()
        if not request:
            raise ValueError("Write what you want made from this document.")
        self.request = request[:1000]

    def instructions(self, language):
        return (f"You are writing an audio script in {language} based on the document provided. "
                f"Follow the listener's request below while staying true to the document. "
                f"Split the script into chunks.\n\nListener's request: {self.request}")


def make_strategy(mode: str, instructions: str = "") -> NarrationStrategy:
    if mode == WordForWordStrategy.key:
        return WordForWordStrategy()
    if mode == ListenerFriendlyStrategy.key:
        return ListenerFriendlyStrategy()
    if mode == CustomInstructionStrategy.key:
        return CustomInstructionStrategy(instructions)
    raise ValueError(f"Unknown mode '{mode}'")


MODES = [
    {"key": "verbatim", "label": "Word for word", "description": "Reads your document as written. Translates it if you pick another language."},
    {"key": "listener", "label": "Easy listening", "description": "Rewrites the content so it is easy to follow by ear, with the key points kept."},
    {"key": "custom", "label": "Your instructions", "description": "Tell it what to make: a summary for kids, a quiz, a story, anything."},
]


class GeminiClient:
    def __init__(self, api_key: str, model: str, sdk_client=None):
        if sdk_client is None:
            if not api_key:
                raise NarrationError("GEMINI_API_KEY is not set. Add it to the .env file.")
            from google import genai
            sdk_client = genai.Client(api_key=api_key)
        self._client = sdk_client
        self.model = model

    def generate(self, instructions: str, content: str) -> Narration:
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=f"{instructions}\n\n--- DOCUMENT START ---\n{content}\n--- DOCUMENT END ---",
                config={"response_mime_type": "application/json", "response_schema": Narration,
                        "temperature": 0.4},
            )
        except Exception as error:
            raise NarrationError(f"Gemini request failed: {error}") from error
        if isinstance(response.parsed, Narration):
            return response.parsed
        try:
            return Narration.model_validate_json(response.text or "")
        except ValueError as error:
            raise NarrationError("Gemini returned a reply that does not match the expected format.") from error


class FakeLLMClient:
    """Splits the document into sentences. Used when AUDIOBOOK_FAKE=1 (tests, CI, offline demos)."""

    def generate(self, instructions: str, content: str) -> Narration:
        sentences = [s.strip() for s in re.split(r"(?<=[।.?!])\s+|\n+", content) if s.strip()]
        return Narration(title=sentences[0][:60] if sentences else "Untitled", chunks=sentences)
