"""django_div - build and parse HTML in Python with Pydantic models.

Build a tree with the tag classes::

    >>> from django_div import Div, P, A
    >>> print(Div(P("Hello, World!"), A("Click", href="/x"), class_="card"))
    <div class="card"><p>Hello, World!</p><a href="/x">Click</a></div>

Or parse one back out of markup, and get the same kind of tree::

    >>> page = from_html('<div class="card"><a href="/x">Click</a></div>')
    >>> page.find("a").attrs["href"]
    '/x'

Text children are escaped. Void tags self-close. Attribute names are
normalized (``class_`` -> ``class``, ``data_id`` -> ``data-id``), ``True``
renders bare, and ``False``/``None`` drop the attribute entirely, except
ARIA booleans render explicit "true"/"false" values.
"""

from __future__ import annotations

import json
import re
import warnings
from collections.abc import Callable, Iterable, Iterator
from functools import cache
from html import escape
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field, SerializeAsAny, field_validator

__all__ = [
    "ATTR_NAME_RE",
    "BUILTIN_TAGS",
    "DEPRECATED_ELEMENTS",
    "DOCUMENT_ELEMENTS",
    "EXPERIMENTAL_ELEMENTS",
    "ITEM_CLASSES",
    "JSON_LD_ESCAPES",
    "PARSERS",
    "PRE_ELEMENTS",
    "RAW_TEXT_ELEMENTS",
    "TAG_CLASSES",
    "TAG_NAME_RE",
    "VOID_ELEMENTS",
    "Comment",
    "DeprecatedElementWarning",
    "Doctype",
    "ExperimentalElementWarning",
    "Fragment",
    "HtmlItem",
    "JsonLd",
    "JsonScript",
    "Raw",
    "Tag",
    "Text",
    "as_json",
    "best_parser",
    "from_html",
    "is_collection",
    "marker",
    "normalize_attr",
    "parse",
    "render_json_ld",
    "tag_class",
    "warn_element",
    # Generated tag classes are appended at the bottom of this module.
]

# CalVer, YYYY.M.N: month and micro unpadded, micro 1-based per release
# within the month. Adopted before anything shipped to PyPI, so no 0.x or
# SemVer number ever appears there.
__version__ = "2026.10.1"


#: What an attribute name may look like, per the WHATWG HTML syntax rules:
#: no whitespace, quotes, ``>``, ``/``, ``=``, or control characters. Values
#: are escaped on render; names cannot be, so a name that fails this pattern
#: could smuggle a second attribute into the output and must be refused.
ATTR_NAME_RE = re.compile(r'^[^\s"\'>/=\x00-\x1f\x7f]+$')

#: Elements the standard has retired. They are still generated, because real
#: documents still contain them and parsing has to name them something, but
#: writing one by hand warns: see warn_element().
DEPRECATED_ELEMENTS = frozenset(
    {
        "acronym",
        "big",
        "center",
        "dir",
        "fencedframe",
        "font",
        "frame",
        "frameset",
        "marquee",
        "nobr",
        "noembed",
        "noframes",
        "param",
        "plaintext",
        "rb",
        "rtc",
        "strike",
        "tt",
        "xmp",
    }
)

#: Wrappers a parser may invent around a fragment.
DOCUMENT_ELEMENTS = frozenset({"body", "head", "html"})

#: Elements shipping in one engine but not settled across them. Generated so
#: they are usable, and named here so a codebase can find its own bets, but
#: silent unless the warning is asked for: see warn_element().
EXPERIMENTAL_ELEMENTS = frozenset(
    {"camera", "geolocation", "install", "microphone", "model", "usermedia"}
)

#: Keys Pydantic passes back when it re-validates a serialized Tag.
FIELD_KEYS = frozenset({"attrs", "children", "tag", "type"})

#: A hyphen with another right behind it, for Comment: see its __str__.
HYPHEN_RUN_RE = re.compile(r"-(?=-)")

#: Discriminator value -> class, for rebuilding leaves from a dump.
ITEM_CLASSES: dict[str, type[HtmlItem]] = {}

#: Rewrites applied to JSON before it goes inside a <script>. A JSON string
#: may spell any character as \uXXXX, so escaping these changes no data while
#: making "</script" and "<!--" impossible to write. The two line separators
#: are legal in JSON but end a statement in JavaScript. Django's json_script
#: filter escapes the same first three.
JSON_LD_ESCAPES = {
    ord("<"): "\\u003c",
    ord(">"): "\\u003e",
    ord("&"): "\\u0026",
    ord("\u2028"): "\\u2028",
    ord("\u2029"): "\\u2029",
}

#: Parsers to try, best first. lxml is both faster and more correct than the
#: stdlib parser, which nests implicit closes (``<p>a<p>b``) instead of
#: closing them.
PARSERS = ("lxml", "html5lib", "html.parser")

#: Elements whose text content is significant, so parsing keeps it verbatim.
PRE_ELEMENTS = frozenset({"pre", "textarea"})

#: Elements whose content is raw text, never HTML-escaped on render. Escaping
#: these would corrupt them: ``if (a < b)`` is not ``if (a &lt; b)``.
RAW_TEXT_ELEMENTS = frozenset({"script", "style"})

#: Tag name -> generated class, for rebuilding a typed tree from a dump.
TAG_CLASSES: dict[str, type[Tag]] = {}

#: What a tag name may look like: an ASCII letter, then anything the HTML
#: tokenizer keeps inside a tag name, which is everything but whitespace,
#: ``/``, ``>``, and NUL. A name cannot be escaped, so one that fails this
#: pattern could close its own tag and inject attributes or whole elements
#: into the output, and must be refused. Deliberately no narrower than the
#: tokenizer: any name a parser can report renders back unchanged.
TAG_NAME_RE = re.compile(r"^[A-Za-z][^ \t\n\f\r/>\x00]*$")

#: HTML elements that never have children and render self-closed.
VOID_ELEMENTS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "frame",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)


class DeprecatedElementWarning(DeprecationWarning):
    """Raised when building an element the HTML standard has retired.

    A DeprecationWarning subclass, so Python's default filters keep it quiet
    in application code and surface it where it is actionable: test suites,
    the REPL, and ``python -W``. Silence it everywhere with::

        warnings.filterwarnings("ignore", category=DeprecatedElementWarning)
    """


class ExperimentalElementWarning(FutureWarning):
    """Raised when building an element that is not settled across engines.

    Ignored by default, since choosing an experimental element is a bet, not
    a mistake. Ask for it with::

        warnings.filterwarnings("default", category=ExperimentalElementWarning)
    """


# Appended rather than inserted, so it sits behind anything the caller or
# ``python -W`` sets up and never overrides a filter someone chose.
warnings.filterwarnings("ignore", category=ExperimentalElementWarning, append=True)


@cache
def marker() -> Callable[[str], str]:
    """Django's mark_safe if it is installed, otherwise a passthrough.

    Rendering escapes text and attribute values, so output is safe markup by
    construction. Saying so matters in a Django template: ``{{ tag }}`` calls
    ``str()`` on anything that is not already a str *before* it looks for
    ``__html__``, so returning a plain str would get the markup escaped.
    """
    try:
        from django.utils.safestring import mark_safe
    except ImportError:
        return lambda value: value
    return mark_safe


@cache
def best_parser() -> str:
    """The best BeautifulSoup backend installed, preferring correctness.

    Cached: the answer cannot change within a process, and find_spec is too
    slow to pay on every parse() call.
    """
    from importlib.util import find_spec

    for parser in PARSERS:
        if parser == "html.parser" or find_spec(parser.split(".")[0]):
            return parser
    return "html.parser"  # pragma: no cover - html.parser is always present


def as_html_item(value: Any) -> Any:
    """Rebuild an HtmlItem from a plain dict, keeping its original class.

    Children are declared as HtmlItem, which has no fields of its own, so
    Pydantic would otherwise validate every child down to an empty base
    instance. The ``type`` discriminator picks the leaf class and ``tag``
    picks the element class, which makes model_dump/model_validate a real
    round trip.
    """
    if not isinstance(value, dict):
        return value
    if "tag" in value:
        cls = TAG_CLASSES.get(value["tag"], Tag)
        return cls(**value)
    cls = ITEM_CLASSES.get(value.get("type"))
    return cls(**value) if cls else value


def as_json(value: Any) -> Any:
    """Coerce what json.dumps cannot serialize on its own: Pydantic models.

    Pass it as ``json.dumps(value, default=as_json)``. Nested models are
    reached too, so a list of them, or a model with a model field, works
    without dumping each one by hand.
    """
    if isinstance(value, BaseModel):
        # by_alias, because "@context" and "@type" are not Python names and
        # have to be declared as aliases. mode="json" so a datetime, Decimal,
        # or UUID field arrives as a JSON primitive rather than an object
        # json.dumps would choke on next.
        return value.model_dump(by_alias=True, exclude_none=True, mode="json")
    raise TypeError(f"cannot serialize {type(value).__name__} as JSON")


def check_tag_name(tag: Any) -> None:
    """Refuse a tag name that could not be written back as a tag name.

    Checked when an element is built, so the mistake points at the line that
    made it, and again on render, since ``tag`` is a plain field that
    validation or assignment can set without going through a constructor.
    """
    if not isinstance(tag, str) or not TAG_NAME_RE.fullmatch(tag):
        raise ValueError(f"invalid tag name: {tag!r}")


def from_html(html: str, *, parser: str | None = None) -> Any:
    """Parse HTML, returning a single item when there is one root.

    Convenience wrapper over parse(), which always returns a list.
    """
    items = parse(html, parser=parser)
    return items[0] if len(items) == 1 else items


def is_collection(value: Any) -> bool:
    """Is this a group of children to flatten, rather than one child?

    Deliberately a whitelist. Testing for Iterable would walk anything with
    ``__iter__``, and Django's lazy translation proxies have one, so
    ``Div(gettext_lazy("Hi"))`` would render one Text per character.
    """
    return isinstance(value, (list, tuple, set, frozenset, Iterator, range))


def is_field_payload(children: tuple[Any, ...], *, attrs: dict[str, Any]) -> bool:
    """Is this ``__init__`` call Pydantic re-validating a serialized Tag?

    Defining ``__init__`` makes Pydantic v2 route validation through it, so
    ``Tag.model_validate({"tag": "div", ...})`` arrives looking like a call
    with an attribute named ``tag``. Requiring the ``attrs`` key too keeps
    real markup (``Div(tag="x")``) out of this branch.
    """
    return (
        not children
        and "attrs" in attrs
        and "tag" in attrs
        and FIELD_KEYS.issuperset(attrs)
    )


def iter_children(children: Iterable[Any]) -> Iterator[HtmlItem]:
    """Coerce arbitrary children into HtmlItems.

    ``None`` and ``False`` are dropped so inline conditionals work
    (``Div(user and P(user.name))``); collections are flattened so
    comprehensions can be splatted in; anything implementing ``__html__``
    (a Django SafeString, a markupsafe Markup) is trusted as markup; and
    everything else is escaped as text.
    """
    for child in children:
        if child is None or child is False:
            continue
        if isinstance(child, HtmlItem):
            yield child
        elif hasattr(child, "__html__"):
            # Already-safe markup from Django, Jinja2, or another library.
            yield Raw(content=child.__html__())
        elif is_collection(child):
            yield from iter_children(child)
        else:
            # str() resolves lazy objects, such as Django's gettext_lazy.
            yield Text(content=str(child))


def normalize_attr(name: str) -> str:
    """Turn a Python keyword name into its HTML attribute spelling.

    ``class_`` -> ``class``, ``data_test_id`` -> ``data-test-id``. One
    trailing underscore is dropped, so every Python keyword is reachable as
    ``keyword_``; the remaining underscores become hyphens.
    """
    return name.removesuffix("_").replace("_", "-")


def parse(html: str, *, parser: str | None = None) -> list[HtmlItem]:
    """Parse an HTML string into a list of top-level items.

    The result is the same kind of tree the constructors build, so parsed
    markup can be searched, edited, re-rendered, or dumped to JSON::

        page = from_html(response.text)
        for link in page.find_all("a", target="_blank"):
            link.attrs["rel"] = "noopener"
        print(page)

    Requires beautifulsoup4. ``parser`` is handed to BeautifulSoup; it
    defaults to the best backend installed, see best_parser().
    """
    try:
        from bs4 import BeautifulSoup
        from bs4.element import Comment as SoupComment
        from bs4.element import Doctype as SoupDoctype
        from bs4.element import NavigableString
        from bs4.element import Tag as SoupTag
    except ImportError as exc:  # pragma: no cover - depends on install extras
        raise ImportError("parse() requires beautifulsoup4") from exc

    # Elements are converted shallow and their children attached from this
    # queue afterwards, so document depth is not bounded by the Python stack.
    pending: list[tuple[Any, Tag, bool]] = []

    def convert(node: Any, *, verbatim: bool = False) -> HtmlItem | None:
        if isinstance(node, SoupDoctype):
            return Doctype(content=str(node))
        if isinstance(node, SoupComment):
            return Comment(content=str(node))
        if isinstance(node, NavigableString):
            return Text(content=str(node))
        if isinstance(node, SoupTag):
            attrs = {
                key: " ".join(value) if isinstance(value, list) else value
                for key, value in node.attrs.items()
            }
            cls = TAG_CLASSES.get(node.name, Tag)
            # Straight to Tag.__init__, around the generated one: parsing
            # reports what a document already contains, which is nobody's
            # choice of element, so a deprecated tag here must not warn.
            item = cls.__new__(cls)
            Tag.__init__(item, node.name, **attrs)
            pending.append((node, item, verbatim))
            return item
        return None

    def convert_children(nodes: list[Any], *, verbatim: bool = False) -> list[HtmlItem]:
        items: list[HtmlItem] = []
        for index, node in enumerate(nodes):
            if not verbatim and is_blank_text(node):
                # Whitespace between two siblings is a word break, so keep one
                # space; source indentation around them is noise, so drop it.
                if 0 < index < len(nodes) - 1:
                    items.append(Text(content=" "))
                continue
            item = convert(node, verbatim=verbatim)
            if item is not None:
                items.append(item)
        return items

    def is_blank_text(node: Any) -> bool:
        is_plain_string = isinstance(node, NavigableString) and not isinstance(
            node, (SoupComment, SoupDoctype)
        )
        return is_plain_string and not str(node).strip()

    def unwrap_implicit(items: list[HtmlItem]) -> list[HtmlItem]:
        """Drop <html>/<head>/<body> that the parser invented.

        lxml and html5lib wrap a fragment in a document skeleton, which would
        turn a parse-edit-render round trip into a rewrite. Wrappers the
        source actually asked for are kept.
        """
        unwrapped = []
        for item in items:
            if isinstance(item, Tag) and item.tag in DOCUMENT_ELEMENTS:
                unwrapped.extend(unwrap_implicit(item.children))
            else:
                unwrapped.append(item)
        return unwrapped

    soup = BeautifulSoup(html, parser or best_parser())
    roots = convert_children(soup.contents)
    while pending:
        soup_node, item, verbatim = pending.pop()
        # Verbatim is inherited: whitespace is significant in the whole
        # subtree of a <pre>, including inside the spans a syntax
        # highlighter wraps around each line, not just its direct children.
        item.children = convert_children(
            soup_node.contents, verbatim=verbatim or soup_node.name in PRE_ELEMENTS
        )
    if re.search(r"<\s*(html|head|body)\b", html, re.IGNORECASE):
        return roots
    return unwrap_implicit(roots)


def render_attrs(attrs: dict[str, Any]) -> str:
    """Render an attribute dict, leading space included, or ``""`` if empty."""
    parts = []
    for raw_name, value in attrs.items():
        name = normalize_attr(raw_name)
        if name.startswith("aria-") and isinstance(value, bool):
            value = "true" if value else "false"
        if value is False or value is None:
            continue
        if not ATTR_NAME_RE.match(name):
            # Values are escaped below; names cannot be, so a quote or space
            # here would inject a second attribute into the rendered output.
            raise ValueError(f"invalid attribute name: {name!r}")
        if value is True:
            parts.append(name)
            continue
        if name in ("class", "style"):
            value = (
                render_class(_class_value(attrs, raw_name))
                if name == "class"
                else render_style(value)
            )
            # An all-false mapping means "no classes", so drop the attribute
            # rather than emitting class="", the way False drops one outright.
            if not value:
                continue
        parts.append(f'{name}="{escape(str(value), quote=True)}"')
    return f" {' '.join(parts)}" if parts else ""


def _class_value(attrs: dict[str, Any], name: str = "class") -> Any:
    """Retain one-shot class iterators for subsequent reads and renders."""
    value = attrs.get(name)
    if isinstance(value, Iterator):
        value = attrs[name] = list(value)
    return value


def render_class(value: Any) -> str:
    """Accept a string, an iterable, or a {name: bool} mapping for ``class``."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(name for name, keep in value.items() if keep)
    if isinstance(value, Iterable):
        return " ".join(str(item) for item in value if item)
    return str(value)


def render_json_ld(data: Any) -> str:
    """Serialize ``data`` as JSON that is safe to put inside a ``<script>``.

    Pydantic models, dicts, lists, and any mix of them. The escaping is what
    makes it safe, and it is lossless: JSON_LD_ESCAPES only respells
    characters that a JSON string may already spell that way, so json.loads
    hands back exactly what went in.
    """
    text = json.dumps(data, default=as_json, ensure_ascii=False, separators=(",", ":"))
    return text.translate(JSON_LD_ESCAPES)


def render_style(value: Any) -> str:
    """Accept a string or a {property: value} mapping for ``style``.

    Property names are normalized too, so ``{"font_size": "2rem"}`` becomes
    ``font-size: 2rem``.
    """
    if not isinstance(value, dict):
        return str(value)
    return "; ".join(
        f"{normalize_attr(name)}: {item}"
        for name, item in value.items()
        if item is not None and item is not False
    )


def tag_class(tag: str, *, name: str | None = None) -> type[Tag]:
    """Build a Tag subclass bound to one tag name, so ``Div(...)`` works.

    Defined as a subclass with a fixed ``__init__`` rather than a Pydantic
    field override, which v2 rejects on non-annotated attributes. The result
    is registered in TAG_CLASSES, so parsing knows about custom tags too.
    """
    check_tag_name(tag)
    name = name or tag.replace("-", "_").title().replace("_", "")

    def __init__(self, *children: Any, **attrs: Any) -> None:
        if is_field_payload(children, attrs=attrs):
            # Pydantic rebuilding a dumped tree, not markup being authored.
            Tag.__init__(self, **attrs)
            return
        warn_element(tag)
        Tag.__init__(self, tag, *children, **attrs)

    cls = type(
        name,
        (Tag,),
        {
            "__init__": __init__,
            "__doc__": f"The HTML <{tag}> element.",
            "__module__": __name__,
        },
    )
    TAG_CLASSES[tag] = cls
    return cls


def warn_element(tag: str) -> None:
    """Warn if ``tag`` is a retired or unsettled element, else do nothing.

    Called when markup is authored, not when it is parsed or deserialized,
    so the warning always points at a line someone can change. Warnings
    de-duplicate per call site, so a tag in a loop reports once.
    """
    if tag in DEPRECATED_ELEMENTS:
        warnings.warn(
            f"<{tag}> is deprecated in the HTML standard",
            DeprecatedElementWarning,
            stacklevel=3,
        )
    elif tag in EXPERIMENTAL_ELEMENTS:
        warnings.warn(
            f"<{tag}> is experimental and missing from most browsers",
            ExperimentalElementWarning,
            stacklevel=3,
        )


class HtmlItem(BaseModel):
    """Base for anything that can appear in an HTML tree."""

    def __html__(self) -> str:
        """Mark output as safe for Django and Jinja2 templates."""
        return str(self)

    def render(self) -> str:
        """Render to a string, marked safe when Django is installed."""
        return str(self)

    def transform(
        self, visitor: Callable[[HtmlItem], HtmlItem | None]
    ) -> HtmlItem | None:
        """Copy a tree and visit children before parents, including the root.

        Return a node to keep/replace it, None to remove it, or a Fragment
        for multiple siblings. Replacements are not visited again. Each
        original occurrence is copied; nested attribute values remain shared.
        """
        stack: list[tuple[HtmlItem, bool]] = [(self, False)]
        results: list[HtmlItem | None] = []
        while stack:
            node, ready = stack.pop()
            if not ready:
                clone = node.model_copy()
                if isinstance(clone, Tag):
                    clone.attrs = dict(clone.attrs)
                if isinstance(clone, _Container):
                    clone.children = list(clone.children)
                    stack.append((clone, True))
                    stack.extend((child, False) for child in reversed(clone.children))
                    continue
                node = clone
            elif isinstance(node, _Container):
                count = len(node.children)
                if count:
                    children = results[-count:]
                    del results[-count:]
                    node.children = [child for child in children if child is not None]
            result = visitor(node)
            if result is not None and not isinstance(result, HtmlItem):
                raise TypeError("transform visitor must return an HtmlItem or None")
            results.append(result)
        return results[0]


class Comment(HtmlItem):
    """An HTML comment.

    Comment text has three syntax rules, each neutralized on render rather
    than escaped, since a comment is not an escaping context: it must not
    contain ``--`` (would end the comment early), must not start with ``>``
    or ``->`` (HTML5 reads ``<!-->`` and ``<!--->`` as complete comments, so
    the rest would parse as live markup), and must not end with ``-``.

    Every hyphen that is followed by another gets a space after it, so no
    run of hyphens survives at any length: ``--->`` becomes ``- - ->``.
    """

    type: Literal["comment"] = "comment"
    content: str

    def __str__(self) -> str:
        # Not str.replace("--", "- -"): that pairs hyphens off from the left
        # and leaves the odd one touching what follows, so "--->" came out as
        # "- -->" and ended the comment.
        content = HYPHEN_RUN_RE.sub("- ", self.content)
        if content.startswith((">", "->")):
            content = " " + content
        if content.endswith("-"):
            content += " "
        return marker()(f"<!--{content}-->")


class Doctype(HtmlItem):
    """A document type declaration. Defaults to the HTML5 doctype.

    ``content`` is what follows ``<!DOCTYPE``: ``html`` for every modern
    document, or a legacy public/system identifier string when parsing old
    markup. A ``>`` in the content would end the declaration early and leak
    the rest into the document, so rendering refuses it.
    """

    type: Literal["doctype"] = "doctype"
    content: str = "html"

    def __str__(self) -> str:
        if ">" in self.content:
            raise ValueError(
                "doctype content cannot contain '>'; it would end the declaration"
            )
        return marker()(f"<!DOCTYPE {self.content}>")


class Raw(HtmlItem):
    """Pre-trusted markup, passed through unescaped.

    Never build this from user input.
    """

    type: Literal["raw"] = "raw"
    content: str

    def __str__(self) -> str:
        return marker()(self.content)


class _Container(HtmlItem):
    """Shared tree operations for elements and wrapper-free fragments."""

    # SerializeAsAny keeps subclass fields in model_dump(); Pydantic v2
    # otherwise serializes each child against the declared HtmlItem schema,
    # which has no fields, so a tree would dump as a list of empty dicts.
    children: list[
        SerializeAsAny[Annotated[HtmlItem, BeforeValidator(as_html_item)]]
    ] = Field(default_factory=list)

    @property
    def text(self) -> str:
        """All text in this subtree, unescaped."""
        return "".join(item.content for item in self.walk() if isinstance(item, Text))

    def get_text(self, separator: str = "", *, strip: bool = False) -> str:
        """Join text nodes, optionally stripping each and dropping empty ones.

        The separator goes between text nodes, including inline elements;
        this does not infer block boundaries or insert breaks for <br>.
        """
        parts = (item.content for item in self.walk() if isinstance(item, Text))
        if strip:
            parts = (text for part in parts if (text := part.strip()))
        return separator.join(parts)

    def find(
        self, tag: str | Callable[[Tag], bool] | None = None, **attrs: Any
    ) -> Tag | None:
        """The first descendant tag matching, or None.

        Stops at the first hit rather than walking the whole tree.
        """
        return next(self.iter_find(tag, **attrs), None)

    def find_all(
        self, tag: str | Callable[[Tag], bool] | None = None, **attrs: Any
    ) -> list[Tag]:
        """Every descendant tag matching a name and/or attributes.

        Attribute names take the same Python spelling as the constructor::

            doc.find_all("a", class_="external")
        """
        return list(self.iter_find(tag, **attrs))

    def iter_find(
        self, tag: str | Callable[[Tag], bool] | None = None, **attrs: Any
    ) -> Iterator[Tag]:
        """Find descendant tags by name or predicate, lazily in document order.

        The root is excluded; fragments are traversed but not matched.
        Keyword attributes retain exact equality and filter before predicates.
        """
        wanted = {normalize_attr(key): value for key, value in attrs.items()}
        for item in self.walk():
            if (
                isinstance(item, Tag)
                and item is not self
                and all(item.attrs.get(key) == value for key, value in wanted.items())
                and (tag(item) if callable(tag) else tag is None or item.tag == tag)
            ):
                yield item

    def walk(self) -> Iterator[HtmlItem]:
        """Yield this item, then every descendant, depth first.

        Iterative, so tree depth is not bounded by the Python stack.
        """
        stack: list[HtmlItem] = [self]
        while stack:
            item = stack.pop()
            yield item
            if isinstance(item, _Container):
                stack.extend(reversed(item.children))

    def __str__(self) -> str:
        # An explicit stack rather than recursion, so rendering neither
        # overflows on deep trees nor rebuilds every subtree string at every
        # level. Entries are either items to render or already-final strings
        # (closing tags).
        parts: list[str] = []
        # The root is already inside its base renderer (possibly via super()).
        # Only descendants need dispatch to custom __str__ implementations.
        stack: list[Any] = [self]
        while stack:
            node = stack.pop()
            if isinstance(node, str):
                parts.append(node)
            elif isinstance(node, Fragment) and (
                node is self or type(node).__str__ is Fragment.__str__
            ):
                stack.extend(reversed(node.children))
            elif isinstance(node, Tag) and (
                node is self or type(node).__str__ is Tag.__str__
            ):
                check_tag_name(node.tag)
                attrs = render_attrs(node.attrs)
                if node.is_void:
                    parts.append(f"<{node.tag}{attrs} />")
                elif node.is_raw_text:
                    parts.append(
                        f"<{node.tag}{attrs}>{node.render_raw_text()}</{node.tag}>"
                    )
                else:
                    parts.append(f"<{node.tag}{attrs}>")
                    stack.append(f"</{node.tag}>")
                    stack.extend(reversed(node.children))
            else:
                # A leaf, or a subclass with its own __str__ to honor.
                parts.append(str(node))
        return marker()("".join(parts))


class Fragment(_Container):
    """Sibling items rendered without a wrapping element.

    Accepts the same positional children as Tag. The keyword fields are
    reserved for Pydantic deserialization.
    """

    type: Literal["fragment"] = "fragment"

    def __init__(
        self,
        *items: Any,
        children: list[Any] | None = None,
        type: Literal["fragment"] = "fragment",
    ) -> None:
        if items and children is not None:
            raise TypeError("pass positional children or children=, not both")
        super().__init__(
            type=type,
            children=list(iter_children(items)) if children is None else children,
        )

    def __call__(self, *children: Any) -> Fragment:
        """Return a shallow copy with more children."""
        return self.model_copy(
            update={"children": [*self.children, *iter_children(children)]}
        )


def _unwrap_fragments(children: list[HtmlItem]) -> Iterator[HtmlItem]:
    """Read direct children through fragments, preserving their order."""
    stack = list(reversed(children))
    while stack:
        child = stack.pop()
        if isinstance(child, Fragment):
            stack.extend(reversed(child.children))
        else:
            yield child


class Tag(_Container):
    """An HTML element: a tag name, children, and attributes.

    Children are positional, attributes are keyword arguments::

        Tag("div", Tag("p", "hi"), class_="card")
    """

    type: Literal["tag"] = "tag"
    tag: str
    attrs: dict[str, Any] = Field(default_factory=dict)

    def __init__(
        self, _tag: str | None = None, /, *children: Any, **attrs: Any
    ) -> None:
        # _tag is positional-only and children are variadic, so everything a
        # caller names is an attribute. That frees every possible attribute
        # name, including "tag", and makes the rule enforced by the signature
        # rather than by convention.
        if _tag is None:
            # Pydantic re-validation reaches here with fields as keywords;
            # a caller who passed an element name is always building markup,
            # even if the attributes happen to be named "tag" and "attrs".
            if is_field_payload(children, attrs=attrs):
                super().__init__(**attrs)
                return
            raise TypeError(
                "Tag() needs an element name as its first positional argument, "
                "as in Tag('div', ...)"
            )
        check_tag_name(_tag)
        items = list(iter_children(children))
        if items and _tag in VOID_ELEMENTS:
            # Rendering would drop them silently, which hides the mistake.
            raise ValueError(f"<{_tag}> is a void element and cannot have children")
        super().__init__(
            tag=_tag,
            children=items,
            attrs={normalize_attr(key): value for key, value in attrs.items()},
        )

    @field_validator("attrs")
    @classmethod
    def _retain_class_iterators(cls, attrs: dict[str, Any]) -> dict[str, Any]:
        # Retain values before shallow copies or serialization can consume them.
        for name in attrs:
            if normalize_attr(name) == "class":
                _class_value(attrs, name)
        return attrs

    @property
    def classes(self) -> list[str]:
        """Class tokens in rendering order, from a string, iterable, or mapping."""
        value = _class_value(self.attrs)
        if value is None or isinstance(value, bool):
            return []
        return render_class(value).split()

    def has_class(self, name: str) -> bool:
        """Whether this element has the exact class token."""
        return name in self.classes

    @property
    def is_raw_text(self) -> bool:
        return self.tag in RAW_TEXT_ELEMENTS

    @property
    def is_void(self) -> bool:
        return self.tag in VOID_ELEMENTS

    @classmethod
    def model_validate(cls, obj: Any, **kwargs: Any) -> Tag:
        """Validate, restoring the element class named by ``tag``.

        Children go through as_html_item, but the root is built by whichever
        class was asked, so ``Tag.model_validate`` would flatten a Div into a
        plain Tag without this.
        """
        if cls is Tag and isinstance(obj, dict):
            target = TAG_CLASSES.get(obj.get("tag"))
            if target is not None:
                return target.model_validate(obj, **kwargs)
        return super().model_validate(obj, **kwargs)

    @classmethod
    def model_validate_json(cls, json_data: str | bytes, **kwargs: Any) -> Tag:
        """Parse JSON, restoring the element class named by ``tag``."""
        if cls is Tag:
            return cls.model_validate(json.loads(json_data), **kwargs)
        return super().model_validate_json(json_data, **kwargs)

    def __call__(self, *children: Any) -> Tag:
        """Return a copy with more children, for building in stages."""
        items = [*self.children, *iter_children(children)]
        if self.is_void and items:
            raise ValueError(f"<{self.tag}> is a void element and cannot have children")
        clone = self.model_copy()
        # model_copy is shallow: without these, the clone would share the
        # original's containers, and mutating one would mutate the other.
        clone.attrs = dict(self.attrs)
        clone.children = items
        return clone

    def with_attrs(self, /, **attrs: Any) -> Tag:
        """Return a shallow copy with normalized attribute values replaced.

        Attributes and children have independent containers; existing child
        objects and nested attribute values are shared. Classes are replaced,
        not merged. False and None retain their usual rendering behavior.
        """
        clone = self.model_copy()
        clone.attrs = {**self.attrs, **{normalize_attr(k): v for k, v in attrs.items()}}
        clone.children = list(self.children)
        # As in construction, retain one-shot class values before rendering
        # or serialization can consume them.
        for name in clone.attrs:
            if normalize_attr(name) == "class":
                _class_value(clone.attrs, name)
        return clone

    def render_raw_text(self) -> str:
        """Render <script>/<style> content without HTML-escaping it.

        Nothing can escape a raw text element except its own closing tag, so
        a child containing one would break out and, for a <script>, run as
        markup. That is refused rather than mangled.
        """
        content = "".join(
            child.content if isinstance(child, (Text, Raw)) else str(child)
            for child in _unwrap_fragments(self.children)
        )
        if f"</{self.tag}" in content.lower():
            raise ValueError(
                f"<{self.tag}> content cannot contain '</{self.tag}'; "
                f"it would end the element"
            )
        return content


class Text(HtmlItem):
    """A run of text. Escaped on render."""

    type: Literal["text"] = "text"
    content: str

    def __str__(self) -> str:
        return marker()(escape(self.content))


ITEM_CLASSES.update(
    {
        "comment": Comment,
        "doctype": Doctype,
        "fragment": Fragment,
        "raw": Raw,
        "tag": Tag,
        "text": Text,
    }
)


# Generated element classes. Names are capitalized to stay clear of builtins
# like `input`, `object`, and `map`.
_TAGS = [
    "a",
    "abbr",
    "acronym",
    "address",
    "area",
    "article",
    "aside",
    "audio",
    "b",
    "base",
    "bdi",
    "bdo",
    "big",
    "blockquote",
    "body",
    "br",
    "button",
    "camera",
    "canvas",
    "caption",
    "center",
    "cite",
    "code",
    "col",
    "colgroup",
    "data",
    "datalist",
    "dd",
    "del",
    "details",
    "dfn",
    "dialog",
    "dir",
    "div",
    "dl",
    "dt",
    "em",
    "embed",
    "fencedframe",
    "fieldset",
    "figcaption",
    "figure",
    "font",
    "footer",
    "form",
    "frame",
    "frameset",
    "geolocation",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "head",
    "header",
    "hgroup",
    "hr",
    "html",
    "i",
    "iframe",
    "img",
    "input",
    "ins",
    "install",
    "kbd",
    "label",
    "legend",
    "li",
    "link",
    "main",
    "map",
    "mark",
    "marquee",
    "menu",
    "meta",
    "meter",
    "microphone",
    "model",
    "nav",
    "nobr",
    "noembed",
    "noframes",
    "noscript",
    "object",
    "ol",
    "optgroup",
    "option",
    "output",
    "p",
    "param",
    "picture",
    "plaintext",
    "pre",
    "progress",
    "q",
    "rb",
    "rp",
    "rt",
    "rtc",
    "ruby",
    "s",
    "samp",
    "script",
    "search",
    "section",
    "select",
    "selectedcontent",
    "slot",
    "small",
    "source",
    "span",
    "strike",
    "strong",
    "style",
    "sub",
    "summary",
    "sup",
    "table",
    "tbody",
    "td",
    "template",
    "textarea",
    "tfoot",
    "th",
    "thead",
    "time",
    "title",
    "tr",
    "track",
    "tt",
    "u",
    "ul",
    "usermedia",
    "var",
    "video",
    "wbr",
    "xmp",
]

#: Standard elements MDN has no page for yet, so their docstrings carry no
#: link rather than one that 404s. Sourced from mdn/browser-compat-data,
#: which records a null mdn_url for them.
_UNDOCUMENTED = frozenset({"camera", "install", "microphone", "model", "usermedia"})

for _tag in _TAGS:
    _cls = tag_class(_tag)
    _lines = [f"The HTML <{_tag}> element."]
    if _tag in DEPRECATED_ELEMENTS:
        _lines.append("Deprecated: building one raises DeprecatedElementWarning.")
    elif _tag in EXPERIMENTAL_ELEMENTS:
        _lines.append("Experimental: not settled, and missing from most browsers.")
    if _tag not in _UNDOCUMENTED:
        # Custom elements registered later get no MDN link; these are standard.
        _lines.append(
            f"https://developer.mozilla.org/en-US/docs/Web/HTML/Element/{_tag}"
        )
    _cls.__doc__ = "\n\n".join(_lines)
    globals()[_cls.__name__] = _cls
    __all__.append(_cls.__name__)

del _tag, _cls, _lines

#: The elements this module generates, as opposed to any registered later by
#: tag_class(). TAG_CLASSES grows at runtime; this does not.
BUILTIN_TAGS = frozenset(_TAGS)


class JsonScript(Script):  # noqa: F821 - Script is generated by the loop above
    """A script holding JSON data for JavaScript to read with JSON.parse.

    Models are dumped in JSON mode with aliases and null values preserved.
    Keywords become attributes; the default type is application/json.
    Parsing or loading through Tag restores a plain Script.
    """

    def __init__(self, data: Any = None, **attrs: Any) -> None:
        if is_field_payload((), attrs=attrs):
            Tag.__init__(self, **attrs)
            return

        def encode(value: Any) -> Any:
            if isinstance(value, BaseModel):
                return value.model_dump(by_alias=True, mode="json")
            raise TypeError(f"cannot serialize {type(value).__name__} as JSON")

        content = json.dumps(
            data,
            default=encode,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).translate(JSON_LD_ESCAPES)
        Tag.__init__(self, "script", content, **{"type": "application/json", **attrs})


class JsonLd(Script):  # noqa: F821 - Script is generated by the loop above
    """A ``<script type="application/ld+json">`` holding ``data``.

    Takes any Pydantic model, a dict, a list, or a mix of them::

        >>> print(JsonLd({"@type": "Person", "name": "Ada"}))
        <script type="application/ld+json">{"@type":"Person","name":"Ada"}</script>

    Models are dumped by alias, since "@context" and "@type" are not Python
    names and can only be declared as aliases, and with ``None`` dropped: a
    JSON-LD null is not a value, so writing one only adds bytes. To dump on
    other terms, call model_dump() yourself and hand over the dict.

    The JSON is escaped so no string in it can end the script element or
    open an HTML comment. That matters because a ``<script>`` is raw text: a
    description holding ``</script>`` would otherwise close the tag early
    and leave the rest of the payload on the page as live markup. Handing
    the same JSON to Script() raises instead of injecting, so this closes no
    hole -- it closes the gap where the safe path refused to render.

    Keyword arguments become attributes, ``type`` included, so a different
    JSON media type is one keyword away.

    Parsing or re-validating one gives back a plain Script rather than a
    JsonLd: a tag name maps to a single class, and ``script`` is taken. It
    renders identically, and ``json.loads(tag.text)`` reads the data back.
    """

    def __init__(self, data: Any = None, **attrs: Any) -> None:
        if is_field_payload((), attrs=attrs):
            # Pydantic rebuilding a dumped tree, not markup being authored.
            Tag.__init__(self, **attrs)
            return
        Tag.__init__(
            self,
            "script",
            render_json_ld(data),
            **{"type": "application/ld+json", **attrs},
        )
