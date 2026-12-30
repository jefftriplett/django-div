"""to_markdown() and from_markdown()."""

import pytest

from django_div import (
    H1,
    H2,
    A,
    B,
    Blockquote,
    Br,
    Code,
    Comment,
    Div,
    Em,
    Fragment,
    Hr,
    Img,
    Li,
    Ol,
    P,
    Pre,
    Script,
    Span,
    Strong,
    Table,
    Tag,
    Tbody,
    Td,
    Text,
    Th,
    Thead,
    Tr,
    Ul,
    from_html,
    parse,
)
from django_div.markdown import from_markdown, to_markdown

# --- blocks -----------------------------------------------------------------


def test_headings():
    assert to_markdown(H1("Title")) == "# Title"
    assert to_markdown(H2("Sub")) == "## Sub"


def test_paragraphs_are_separated_by_blank_lines():
    assert to_markdown(Div(P("one"), P("two"))) == "one\n\ntwo"


def test_containers_disappear():
    assert to_markdown(Div(Div(P("deep")))) == "deep"


def test_hr():
    assert to_markdown(Hr()) == "---"


def test_blockquote():
    assert to_markdown(Blockquote(P("a"), P("b"))) == "> a\n>\n> b"


def test_loose_list_items_keep_their_paragraphs():
    """markdown-it renders loose lists as <li><p>...</p></li>."""
    tree = from_html("<ul><li><p>first</p><p>second</p></li><li><p>b</p></li></ul>")
    # One paragraph sits on the marker's line; a second is a second
    # paragraph, indented under the item, not more words on the first.
    assert to_markdown(tree) == "- first\n\n    second\n- b"
    assert to_markdown(from_html("<ul><li><p>a</p></li><li><p>b</p></li></ul>")) == (
        "- a\n- b"
    )


def test_definition_list_keeps_terms_attached():
    tree = from_html("<dl><dt>is_void</dt><dd>Whether it self-closes.</dd></dl>")
    assert to_markdown(tree) == "is_void\n:   Whether it self-closes."


def test_definition_list_separates_groups_with_blank_lines():
    tree = from_html("<dl><dt>a</dt><dd>One.</dd><dt>b</dt><dd>Two.</dd></dl>")
    assert to_markdown(tree) == "a\n:   One.\n\nb\n:   Two."


def test_definition_list_term_with_several_definitions():
    tree = from_html("<dl><dt>a</dt><dd>One.</dd><dd>Also one.</dd></dl>")
    assert to_markdown(tree) == "a\n:   One.\n:   Also one."


def test_code_fence_with_language():
    pre = Pre(Code("if a < b:\n    go()", class_="language-python"))
    assert to_markdown(pre) == "```python\nif a < b:\n    go()\n```"


def test_code_fence_grows_past_backticks_in_content():
    assert to_markdown(Pre("a ``` b")) == "````\na ``` b\n````"


def test_unordered_list():
    assert to_markdown(Ul(Li("one"), Li("two"))) == "- one\n- two"


def test_ordered_list_honors_start():
    assert to_markdown(Ol(Li("three"), Li("four"), start=3)) == "3. three\n4. four"


def test_nested_list_indents():
    tree = Ul(Li("top", Ul(Li("inner"))))
    assert to_markdown(tree) == "- top\n    - inner"


def test_table():
    table = Table(
        Thead(Tr(Th("Name"), Th("Age"))),
        Tbody(Tr(Td("Ana"), Td("33"))),
    )
    assert to_markdown(table) == ("| Name | Age |\n| --- | --- |\n| Ana | 33 |")


def test_table_cells_escape_pipes():
    table = Table(Tr(Th("a|b")))
    assert r"a\|b" in to_markdown(table)


def test_script_and_style_are_dropped():
    assert to_markdown(Div(Script("evil()"), P("kept"))) == "kept"


def test_comments_survive():
    assert to_markdown(Div(Comment(content="note"), P("x"))) == "<!--note-->\n\nx"


# --- inline -----------------------------------------------------------------


def test_inline_wrappers():
    assert to_markdown(P(Em("it"), " and ", Strong("bold"))) == "*it* and **bold**"
    assert to_markdown(P(B("b"))) == "**b**"


def test_links_and_images():
    assert to_markdown(P(A("docs", href="/docs"))) == "[docs](/docs)"
    assert to_markdown(P(A("t", href="/x", title="Tip"))) == '[t](/x "Tip")'
    assert to_markdown(P(Img(src="a.png", alt="A cat"))) == "![A cat](a.png)"


def test_inline_code_grows_past_backticks():
    assert to_markdown(P(Code("uses ` tick"))) == "`` uses ` tick ``"


def test_hard_break():
    assert to_markdown(P("one", Br(), "two")) == "one\\\ntwo"


def test_transparent_inline_tags_flow_through():
    assert to_markdown(P(Span("plain"))) == "plain"


def test_unrepresentable_tags_fall_back_to_html():
    # <video> has no Markdown form; Markdown permits inline HTML.
    assert to_markdown(P(Tag("video", src="a.mp4"))) == '<video src="a.mp4"></video>'


def test_attributes_are_dropped():
    # Lossy on purpose: class and id have no Markdown representation.
    assert to_markdown(P("x", class_="lead", id="intro")) == "x"


def test_list_input_renders_each_root():
    assert to_markdown([H1("A"), P("b")]) == "# A\n\nb"


# --- the pipeline: HTML in, Markdown out ------------------------------------


def test_from_html_to_markdown():
    html = "<article><h1>Title</h1><p>Body with <a href='/x'>a link</a>.</p></article>"
    assert to_markdown(from_html(html)) == "# Title\n\nBody with [a link](/x)."


# --- from_markdown ----------------------------------------------------------


def test_from_markdown_returns_a_tree():
    tree = from_markdown("# Title\n\nBody text.")
    assert isinstance(tree, list)
    assert tree[0].tag == "h1"
    assert tree[0].text == "Title"


def test_from_markdown_single_root_unwraps():
    item = from_markdown("just a paragraph")
    assert item.tag == "p"


def test_from_markdown_gfm_table_and_strikethrough():
    items = from_markdown("| a |\n| --- |\n| b |\n\n~~gone~~")
    table = items[0]
    assert table.tag == "table"
    assert table.find("td").text == "b"
    assert items[1].find("s") is not None


def test_markdown_round_trip_is_stable():
    source = "# Title\n\n- one\n- two\n\n> quoted"
    once = to_markdown(from_markdown(source))
    assert to_markdown(from_markdown(once)) == once


def test_to_markdown_of_docstring_example():
    assert to_markdown(Div(H1("Title"), P("Body text."))) == "# Title\n\nBody text."


# --- tables, thoroughly ------------------------------------------------------


def test_table_alignment_round_trips():
    source = "| L | C | R |\n| :-- | :-: | --: |\n| a | b | c |"
    assert to_markdown(from_markdown(source)) == source


def test_table_alignment_from_style_mapping():
    table = Table(Tr(Th("R", style={"text_align": "right"})), Tr(Td("1")))
    assert to_markdown(table) == "| R |\n| --: |\n| 1 |"


def test_table_alignment_from_legacy_align_attr():
    table = Table(Tr(Th("C", align="center")), Tr(Td("1")))
    assert to_markdown(table) == "| C |\n| :-: |\n| 1 |"


def test_nested_table_rows_do_not_leak():
    inner = Table(Tr(Td("inner")))
    out = to_markdown(Table(Tr(Th("h")), Tr(Td(inner))))
    assert out.count("inner") == 1, "the nested table must appear exactly once"
    assert "<table>" in out, "as HTML inside the cell"


def test_headerless_table_gets_an_empty_header():
    out = to_markdown(Table(Tr(Td("a"), Td("b")), Tr(Td("c"), Td("d"))))
    assert out.splitlines()[0] == "|  |  |"
    assert "| a | b |" in out, "data stays data"


def test_thead_tbody_tfoot_render_in_that_order():
    from django_div import Tbody, Tfoot, Thead

    table = Table(
        Tfoot(Tr(Td("foot"))),
        Thead(Tr(Th("head"))),
        Tbody(Tr(Td("body"))),
    )
    assert to_markdown(table) == "| head |\n| --- |\n| body |\n| foot |"


def test_caption_becomes_a_paragraph_above():
    from django_div import Caption

    out = to_markdown(Table(Caption("Prices"), Tr(Th("a")), Tr(Td("1"))))
    assert out.startswith("Prices\n\n| a |")


def test_hard_break_in_cell_becomes_br():
    out = to_markdown(Table(Tr(Th("x")), Tr(Td("one", Br(), "two"))))
    assert "| one<br>two |" in out


def test_block_content_in_cell_flattens_with_br():
    out = to_markdown(Table(Tr(Th("h")), Tr(Td(P("one"), P("two")))))
    assert "| one<br>two |" in out


def test_colspan_falls_back_to_html():
    out = to_markdown(Table(Tr(Th("a"), Th("b")), Tr(Td("wide", colspan=2))))
    assert out.startswith("<table>")
    assert 'colspan="2"' in out


def test_ragged_rows_are_padded():
    out = to_markdown(Table(Tr(Th("a"), Th("b")), Tr(Td("only"))))
    assert "| only |  |" in out


def test_inline_markup_in_cells():
    out = to_markdown(Table(Tr(Th(Em("it"))), Tr(Td(A("x", href="/x")))))
    assert "| *it* |" in out
    assert "| [x](/x) |" in out


# --- documented reading examples ---------------------------------------------


def test_reading_gives_searchable_typed_trees():
    doc = from_markdown("# Guide\n\nSee [the docs](/docs) and [the api](/api).")
    links = [(a.text, a.attrs["href"]) for a in doc[1].find_all("a")]
    assert links == [("the docs", "/docs"), ("the api", "/api")]


def test_edit_markdown_structurally_and_write_it_back():
    doc = from_markdown("# Title\n\n## Section\n\nBody.")
    for item in doc:
        if item.tag in ("h1", "h2"):
            item.tag = f"h{int(item.tag[1]) + 1}"  # demote one level
    assert to_markdown(doc) == "## Title\n\n### Section\n\nBody."


def test_read_markdown_then_serialize():
    doc = from_markdown("# Title")
    assert doc.model_dump()["tag"] == "h1"


def test_reading_fenced_code_keeps_language_and_content():
    doc = from_markdown("```python\nif a < b:\n    go()\n```")
    assert doc.tag == "pre"
    assert doc.find("code").attrs["class"] == "language-python"
    assert to_markdown(doc) == "```python\nif a < b:\n    go()\n```"


def test_doctype_is_dropped_in_markdown():
    from django_div import Doctype

    assert to_markdown([Doctype(), H1("Title")]) == "# Title"


# --- the documented tables stay in sync -------------------------------------


def read_markdown_tables():
    """The tables under 'Element tables' in docs/markdown.md, by section."""
    import pathlib
    import re

    root = pathlib.Path(__file__).parent.parent
    text = (root / "docs/markdown.md").read_text()
    section = text.split("#### Element tables", 1)[1].split("\n### ", 1)[0]
    sets = {
        name: set(re.findall(r"`(\w+)`", members))
        for name, _effect, members in re.findall(
            r"^\| `(\w+)` \|([^|]*)\|([^|]*)\|$", section, re.MULTILINE
        )
    }
    pairs = re.findall(r"^\| `(\w+)` \| (.+?) \|$", section, re.MULTILINE)
    return sets, dict(pairs)


def test_documented_container_transparent_and_drop_sets_match():
    from django_div.markdown import CONTAINER_TAGS, DROP_TAGS, TRANSPARENT_TAGS

    sets, _ = read_markdown_tables()
    assert sets["CONTAINER_TAGS"] == set(CONTAINER_TAGS)
    assert sets["TRANSPARENT_TAGS"] == set(TRANSPARENT_TAGS)
    assert sets["DROP_TAGS"] == set(DROP_TAGS)


def test_documented_inline_wrappers_match():
    from django_div.markdown import INLINE_WRAPPERS

    _, pairs = read_markdown_tables()
    for tag, (left, right) in INLINE_WRAPPERS.items():
        rendered = f"{left}x{right}"
        expected = f"`{rendered}`" if rendered != "x" else "`x` (unwrapped)"
        assert pairs[tag] == expected, tag


def test_documented_heading_prefixes_match():
    from django_div.markdown import HEADING_TAGS

    _, pairs = read_markdown_tables()
    for tag, prefix in HEADING_TAGS.items():
        assert pairs[tag] == f"`{prefix}`", tag


@pytest.mark.parametrize(
    "classes",
    [
        ["other", "language-python"],
        {"language-ruby": False, "language-python": True},
        ("language-python",),
    ],
)
def test_code_fence_language_accepts_class_collections(classes):
    assert to_markdown(Pre(Code("x", class_=classes))) == "```python\nx\n```"


def test_list_partition_does_not_compare_subtrees():
    class NoEquality(Ul):
        def __eq__(self, other):
            raise AssertionError("partition must not compare trees")

    # A subclass of a model gets its fields as a synthesized constructor in a
    # type checker's eyes, whatever __init__ it inherits.
    nested = [
        NoEquality(Li(str(i)))  # ty: ignore[missing-argument, too-many-positional-arguments]
        for i in range(20)
    ]
    tree = Ul(Li("parent", *nested, " tail"))
    # Document order is kept: text after the nested lists comes after them.
    assert to_markdown(tree) == (
        "- parent\n" + "\n".join(f"    - {i}" for i in range(20)) + "\n\n    tail"
    )


# --- inline runs, list item blocks, and link escaping ------------------------


def test_inline_siblings_of_a_container_are_one_paragraph():
    # A container used to render every child as its own block, so a line of
    # text with one bold word in it came out as three paragraphs.
    assert to_markdown(Div("Hello ", B("world"), " again")) == "Hello **world** again"
    assert to_markdown([Text(content="a "), Em("b"), Text(content=" c")]) == "a *b* c"
    assert to_markdown(Fragment("a ", Fragment(Code("b")), " c")) == "a `b` c"


def test_a_block_still_ends_the_paragraph_around_it():
    tree = Div("before ", B("x"), P("para"), "after ", A("y", href="/y"))
    assert to_markdown(tree) == "before **x**\n\npara\n\nafter [y](/y)"


def test_whitespace_between_blocks_is_not_a_paragraph():
    tree = from_html("<div>\n  <p>a</p>\n  <p>b</p>\n</div>")
    assert to_markdown(tree) == "a\n\nb"


def test_a_br_among_inline_content_is_a_hard_break():
    assert to_markdown(Div("a", Br(), "b")) == "a\\\nb"
    # At either end of a paragraph it breaks nothing.
    assert to_markdown(Div(Br(), "a", Br(), " ")) == "a"
    assert to_markdown(Div(Br())) == ""


@pytest.mark.parametrize("start", ["x", "", "1.5", None, True])
def test_a_list_start_that_is_not_a_number_counts_from_one(start):
    assert to_markdown(Tag("ol", Li("a"), Li("b"), start=start)) == "1. a\n2. b"


def test_a_numeric_list_start_is_still_honored():
    assert to_markdown(Ol(Li("a"), Li("b"), start=" 5 ")) == "5. a\n6. b"
    assert to_markdown(Ol(Li("a"), start=7)) == "7. a"


def test_blocks_inside_a_list_item_are_indented_under_it():
    tree = Ul(
        Li(P("a"), Pre(Code("x = 1\ny = 2", class_="language-py")), P("after")),
        Li("b", Blockquote(P("q"))),
    )
    assert to_markdown(tree) == (
        "- a\n\n    ```py\n    x = 1\n    y = 2\n    ```\n\n    after\n- b\n\n    > q"
    )


def test_a_list_item_that_opens_with_a_fence_starts_it_on_the_next_line():
    assert to_markdown(Ul(Li(Pre(Code("x\n  y"))))) == (
        "-\n    ```\n    x\n      y\n    ```"
    )


@pytest.mark.parametrize(
    "source",
    [
        "- a\n\n  para2\n- b\n",
        "- a\n\n  ```py\n  x=1\n    y=2\n  ```\n",
        "- ```\n  x\n    y\n  ```\n- b\n",
        "1. a\n   > q\n2. b\n",
        "- a\n  - b\n\n    c\n  - d\n",
        "100. a\n\n     b\n",
    ],
)
def test_list_item_blocks_survive_a_round_trip(source):
    def shape(tree):
        # Without the <p> a loose item wraps its text in, and with runs of
        # whitespace folded: a tight item can come back loose, which changes
        # both and means nothing.
        items = tree if isinstance(tree, list) else [tree]
        return [
            (item.tag, " ".join(item.text.split()))
            for root in items
            for item in root.walk()
            if isinstance(item, Tag) and item.tag != "p"
        ]

    tree = from_markdown(source)
    again = from_markdown(to_markdown(tree))
    assert shape(again) == shape(tree)
    assert "<" not in to_markdown(tree), "nothing fell back to raw HTML"


@pytest.mark.parametrize(
    ("link", "expected"),
    [
        (A("x", href="/plain"), "[x](/plain)"),
        (A("x", href="/wiki/A_(b)"), "[x](/wiki/A_(b))"),
        (A("x", href="/x y"), "[x](</x y>)"),
        (A("x", href="/x(y"), "[x](</x(y>)"),
        (A("x", href="/x)y"), "[x](</x)y>)"),
        (A("x", href="<odd>"), "[x](<\\<odd\\>>)"),
        (A("x", href="/a\nb"), "[x](/a%0Ab)"),
        (A("x"), "[x]()"),
        (A("x", title="t"), '[x](<> "t")'),
        (A("x", href="/x", title='say "hi"'), '[x](/x "say \\"hi\\"")'),
        (A("x", href="/x", title="a\\b"), '[x](/x "a\\\\b")'),
        (A("a]b", href="/x"), "[a\\]b](/x)"),
        (A("a[b", href="/x"), "[a\\[b](/x)"),
        (A("[a]", href="/x"), "[[a]](/x)"),
        (A(Img(src="i.png", alt="alt"), href="/x"), "[![alt](i.png)](/x)"),
        (Img(src="a b.png", alt="x]y"), "![x\\]y](<a b.png>)"),
        (Img(src="i.png", alt="a", title='q"r'), '![a](i.png "q\\"r")'),
    ],
)
def test_link_parts_are_escaped_only_where_they_must_be(link, expected):
    assert to_markdown(P(link)) == expected


@pytest.mark.parametrize(
    "link",
    [
        A("a]b", href="/x y(z", title='q"r\\s'),
        A("a[b", href="/wiki/A_(b)", title="plain"),
        A("x", href="/a)b", title="t"),
        A("x", href="<odd>"),
        A("x", title="only a title"),
    ],
)
def test_escaped_links_read_back_as_the_same_link(link):
    from urllib.parse import unquote

    again = from_markdown(to_markdown(P(link))).find("a")
    assert again.text == link.text
    # markdown-it percent-encodes what it reads; the destination is the same.
    assert unquote(again.attrs.get("href", "")) == link.attrs.get("href", "")
    assert again.attrs.get("title") == link.attrs.get("title")


# --- text that looks like Markdown ------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "2 * 3 < 4 & 5",
        "snake_case and C#",
        "a [note] here",
        "well-known - really",
        "AT&T 1.5 ~ 2",
        "C:\\dir",
    ],
)
def test_ordinary_text_is_not_escaped(text):
    assert to_markdown(P(text)) == text


@pytest.mark.parametrize(
    "text",
    [
        "<img src=x onerror=alert(1)>",
        "\\<b>",
        "</p><!-- x --><?php",
        "<https://example.test>",
        "&lt; &#60; &amp;",
        "# no",
        "#",
        "- no",
        "+ no",
        "> no",
        "1. no",
        "12) no",
        "---",
        "a\n---",
        "a\n===",
        "a\n# b",
        "a\n- b",
        "a | b\n--- | ---\n1 | 2",
        "```\nx",
        "~~~\nx",
        "~~x~~",
        "*a* **b**",
        "_a_ __init__",
        "`code`",
        "[x](javascript:alert(1))",
        "![x](y)",
        "[x]: /y",
        "* * *",
        "a\\",
    ],
)
@pytest.mark.parametrize("wrap", [P, Div, Li, Blockquote, H2, Td, B, Span, A])
def test_text_reads_back_as_the_same_text(text, wrap):
    from markdown_it import MarkdownIt

    trees = {
        Li: lambda: Ul(Li(text)),
        Td: lambda: Table(Tr(Td(text))),
        A: lambda: P(A(text, href="/x")),
        B: lambda: P(B(text)),
        Span: lambda: P(Span(text)),
    }
    tree = trees.get(wrap, lambda: wrap(text))()
    # As a renderer that allows HTML would read it: the unsafe case.
    if wrap is H2 and "\n" in text:
        pytest.skip("a heading is one line")
    html = MarkdownIt("js-default", {"html": True}).render(to_markdown(tree))
    page = Div(parse(html))
    assert page.text.split() == text.split()
    plain = {"p", "ul", "li", "blockquote", "h2", "table", "thead", "tbody"}
    plain |= {"tr", "th", "td", "strong", "a", "br"}
    assert {node.tag for node in page.find_all()} <= plain
    assert len(page.find_all("a")) == (wrap is A)


def test_text_split_across_nodes_cannot_form_a_tag():
    assert to_markdown(P("<", "img src=x>")) == "\\<img src=x>"


def test_text_after_a_break_opens_a_line():
    assert to_markdown(P("a", Br(), "# b")) == "a\\\n\\# b"
    assert to_markdown(P(B("a"), " # b")) == "**a** # b"


def test_heading_keeps_trailing_hashes():
    assert from_markdown(to_markdown(H2("a ##"))).text == "a ##"


def test_a_backslash_ending_a_line_in_a_cell_is_not_a_break():
    assert to_markdown(Table(Tr(Td("a\\\nb")))).endswith("| a\\\\ b |")


# --- whitespace, breaks, and content in unusual places -----------------------


@pytest.mark.parametrize(
    "html,expected",
    [
        ("<p><b>bold </b>text</p>", "**bold** text"),
        ("<p>a<i> b</i></p>", "a *b*"),
        ("<p>a<b></b>b<b> </b>c</p>", "ab c"),
        ("<p><b>a<br></b>b</p>", "**a**\\\nb"),
        ("<h1>a<br>b</h1>", "# a b"),
        ("<h2>a\n  b</h2>", "## a b"),
        ("<pre>a<br>b</pre>", "```\na\nb\n```"),
        ("<pre>a <code>b</code> c</pre>", "```\na b c\n```"),
        ("<p><code>a\n\nb<br>c</code></p>", "`a b c`"),
        ("<menu><li>a</li><li>b</li></menu>", "- a\n- b"),
        ("<ul><li>a</li><ul><li>b</li></ul></ul>", "- a\n    - b"),
        ("<ul><li>a</li><p>b</p>c</ul>", "- a\n- b\n- c"),
        ("<dl><div><dt>a</dt><dd>b</dd></div></dl>", "a\n:   b"),
        ("<div><div>a</div>b<section>c</section></div>", "a\n\nb\n\nc"),
    ],
)
def test_nothing_is_lost_or_misread(html, expected):
    assert to_markdown(Div(parse(html))) == expected


@pytest.mark.parametrize("tag", ["div", "span", "b", "blockquote", "a", "q", "table"])
def test_deep_nesting_does_not_overflow(tag):
    tree = Tag(tag, "bottom")
    for _ in range(5000):
        tree = Tag(tag, tree)
    assert "bottom" in to_markdown(tree) or tag == "table"


def test_deep_lists_do_not_overflow_or_change_the_tree():
    tree = Ul(Li("bottom"))
    for _ in range(3000):
        tree = Ul(Li("x", tree))
    before = str(tree)
    assert "bottom" in to_markdown(tree)
    assert str(tree) == before
