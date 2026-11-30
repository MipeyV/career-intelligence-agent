"""Formatting is grounded source presentation, never a semantic interpretation."""

from html import escape

import pytest

from career_intelligence.shared.description import (
    DescriptionBlock,
    block_markdown,
    format_description,
)
from career_intelligence.shared.html import description_text


def test_source_heading_list_and_bold_preserve_all_text():
    markup = (
        "<h2>Requirements</h2><ul><li><p><strong>Python</strong> required.</p>"
        "<p>Or equivalent.</p></li><li>ML preferred.</li></ul><p>Apply manually.</p>"
    )
    text = description_text(markup)
    view = format_description(text, markup)
    assert view.origin == "source_markup"
    assert [block.kind for block in view.blocks] == ["heading", "bullet", "bullet", "paragraph"]
    assert "\n".join(block.text for block in view.blocks) == text
    assert view.blocks[1].text == "Python required.\nOr equivalent."
    assert view.blocks[1].bold == ((0, 6),)
    assert block_markdown(view.blocks[1]).startswith("- **Python** required\\.")


@pytest.mark.parametrize("layers", [0, 1, 2])
def test_escaped_source_and_ordered_numbers(layers):
    markup = '<ol start="3"><li>First</li><li value="7"><b>Second</b></li></ol>'
    for _ in range(layers):
        markup = escape(markup)
    view = format_description(description_text(markup), markup)
    assert view.origin == "source_markup"
    assert [block.ordinal for block in view.blocks] == [3, 7]
    assert block_markdown(view.blocks[1]) == "7. **Second**"


@pytest.mark.parametrize(
    "markup",
    [
        "<ul><li>One<ul><li>Nested</li></ul></li></ul>",
        "<table><tr><td>Keep context</td></tr></table>",
        "<p><b>Unclosed emphasis</p>",
        "<ul><li>Unclosed item</ul>",
        "<ol reversed><li>Last first</li></ol>",
        "<ul><li>A</li></ol>",
        '<ol start="999999"><li>A</li><li>B</li></ol>',
        "<p>text</p>" * 129,
        "<i></i>" * 5001 + "<p>Tail</p>",
        "<b>" * 17 + "Deep" + "</b>" * 17,
    ],
)
def test_unsupported_ambiguous_or_excessive_structure_falls_back_whole(markup):
    text = description_text(markup)
    view = format_description(text, markup)
    assert view.origin == "plain_text" and view.blocks[0].text == text


def test_mismatched_truncated_or_oversized_source_never_repairs_text():
    for markup in ["<p>Wrong source</p>", "<p>Original full source</p>", "x" * 300001, "\ud800"]:
        view = format_description("Original", markup)
        assert view.origin == "plain_text" and view.blocks[0].text == "Original"


def test_scripts_attributes_links_and_markdown_cannot_introduce_active_content():
    markup = (
        '<h2 onclick="PRIVATE">Title</h2><script>PRIVATE_SECRET</script>'
        '<p><img src="https://evil.invalid/image">![x](https://evil.invalid/image) '
        '<a href="javascript:bad()">Link</a> **fake bold** $math$</p>'
    )
    view = format_description(description_text(markup), markup)
    assert view.origin == "source_markup"
    rendered = "\n".join(block_markdown(block) for block in view.blocks)
    assert "PRIVATE" not in rendered and "javascript" not in rendered
    assert "\\!\\[x\\]\\(https\\:" in rendered
    assert "\\*\\*fake bold\\*\\*" in rendered and "\\$math\\$" in rendered


def test_unknown_and_empty_remain_distinct():
    assert format_description(None).blocks == ()
    assert format_description("").blocks[0].text == ""


@pytest.mark.parametrize("spans", [((-1, 2),), ((0, 9),), ((0, 2), (1, 3))])
def test_renderer_rejects_invalid_spans(spans):
    with pytest.raises(ValueError):
        block_markdown(DescriptionBlock(kind="paragraph", text="abc", bold=spans))
