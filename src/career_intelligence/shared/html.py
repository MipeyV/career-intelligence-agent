"""Existing source text normalization, shared without semantic changes."""

import re
from html import unescape
from html.parser import HTMLParser

BLOCK_TAGS = {
    "article",
    "blockquote",
    "br",
    "div",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "li",
    "ol",
    "p",
    "section",
    "table",
    "td",
    "tr",
    "ul",
}
HIDDEN_TAGS = {"script", "style", "template", "noscript"}
HTML_TAG = re.compile(r"(?i)</?[a-z][\w:-]*(?=[\s/>])")
ESCAPED_TAG = re.compile(r"(?i)&lt;/?[a-z][\w:-]*(?=[\s/&]|\Z)")
DOUBLE_ESCAPED_TAG = re.compile(r"(?i)&amp;lt;/?[a-z][\w:-]*(?=[\s/&]|\Z)")


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.hidden: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in HIDDEN_TAGS:
            self.hidden.append(tag)
        elif tag in BLOCK_TAGS and not self.hidden:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(re.sub(r"\s+", " ", data))


def description_text(html: str | None) -> str | None:
    if html is None:
        return None
    # Decode outer HTML escaping, leaving inline entities to the HTML parser.
    for escaped_tag in (DOUBLE_ESCAPED_TAG, ESCAPED_TAG):
        if HTML_TAG.search(html):
            break
        if escaped_tag.search(html):
            html = unescape(html)
    parser = _PlainText()
    parser.feed(html)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line) or None
