from unittest.mock import MagicMock, patch

import pytest

from app.extractors import (EmptyDocumentError, ExtractorFactory, MarkdownExtractor, PdfExtractor,
                            PlainTextExtractor, TextExtractor, UnsupportedFileError, extract_text)


@pytest.mark.parametrize("name, kind", [
    ("notes.txt", PlainTextExtractor), ("README.md", MarkdownExtractor),
    ("Book.PDF", PdfExtractor), ("a.markdown", MarkdownExtractor),
])
def test_factory_picks_extractor_by_extension(name, kind):
    assert isinstance(ExtractorFactory.create(name), kind)


@pytest.mark.parametrize("name", ["image.png", "noextension", "", "archive.tar.gz"])
def test_factory_rejects_unknown_types(name):
    with pytest.raises(UnsupportedFileError):
        ExtractorFactory.create(name)


def test_factory_accepts_new_formats_without_changes():
    class Upper(TextExtractor):
        def extract(self, data):
            return data.decode().upper()

    ExtractorFactory.register(".up", Upper)
    try:
        assert extract_text("x.up", b"hello") == "HELLO"
    finally:
        ExtractorFactory._registry.pop(".up")


def test_plain_text_handles_bom_and_bangla():
    assert PlainTextExtractor().extract("﻿আমার সোনার বাংলা".encode()) == "আমার সোনার বাংলা"


def test_markdown_drops_markup_but_keeps_words():
    md = b"# Title\n\nSome **bold** and _italic_ text with a [link](http://x.y).\n\n- one\n- two\n\n```py\ncode()\n```\n![pic](a.png)"
    text = extract_text("a.md", md)
    assert text == "Title\n\nSome bold and italic text with a link.\n\none\ntwo"


def test_pdf_joins_pages():
    pages = [MagicMock(), MagicMock()]
    pages[0].extract_text.return_value = "Page one."
    pages[1].extract_text.return_value = "Page two."
    with patch("pypdf.PdfReader") as reader:
        reader.return_value.pages = pages
        assert extract_text("x.pdf", b"%PDF") == "Page one.\n\nPage two."


def test_broken_pdf_is_reported_as_unsupported():
    with pytest.raises(UnsupportedFileError):
        extract_text("x.pdf", b"this is not a pdf")


def test_whitespace_is_collapsed():
    assert extract_text("a.txt", b"one   two\n\n\n\n\nthree  ") == "one two\n\nthree"


def test_empty_document_is_rejected():
    with pytest.raises(EmptyDocumentError):
        extract_text("a.txt", b"   \n\n ")
