"""Bounded source-bound formatting; never a summary, classifier or HTML renderer."""

import re
from html import unescape
from html.parser import HTMLParser
from typing import Literal

from career_intelligence.shared.html import (
    BLOCK_TAGS,
    DOUBLE_ESCAPED_TAG,
    ESCAPED_TAG,
    HIDDEN_TAGS,
    HTML_TAG,
    description_text,
)
from career_intelligence.shared.validation import StructuredModel


class DescriptionBlock(StructuredModel):
    kind: Literal["paragraph", "heading", "bullet", "numbered"]
    text: str
    bold: tuple[tuple[int, int], ...] = ()
    ordinal: int | None = None


class DescriptionView(StructuredModel):
    origin: Literal["source_markup", "plain_text"]
    blocks: tuple[DescriptionBlock, ...]


class _Structure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocks = []
        self.line = []
        self.item = None
        self.list_kind = None
        self.number = 1
        self.heading = False
        self.strong = []
        self.hidden = []
        self.events = 0

    def event(self):
        self.events += 1
        if self.events > 10000 or len(self.blocks) > 128:
            raise ValueError("Formatting limit")

    def flush(self):
        chars, flags = [], []
        for char, bold in self.line:
            if char.isspace():
                if chars and chars[-1] != " ":
                    chars.append(" ")
                    flags.append(bold)
            else:
                chars.append(char)
                flags.append(bold)
        if chars and chars[-1] == " ":
            chars.pop()
            flags.pop()
        self.line = []
        if not chars:
            return
        if self.item is not None:
            if self.item:
                self.item.append(("\n", False))
            self.item.extend(zip(chars, flags, strict=True))
        else:
            self.emit(chars, flags, "heading" if self.heading else "paragraph")

    def emit(self, chars, flags, kind):
        self.event()
        if len(self.blocks) >= 128 or (kind == "numbered" and self.number > 999999):
            raise ValueError("Formatting limit")
        text = "".join(chars)
        spans = []
        start = None
        for index, bold in enumerate([*flags, False]):
            if bold and start is None:
                start = index
            elif not bold and start is not None:
                left, right = start, index
                while left < right and text[left].isspace():
                    left += 1
                while right > left and text[right - 1].isspace():
                    right -= 1
                if left < right:
                    spans.append((left, right))
                start = None
        self.blocks.append(
            DescriptionBlock(
                kind=kind,
                text=text,
                bold=tuple(spans),
                ordinal=self.number if kind == "numbered" else None,
            )
        )

    def handle_starttag(self, tag, attrs):
        self.event()
        if tag in HIDDEN_TAGS:
            self.hidden.append(tag)
            if len(self.hidden) > 64:
                raise ValueError("Formatting depth")
            return
        if self.hidden:
            return
        if tag in {"table", "pre", "code", "dl", "blockquote"}:
            raise ValueError("Unsupported structure")
        if tag in BLOCK_TAGS:
            self.flush()
        if tag in {"strong", "b"}:
            if len(self.strong) >= 16:
                raise ValueError("Formatting depth")
            self.strong.append(tag)
        if tag in {"ul", "ol"}:
            if self.list_kind is not None:
                raise ValueError("Nested list")
            self.list_kind = "bullet" if tag == "ul" else "numbered"
            options = dict(attrs)
            if tag == "ol" and ("reversed" in options or options.get("type", "1") != "1"):
                raise ValueError("Unsupported numbering")
            self.number = self.ordinal(options.get("start", "1"))
        if tag == "li":
            if self.list_kind is None or self.item is not None:
                raise ValueError("Unbound list item")
            if "value" in dict(attrs):
                self.number = self.ordinal(dict(attrs)["value"])
            self.item = []
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.heading = True

    @staticmethod
    def ordinal(value):
        if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,5}", value):
            raise ValueError("Invalid numbering")
        return int(value)

    def handle_endtag(self, tag):
        self.event()
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
            return
        if tag in BLOCK_TAGS:
            self.flush()
        if tag in {"strong", "b"}:
            if not self.strong or self.strong.pop() != tag:
                raise ValueError("Unbalanced emphasis")
        if tag == "li":
            if self.item is None:
                raise ValueError("Unbalanced list")
            if self.item:
                chars, flags = zip(*self.item, strict=True)
                self.emit(chars, flags, self.list_kind)
            self.item = None
            self.number += 1
        if tag in {"ul", "ol"}:
            expected = "bullet" if tag == "ul" else "numbered"
            if self.item is not None or self.list_kind != expected:
                raise ValueError("Unclosed list item")
            self.list_kind = None
        if tag.startswith("h") and tag in BLOCK_TAGS:
            self.heading = False

    def handle_data(self, data):
        self.event()
        if not self.hidden:
            self.line.extend((char, bool(self.strong)) for char in re.sub(r"\s+", " ", data))


def format_description(text: str | None, markup: str | None = None) -> DescriptionView:
    fallback = DescriptionView(
        origin="plain_text",
        blocks=((DescriptionBlock(kind="paragraph", text=text),) if text is not None else ()),
    )
    if not markup or text is None:
        return fallback
    try:
        if len(markup.encode("utf-8")) > 300000:
            return fallback
        if description_text(markup) != text:
            return fallback
        for escaped in (DOUBLE_ESCAPED_TAG, ESCAPED_TAG):
            if HTML_TAG.search(markup):
                break
            if escaped.search(markup):
                markup = unescape(markup)
        parser = _Structure()
        parser.feed(markup)
        parser.close()
        parser.flush()
        if parser.item is not None or parser.strong or parser.hidden or parser.list_kind:
            return fallback
        if "\n".join(block.text for block in parser.blocks) != text:
            return fallback
        return DescriptionView(origin="source_markup", blocks=tuple(parser.blocks))
    except (ValueError, TypeError, RecursionError, UnicodeError):
        return fallback


def _escape(text):
    # Escape every ASCII punctuation symbol, including links, images, HTML, math and emoji syntax.
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", text)


def block_markdown(block: DescriptionBlock) -> str:
    """Only our fixed formatting delimiters are active; every source fragment is escaped."""
    pieces, position = [], 0
    for start, end in block.bold:
        if not position <= start < end <= len(block.text):
            raise ValueError("Invalid emphasis span")
        pieces.extend(
            (_escape(block.text[position:start]), "**", _escape(block.text[start:end]), "**")
        )
        position = end
    pieces.append(_escape(block.text[position:]))
    content = "".join(pieces).replace("\n", "  \n")
    if block.kind == "heading":
        return "#### " + content
    if block.kind == "bullet":
        return "- " + content.replace("\n", "\n    ")
    if block.kind == "numbered":
        if type(block.ordinal) is not int or not 1 <= block.ordinal <= 999999:
            raise ValueError("Invalid list ordinal")
        return f"{block.ordinal}. " + content.replace("\n", "\n    ")
    return content
