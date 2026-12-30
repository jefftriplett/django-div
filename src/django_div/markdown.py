"""Markdown as a second renderer, and Markdown as input.

    >>> from django_div import Div, H1, P
    >>> from django_div.markdown import to_markdown
    >>> print(to_markdown(Div(H1("Title"), P("Body text."))))
    # Title
    <BLANKLINE>
    Body text.

Markdown is a lossy target: attributes like ``class`` and ``id`` have no
representation and are dropped. Text is escaped where Markdown would read it
as markup, so ``&lt;img&gt;`` on a page is still text and not a tag. Elements
with no Markdown equivalent fall back to their HTML, which Markdown allows
inline.

``from_markdown()`` deliberately does not parse Markdown itself: it renders
via markdown-it-py and reads the HTML back with parse(), so its output is the
same kind of tree everything else here uses.

Nothing in this module is imported by ``django_div`` itself.
"""

from __future__ import annotations

import re
from typing import Any

from django_div import (
    HTML_WHITESPACE,
    Comment,
    Doctype,
    Fragment,
    HtmlItem,
    Raw,
    Tag,
    Text,
    _unwrap_fragments,
)

__all__ = [
    "CONTAINER_TAGS",
    "DROP_TAGS",
    "HEADING_TAGS",
    "INLINE_WRAPPERS",
    "TRANSPARENT_TAGS",
    "from_markdown",
    "to_markdown",
]

#: Elements that start a block of their own. Everything else is inline, and
#: consecutive inline siblings are one paragraph: see _blocks().
_BLOCK_TAGS = frozenset(
    [
        "address",
        "blockquote",
        "caption",
        "dd",
        "dl",
        "dt",
        "figcaption",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "legend",
        "li",
        "menu",
        "ol",
        "p",
        "pre",
        "summary",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "ul",
    ]
)

_LIST_TAGS = frozenset({"menu", "ol", "ul"})

#: How many elements deep Markdown is written. Each level takes some of the
#: Python stack, and nothing legible is nested this far. Containers and
#: transparent elements do not count, since they add nothing to the output.
_MAX_DEPTH = 60

#: Blank edges, hard breaks included, around the middle of an inline run.
_EDGES_RE = re.compile(r"((?:\\\n|\s)*)(.*?)((?:(?<!\\)\\\n|\s)*)", re.DOTALL)

#: A backslash, or a character that would end the construct it is inside.
_TITLE_ESCAPE_RE = re.compile(r'([\\"])')
_BRACKET_ESCAPE_RE = re.compile(r"(\\.)|([\[\]])")

#: Characters in text that Markdown would read as markup where they stand.
#: Narrow on purpose, so prose keeps its "2 * 3", "a < b", and snake_case.
_TEXT_ESCAPE_RE = re.compile(
    r"""
    \\(?=[!-/:-@\[-`{-~]|\s*(?:\n|$))    # a backslash that would escape something
    | `
    | (?<!\s)\*|\*(?!\s)                # emphasis, unless spaced on both sides
    | (?<![^\W_])_|_(?![^\W_])          # the same, unless inside a word
    | ~(?=~)|(?<=~)~
    | \](?=[(\[:])                      # the end of a link's text
    | <(?=[A-Za-z/!?]|$)                # a tag or an autolink; $ as more may follow
    | &(?=\#?\w+;)
    """,
    re.VERBOSE,
)

#: What starts a block when it starts a line. The marker is what gets the
#: backslash: before the character, or between a number and its delimiter.
_LINE_START_RE = re.compile(
    r"""
    ([^\S\n]*)(\d{0,9})
    (?=
        (?<!\d)\#{1,6}(?:\s|$)
        | (?<!\d)[-+](?:\s|$)
        | (?<!\d)>
        | (?<!\d)[-:|=][-:|=\ \t]*(?:\n|$)   # a rule, a heading's underline, a table
        | (?<=\d)[.)](?:\s|$)
    )
    """,
    re.VERBOSE,
)

#: Block-level elements with no Markdown equivalent: their children are
#: rendered as blocks and the element itself disappears.
CONTAINER_TAGS = frozenset(
    [
        "article",
        "aside",
        "body",
        "details",
        "dialog",
        "div",
        "fieldset",
        "figure",
        "footer",
        "form",
        "header",
        "hgroup",
        "html",
        "main",
        "nav",
        "search",
        "section",
    ]
)

#: Elements whose content means nothing in a document: dropped entirely.
DROP_TAGS = frozenset({"head", "link", "meta", "script", "style", "template", "title"})

#: Heading tag -> prefix.
HEADING_TAGS = {f"h{n}": "#" * n for n in range(1, 7)}

#: Inline elements that map to a symmetric Markdown wrapper. This is the
#: per-tag reference table; add entries to teach the renderer new inline
#: elements.
INLINE_WRAPPERS = {
    "b": ("**", "**"),
    "del": ("~~", "~~"),
    "em": ("*", "*"),
    "i": ("*", "*"),
    "ins": ("", ""),
    "s": ("~~", "~~"),
    "strong": ("**", "**"),
}

#: Inline elements with no Markdown equivalent whose children flow through
#: unchanged, rather than falling back to HTML.
TRANSPARENT_TAGS = frozenset(
    [
        "abbr",
        "bdi",
        "bdo",
        "cite",
        "data",
        "dfn",
        "kbd",
        "label",
        "mark",
        "output",
        "q",
        "rp",
        "rt",
        "ruby",
        "samp",
        "slot",
        "small",
        "span",
        "sub",
        "sup",
        "time",
        "u",
        "var",
    ]
)


def from_markdown(text: str, *, parser: str | None = None) -> Any:
    """Parse Markdown into a tree, via markdown-it-py.

    Requires the ``markdown`` extra. Returns a single item when the document
    has one root, otherwise a list, exactly like from_html().
    """
    try:
        from markdown_it import MarkdownIt
    except ImportError as exc:  # pragma: no cover - depends on install extras
        raise ImportError("from_markdown() requires markdown-it-py") from exc

    from django_div import parse

    # js-default: CommonMark plus GFM tables and strikethrough, no linkify.
    items = parse(MarkdownIt("js-default").render(text), parser=parser)
    # markdown-it separates blocks with newlines; between block elements that
    # whitespace is a rendering artifact, not content.
    items = [
        item
        for item in items
        if not (isinstance(item, Text) and not item.content.strip())
    ]
    return items[0] if len(items) == 1 else items


def to_markdown(item: HtmlItem | list[HtmlItem]) -> str:
    """Render a tree (or list of trees) as Markdown.

    Lossy by design: attributes without a Markdown home are dropped, and
    unrepresentable elements fall back to their HTML form.
    """
    items = _limit_depth(item if isinstance(item, list) else [item])
    return _render(items)


def _render(items: list[HtmlItem]) -> str:
    return "\n\n".join(text for _, text in _blocks(items))


def _limit_depth(items: list[HtmlItem]) -> list[HtmlItem]:
    """The same items, with whatever is nested past _MAX_DEPTH as plain text.

    Untrusted HTML can nest without limit, and rendering a list in a quote in
    a list recurses. Returned as they are when nothing is that deep.
    """

    def depth_inside(item: HtmlItem, depth: int) -> int:
        counts = isinstance(item, Tag) and not (
            item.tag in CONTAINER_TAGS or item.tag in TRANSPARENT_TAGS
        )
        return depth + counts

    todo = [(item, 0) for item in items]
    while todo:
        item, depth = todo.pop()
        if isinstance(item, (Tag, Fragment)):
            inside = depth_inside(item, depth)
            if inside > _MAX_DEPTH:
                break
            todo.extend((child, inside) for child in item.children)
    else:
        return items

    copied: list[HtmlItem] = []
    levels = [(items, copied, 0)]
    while levels:
        source, target, depth = levels.pop()
        for item in source:
            if not isinstance(item, (Tag, Fragment)):
                target.append(item)
                continue
            inside = depth_inside(item, depth)
            if inside > _MAX_DEPTH:
                target.append(Text(type="text", content=item.get_text(" ")))
                continue
            clone = item.model_copy()
            clone.children = []
            target.append(clone)
            levels.append((item.children, clone.children, inside))
    return copied


def _blocks(items: list[HtmlItem]) -> list[tuple[str, str]]:
    """Split siblings into blocks, as (kind, markdown) pairs.

    Consecutive inline siblings are one paragraph, the way a browser lays
    them out: ``Div("Hello ", B("world"))`` is a single line of text, not a
    paragraph per node. ``kind`` is "list" or "fence" for the two blocks a
    list item has to place with care, and "block" for everything else.
    """
    blocks: list[tuple[str, str]] = []
    run: list[HtmlItem] = []

    def flush() -> None:
        # A <br> at either end of a paragraph breaks nothing, and would
        # leave a stray backslash behind.
        while run and _is_edge_noise(run[-1]):
            run.pop()
        while run and _is_edge_noise(run[0]):
            run.pop(0)
        text = _inline_nodes(run, line_start=True).strip()
        if text:
            blocks.append(("block", text))
        run.clear()

    # Containers and fragments are opened in place, so however deep a page
    # nests its divs, the stack this runs on does not grow. None marks where
    # a container ended, which ends a paragraph.
    stack: list[HtmlItem | None] = list(reversed(items))
    while stack:
        node = stack.pop()
        if node is None:
            flush()
            continue
        if isinstance(node, Fragment):
            stack.extend(reversed(node.children))
            continue
        if isinstance(node, Tag) and node.tag in CONTAINER_TAGS:
            flush()
            stack.append(None)
            stack.extend(reversed(node.children))
            continue
        if _is_inline(node):
            run.append(node)
            continue
        flush()
        text = _block(node)
        if text:
            tag = node.tag if isinstance(node, Tag) else ""
            kind = "list" if tag in _LIST_TAGS else "fence" if tag == "pre" else ""
            blocks.append((kind or "block", text))
    flush()
    return blocks


def _is_edge_noise(item: HtmlItem) -> bool:
    if isinstance(item, Text):
        return not item.content.strip(HTML_WHITESPACE)
    return isinstance(item, Tag) and item.tag == "br"


def _is_inline(item: HtmlItem) -> bool:
    """Does this item flow in a line of text, rather than start a block?"""
    if isinstance(item, Tag):
        return item.tag not in _BLOCK_TAGS and item.tag not in CONTAINER_TAGS
    return isinstance(item, (Text, Raw))


def _block(item: HtmlItem) -> str:
    """Render one block-level item; "" means it contributes nothing."""
    if isinstance(item, Doctype):
        return ""  # a doctype has no meaning in a Markdown document
    if isinstance(item, Text):
        return item.content.strip()
    if isinstance(item, Raw):
        return item.content.strip()
    if isinstance(item, Comment):
        return str(item)  # HTML comments are legal Markdown
    if not isinstance(item, Tag):
        return str(item)

    tag = item.tag
    if tag in DROP_TAGS:
        return ""
    if tag in HEADING_TAGS:
        # Trailing hashes would be read as the heading's closing sequence.
        text = " ".join(_replace_breaks(_inline_children(item), " ").split())
        text = re.sub(r"(?<!\S)(#+)$", r"\\\1", text)
        return f"{HEADING_TAGS[tag]} {text}"
    if tag in ("p", "figcaption", "legend", "caption", "summary", "dt"):
        return _inline_children(item, line_start=True)
    if tag == "dd":
        return f":   {_inline_children(item, line_start=True)}"
    if tag == "dl":
        return _definition_list(item)
    if tag == "hr":
        return "---"
    if tag == "pre":
        return _fence(item)
    if tag == "blockquote":
        inner = _render(item.children)
        return "\n".join(f"> {line}".rstrip() for line in inner.split("\n"))
    if tag in _LIST_TAGS:
        return _list(item)
    if tag == "table":
        return _table(item)
    # No block equivalent: fall back to inline handling, which itself falls
    # back to raw HTML for the truly unrepresentable.
    return _inline(item)


def _definition_list(tag: Tag) -> str:
    """A <dl> as definition-list groups.

    Not a plain container: joining dt and dd as sibling blocks would put a
    blank line between them, and a ``:`` line detached from its term stops
    being a definition list. Within a group the newline is single; between
    groups it is a blank line.
    """
    groups: list[list[str]] = []
    # HTML lets a <div> wrap each group.
    stack = list(reversed(tag.children))
    while stack:
        child = stack.pop()
        if isinstance(child, Fragment) or (
            isinstance(child, Tag) and child.tag == "div"
        ):
            stack.extend(reversed(child.children))
            continue
        if not isinstance(child, Tag):
            continue
        if child.tag == "dt":
            groups.append([_inline_children(child, line_start=True)])
        elif child.tag == "dd":
            if not groups:
                groups.append([])
            groups[-1].append(f":   {_inline_children(child, line_start=True)}")
    return "\n\n".join("\n".join(group) for group in groups)


def _fence(pre: Tag) -> str:
    """A <pre> as a fenced code block, language taken from class=language-*."""
    language = ""
    source: Tag = pre
    content = [
        c
        for c in _unwrap_fragments(pre.children)
        if not (isinstance(c, Text) and not c.content.strip())
    ]
    child = next((c for c in content if isinstance(c, Tag)), None)
    if child is not None and child.tag == "code" and len(content) == 1:
        source = child
    for candidate in (source, pre, child):
        if candidate is None:
            continue
        for token in candidate.classes:
            if token.startswith("language-"):
                language = token.removeprefix("language-")
                break
        if language:
            break
    # Parsed <code> blocks carry a trailing newline; the fence adds its own.
    code = _code_text(source).strip("\n")
    fence = "```"
    while fence in code:
        fence += "`"
    return f"{fence}{language}\n{code}\n{fence}"


def _code_text(item: Tag) -> str:
    """The text of some code, where a <br> is a line break like any other."""
    return "".join(
        node.content if isinstance(node, Text) else "\n"
        for node in item.walk()
        if isinstance(node, Text) or (isinstance(node, Tag) and node.tag == "br")
    )


def _replace_breaks(text: str, new: str) -> str:
    """Swap the hard breaks in some rendered Markdown for something else.

    An odd backslash ends a line; a pair of them is one the text had.
    """
    return re.sub(r"(?<!\\)((?:\\\\)*)\\\n", lambda m: m[1] + new, text)


def _escape_text(text: str, *, line_start: bool = False) -> str:
    """Text as Markdown that reads back as the same text.

    ``line_start`` says the text opens a line, where a few more characters
    mean something: ``# no`` is a heading only there. Lines inside the text
    are checked regardless.
    """
    lines = text.split("\n")
    for index, line in enumerate(lines):
        # Escaped apart from the marker, which gets its own backslash.
        match = _LINE_START_RE.match(line) if index or line_start else None
        prefix = f"{match[0]}\\{line[match.end()]}" if match else ""
        rest = line[match.end() + 1 :] if match else line
        lines[index] = prefix + _TEXT_ESCAPE_RE.sub(r"\\\g<0>", rest)
    return "\n".join(lines)


def _inline(item: HtmlItem, *, line_start: bool = False) -> str:
    """Render one item in inline context."""
    if isinstance(item, Fragment):
        return _inline_nodes(item.children, line_start=line_start)
    if isinstance(item, Text):
        return _escape_text(item.content, line_start=line_start)
    if isinstance(item, Raw):
        return item.content
    if isinstance(item, Comment):
        return str(item)
    if not isinstance(item, Tag):
        return str(item)

    tag = item.tag
    if tag in DROP_TAGS:
        return ""
    if tag in TRANSPARENT_TAGS:
        return _inline_children(item, line_start=line_start)
    if tag in INLINE_WRAPPERS:
        before, after = INLINE_WRAPPERS[tag]
        # A wrapper that writes nothing leaves its text at the line's start.
        inner = _inline_children(item, line_start=line_start and not before)
        if not before:
            return f"{inner}{after}"
        # A marker beside a space marks nothing, so what is blank at either
        # end goes outside, and an element with nothing else gets no marker.
        match = _EDGES_RE.fullmatch(inner)
        assert match is not None  # every part of the pattern can be empty
        start, middle, end = match.groups()
        return f"{start}{before}{middle}{after}{end}" if middle else inner
    if tag == "a":
        text = _link_text(_inline_children(item))
        target = _link_target(item.attrs.get("href"), item.attrs.get("title"))
        return f"[{text}]({target})"
    if tag == "img":
        alt = _link_text(_escape_text(str(item.attrs.get("alt") or "")))
        target = _link_target(item.attrs.get("src"), item.attrs.get("title"))
        return f"![{alt}]({target})"
    if tag == "br":
        return "\\\n"
    if tag == "code":
        # A code span cannot hold a blank line, and shows any other as a space.
        content = re.sub(r"[ \t]*\n\s*", " ", _code_text(item))
        marker = "`"
        while marker in content:
            marker += "`"
        if marker != "`":
            # CommonMark: pad so a leading/trailing backtick in the content
            # cannot merge with the marker; renderers strip one space back.
            content = f" {content} "
        return f"{marker}{content}{marker}"
    # No Markdown form at all: keep the HTML, which Markdown permits inline.
    return str(item)


def _inline_children(item: Tag, *, line_start: bool = False) -> str:
    return _inline_nodes(item.children, line_start=line_start)


def _inline_nodes(nodes: list[HtmlItem], *, line_start: bool = False) -> str:
    """Render siblings in a row, tracking which of them open a line."""
    parts: list[str] = []
    # Opened in place, as in _blocks(), for the same reason.
    stack = list(reversed(nodes))
    while stack:
        node = stack.pop()
        if isinstance(node, Fragment) or (
            isinstance(node, Tag) and node.tag in TRANSPARENT_TAGS
        ):
            stack.extend(reversed(node.children))
            continue
        part = _inline(node, line_start=line_start)
        parts.append(part)
        if part.strip(" \t"):
            line_start = part.rstrip(" \t").endswith("\n")
    return "".join(parts)


def _link_target(url: Any, title: Any) -> str:
    """The part of a link between the parentheses: a destination, and a title.

    A bare destination ends at the first space and must balance its
    parentheses, so one that does neither is written in the ``<...>`` form,
    which allows both. A title is quoted, so its quotes are escaped, and its
    backslashes with them, since a backslash before punctuation is an escape.
    """
    url = "" if url is None or isinstance(url, bool) else str(url)
    # No form of destination can hold a line break.
    url = url.replace("\r", "").replace("\n", "%0A")
    if not _is_bare_destination(url):
        url = "<" + url.replace("<", "\\<").replace(">", "\\>") + ">"
    if title is None or isinstance(title, bool) or not str(title):
        return url
    return f'{url or "<>"} "{_TITLE_ESCAPE_RE.sub(r"\\\1", str(title))}"'


def _is_bare_destination(url: str) -> bool:
    if url.startswith("<") or any(char.isspace() for char in url):
        return False
    depth = 0
    for char in url:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _link_text(text: str) -> str:
    """Link or alt text, with brackets escaped if they would end it early.

    Balanced brackets are left alone: they are legal, and they are what a
    linked image is made of (``[![alt](src)](href)``).
    """
    depth = 0
    for match in _BRACKET_ESCAPE_RE.finditer(text):
        if match[2] is None:
            continue  # already escaped
        depth += 1 if match[2] == "[" else -1
        if depth < 0:
            break
    if depth == 0:
        return text
    return _BRACKET_ESCAPE_RE.sub(lambda m: m[1] or f"\\{m[2]}", text)


def _list(tag: Tag) -> str:
    """A <ul>/<ol> as list items, with each item's blocks indented under it.

    The first block of an item sits on the marker's line and the rest hang
    below it, four spaces in: nested lists directly, anything else after a
    blank line. Four rather than the marker's own width because every
    Markdown dialect accepts four, and some accept nothing less.
    """
    ordered = tag.tag == "ol"
    number = _list_start(tag)
    lines = []
    for children in _list_items(tag):
        marker = f"{number}. " if ordered else "- "
        body = ""
        for index, (kind, text) in enumerate(_blocks(children)):
            if index == 0:
                # A fence on the marker's line would sit two columns left of
                # its own content, which Markdown reads as two spaces of
                # indentation inside the code. An item may open with one
                # empty line, so the fence starts on the next.
                body = f"\n{text}" if kind == "fence" else text
            else:
                body += ("\n" if kind == "list" else "\n\n") + text
        pad = " " * max(4, len(marker))
        first, *rest = body.split("\n")
        lines.append(f"{marker}{first}".rstrip(" ") if rest else f"{marker}{first}")
        lines.extend(f"{pad}{line}" if line else "" for line in rest)
        number += 1
    return "\n".join(lines)


def _list_items(tag: Tag) -> list[list[HtmlItem]]:
    """The contents of each item in a list, including the ones not in an <li>.

    A list placed straight inside another belongs to the item before it,
    which is where a browser shows it. Anything else gets an item of its own.
    """
    items: list[list[HtmlItem]] = []
    for child in _unwrap_fragments(tag.children):
        if isinstance(child, Tag) and child.tag == "li":
            items.append(list(child.children))
        elif isinstance(child, Tag) and child.tag in _LIST_TAGS and items:
            items[-1].append(child)
        elif (isinstance(child, Tag) and child.tag not in DROP_TAGS) or (
            isinstance(child, (Text, Raw)) and child.content.strip()
        ):
            items.append([child])
    return items


def _list_start(tag: Tag) -> int:
    """An <ol>'s first number: its start attribute, or 1 if that is no number."""
    try:
        return int(str(tag.attrs.get("start", 1)).strip())
    except ValueError:
        return 1


def _table(tag: Tag) -> str:
    """A <table> as a GFM pipe table.

    Header and alignment come from the thead/th cells, thead/tbody/tfoot
    render in that order regardless of source order, a caption becomes a
    paragraph above the table, and a headerless table gets an empty header
    row rather than having its first data row promoted. Tables using
    colspan/rowspan have no GFM form and fall back to their HTML.
    """
    caption, head_rows, body_rows, foot_rows = _table_parts(tag)
    all_rows = head_rows + body_rows + foot_rows
    for row in all_rows:
        for cell in _table_cells(row):
            if "colspan" in cell.attrs or "rowspan" in cell.attrs:
                return str(tag)

    header_cells: list[Tag] = []
    if head_rows:
        header_cells = _table_cells(head_rows[0])
        data_rows = head_rows[1:] + body_rows + foot_rows
    elif body_rows and any(cell.tag == "th" for cell in _table_cells(body_rows[0])):
        header_cells = _table_cells(body_rows[0])
        data_rows = body_rows[1:] + foot_rows
    else:
        data_rows = body_rows + foot_rows

    rendered = [[_table_cell(cell) for cell in header_cells]] if header_cells else []
    rendered += [[_table_cell(cell) for cell in _table_cells(row)] for row in data_rows]
    rendered = [row for row in rendered if row]
    if not rendered:
        return ""
    width = max(len(row) for row in rendered)
    padded = [row + [""] * (width - len(row)) for row in rendered]

    if header_cells:
        header, *data = padded
        separator = [_table_alignment(cell) for cell in header_cells]
        separator += ["---"] * (width - len(separator))
    else:
        # GFM requires a header row; an empty one keeps data as data.
        header, data = [""] * width, padded
        separator = ["---"] * width

    lines = ["| " + " | ".join(header) + " |"]
    lines += ["| " + " | ".join(separator) + " |"]
    lines += ["| " + " | ".join(row) + " |" for row in data]
    table = "\n".join(lines)
    if caption is not None:
        return f"{_inline_children(caption, line_start=True)}\n\n{table}"
    return table


def _table_alignment(cell: Tag) -> str:
    """A GFM separator token from a cell's text-align style or align attr."""
    style = cell.attrs.get("style", "")
    if isinstance(style, dict):
        style = ";".join(f"{name}:{value}" for name, value in style.items())
    normalized = str(style).replace(" ", "").replace("_", "-").lower()
    align = str(cell.attrs.get("align", "")).lower()
    if "text-align:center" in normalized or align == "center":
        return ":-:"
    if "text-align:right" in normalized or align == "right":
        return "--:"
    if "text-align:left" in normalized or align == "left":
        return ":--"
    return "---"


def _table_cell(cell: Tag) -> str:
    """One cell as a single line: hard breaks become <br>, pipes escaped."""
    parts = []
    for child in _unwrap_fragments(cell.children):
        if isinstance(child, Tag) and child.tag == "br":
            parts.append("<br>")
        elif isinstance(child, Tag) and (
            child.tag in CONTAINER_TAGS or child.tag == "p"
        ):
            # A block inside a cell has to flatten; <br> keeps the break.
            if parts:
                parts.append("<br>")
            parts.append(_inline_children(child))
        else:
            parts.append(_inline(child))
    text = _replace_breaks("".join(parts), "<br>")
    return " ".join(text.split()).replace("|", r"\|")


def _table_cells(row: Tag) -> list[Tag]:
    return [
        cell
        for cell in _unwrap_fragments(row.children)
        if isinstance(cell, Tag) and cell.tag in ("td", "th")
    ]


def _table_parts(
    tag: Tag,
) -> tuple[Tag | None, list[Tag], list[Tag], list[Tag]]:
    """Split a table into caption and thead/body/tfoot rows.

    Only direct structure is read, never find_all, so rows of a nested
    table stay inside their own table instead of leaking into this one.
    """
    caption = None
    head_rows: list[Tag] = []
    body_rows: list[Tag] = []
    foot_rows: list[Tag] = []
    for child in _unwrap_fragments(tag.children):
        if not isinstance(child, Tag):
            continue
        if child.tag == "caption":
            caption = child
        elif child.tag == "tr":
            body_rows.append(child)
        elif child.tag in ("thead", "tbody", "tfoot"):
            rows = [
                row
                for row in _unwrap_fragments(child.children)
                if isinstance(row, Tag) and row.tag == "tr"
            ]
            if child.tag == "thead":
                head_rows += rows
            elif child.tag == "tfoot":
                foot_rows += rows
            else:
                body_rows += rows
    return caption, head_rows, body_rows, foot_rows
