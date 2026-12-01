"""Document intake: turn an uploaded TXT, Markdown or PDF file into plain text.

ExtractorFactory is a Factory Method: callers ask for an extractor by file name and
never need to know which class handles which format.
"""
from abc import ABC, abstractmethod
import io
from pathlib import Path
import re


class UnsupportedFileError(ValueError):
    pass


class EmptyDocumentError(ValueError):
    pass


class TextExtractor(ABC):
    @abstractmethod
    def extract(self, data: bytes) -> str:
        """Return the readable text inside the file."""


class PlainTextExtractor(TextExtractor):
    def extract(self, data: bytes) -> str:
        return data.decode("utf-8-sig", errors="replace")


class MarkdownExtractor(TextExtractor):
    """Keeps the words and drops the markup, so the narrator never reads '#' or '**' aloud."""

    RULES = [
        (re.compile(r"```.*?```", re.S), ""),                 # code blocks are not narration
        (re.compile(r"<[^>]+>"), ""),                          # inline html
        (re.compile(r"!\[[^\]]*\]\([^)]*\)"), ""),             # images
        (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r"\1"),         # links keep their text
        (re.compile(r"^[ \t]{0,3}#{1,6}[ \t]*", re.M), ""),          # headings
        (re.compile(r"^[ \t]{0,3}>[ \t]?", re.M), ""),               # quotes
        (re.compile(r"^[ \t]*([-*+]|\d+[.)])[ \t]+", re.M), ""),     # list markers
        (re.compile(r"^[ \t]*([-*_][ \t]*){3,}$", re.M), ""),        # horizontal rules
        (re.compile(r"(\*\*|__|\*|_|~~|`)"), ""),              # emphasis and inline code
    ]

    def extract(self, data: bytes) -> str:
        text = PlainTextExtractor().extract(data)
        for pattern, replacement in self.RULES:
            text = pattern.sub(replacement, text)
        return text


class PdfExtractor(TextExtractor):
    def extract(self, data: bytes) -> str:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError

        try:
            reader = PdfReader(io.BytesIO(data))
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except PdfReadError as error:
            raise UnsupportedFileError(f"Could not read this PDF: {error}") from error


class ExtractorFactory:
    _registry: dict[str, type[TextExtractor]] = {
        ".txt": PlainTextExtractor,
        ".md": MarkdownExtractor,
        ".markdown": MarkdownExtractor,
        ".pdf": PdfExtractor,
    }

    @classmethod
    def supported(cls) -> list[str]:
        return sorted(cls._registry)

    @classmethod
    def register(cls, extension: str, extractor: type[TextExtractor]) -> None:
        cls._registry[extension.lower()] = extractor

    @classmethod
    def create(cls, filename: str) -> TextExtractor:
        extension = Path(filename or "").suffix.lower()
        if extension not in cls._registry:
            raise UnsupportedFileError(
                f"'{extension or filename}' files are not supported. Use {', '.join(cls.supported())}.")
        return cls._registry[extension]()


def clean(text: str) -> str:
    """Collapse runs of spaces and blank lines, keep paragraph breaks."""
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_text(filename: str, data: bytes) -> str:
    text = clean(ExtractorFactory.create(filename).extract(data))
    if not text:
        raise EmptyDocumentError("This file has no readable text. Scanned PDFs are not supported yet.")
    return text
