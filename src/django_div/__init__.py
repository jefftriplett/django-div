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
that ARIA attributes and the few HTML ones like ``draggable`` render booleans
as explicit "true"/"false" values.
"""

from __future__ import annotations

import json
import re
import warnings
from collections.abc import (
    Callable,
    ItemsView,
    Iterable,
    Iterator,
    KeysView,
    ValuesView,
)
from contextvars import ContextVar
from functools import cache
from html import escape, unescape
from html.parser import HTMLParser
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    SerializeAsAny,
    field_serializer,
    field_validator,
)
from pydantic_core import core_schema

__all__ = [
    "ATTR_NAME_RE",
    "BUILTIN_TAGS",
    "DEPRECATED_ELEMENTS",
    "DOCUMENT_ELEMENTS",
    "EXPERIMENTAL_ELEMENTS",
    "HTML_WHITESPACE",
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
__version__ = "2026.12.2"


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

#: The whitespace HTML collapses: space, tab, LF, FF, CR, and nothing else.
#: Not ``str.strip()``'s idea of it, which also takes U+00A0, and a
#: non-breaking space is content.
HTML_WHITESPACE = " \t\n\f\r"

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
#: these would corrupt them: ``if (a < b)`` is not ``if (a &lt; b)``. That
#: holds in HTML only: inside an <svg> or <math> they are ordinary elements,
#: and render escaped. <plaintext> is left out, since nothing closes it.
RAW_TEXT_ELEMENTS = frozenset(
    {"iframe", "noembed", "noframes", "script", "style", "xmp"}
)

#: Elements that switch a browser out of HTML's parsing rules, and what is
#: inside each that switches it back. An <annotation-xml> may or may not,
#: depending on its attributes, so nothing in it is trusted to.
_FOREIGN_ELEMENTS = {
    "annotation-xml": frozenset[str](),
    "math": frozenset({"mi", "mn", "mo", "ms", "mtext"}),
    "svg": frozenset({"desc", "foreignobject", "title"}),
}

#: A cheap first look for a document wrapper in source text, before paying
#: for a real tokenizer pass: see explicit_wrappers().
WRAPPER_RE = re.compile(r"<(html|head|body)\b", re.IGNORECASE)

#: True while a constructor hands its own fields to Pydantic, so the class
#: restoring validator leaves that one pass alone: see HtmlItem.
_BUILDING: ContextVar[bool] = ContextVar("django_div_building", default=False)

#: What an HTML parser folds to lowercase inside an <svg>, keyed by the folded
#: spelling: the standard's "adjust SVG attributes" table. html5lib applies it;
#: lxml and html.parser do not, so parse() applies it to all three.
_SVG_ATTRIBUTES = {
    name.lower(): name
    for name in (
        "attributeName",
        "attributeType",
        "baseFrequency",
        "baseProfile",
        "calcMode",
        "clipPathUnits",
        "diffuseConstant",
        "edgeMode",
        "filterUnits",
        "glyphRef",
        "gradientTransform",
        "gradientUnits",
        "kernelMatrix",
        "kernelUnitLength",
        "keyPoints",
        "keySplines",
        "keyTimes",
        "lengthAdjust",
        "limitingConeAngle",
        "markerHeight",
        "markerUnits",
        "markerWidth",
        "maskContentUnits",
        "maskUnits",
        "numOctaves",
        "pathLength",
        "patternContentUnits",
        "patternTransform",
        "patternUnits",
        "pointsAtX",
        "pointsAtY",
        "pointsAtZ",
        "preserveAlpha",
        "preserveAspectRatio",
        "primitiveUnits",
        "refX",
        "refY",
        "repeatCount",
        "repeatDur",
        "requiredExtensions",
        "requiredFeatures",
        "specularConstant",
        "specularExponent",
        "spreadMethod",
        "startOffset",
        "stdDeviation",
        "stitchTiles",
        "surfaceScale",
        "systemLanguage",
        "tableValues",
        "targetX",
        "targetY",
        "textLength",
        "viewBox",
        "viewTarget",
        "xChannelSelector",
        "yChannelSelector",
        "zoomAndPan",
    )
}

#: The standard's table of SVG element names that are not all lowercase, keyed
#: the same way. A folded name is an unknown element, which a browser drops.
_SVG_ELEMENTS = {
    name.lower(): name
    for name in (
        "altGlyph",
        "altGlyphDef",
        "altGlyphItem",
        "animateColor",
        "animateMotion",
        "animateTransform",
        "clipPath",
        "feBlend",
        "feColorMatrix",
        "feComponentTransfer",
        "feComposite",
        "feConvolveMatrix",
        "feDiffuseLighting",
        "feDisplacementMap",
        "feDistantLight",
        "feDropShadow",
        "feFlood",
        "feFuncA",
        "feFuncB",
        "feFuncG",
        "feFuncR",
        "feGaussianBlur",
        "feImage",
        "feMerge",
        "feMergeNode",
        "feMorphology",
        "feOffset",
        "fePointLight",
        "feSpecularLighting",
        "feSpotLight",
        "feTile",
        "feTurbulence",
        "foreignObject",
        "glyphRef",
        "linearGradient",
        "radialGradient",
        "textPath",
    )
}

#: SVG elements whose children are HTML again, so the tables stop applying.
_SVG_HTML_POINTS = frozenset({"desc", "foreignObject", "title"})

#: A script start tag as the tokenizer sees one inside a script's comment.
SCRIPT_START_RE = re.compile(r"<script[ \t\n\f\r/>]", re.IGNORECASE)

#: Attributes that spell out "true" and "false", as aria-* does. Left bare
#: or left out, each means something other than what the boolean said:
#: ``draggable`` alone is not draggable, and no ``spellcheck`` is not off.
_TRUE_FALSE_ATTRS = frozenset(
    {"contenteditable", "draggable", "spellcheck", "writingsuggestions"}
)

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


def content_context(tag: str, foreign: str | None) -> str | None:
    """Which foreign element the children of ``tag`` belong to, if any.

    ``foreign`` is the answer for ``tag`` itself: a key of
    _FOREIGN_ELEMENTS, or None in plain HTML. It decides whether <style> and
    friends hold raw text or markup. In doubt it says foreign, which means
    escaping, and escaped text is never live.
    """
    name = tag.lower()
    if foreign is None:
        if name in ("malignmark", "mglyph"):
            return "math"  # stay MathML where the elements around them do not
        return name if name in _FOREIGN_ELEMENTS else None
    if foreign == "math" and name == "annotation-xml":
        return name
    return None if name in _FOREIGN_ELEMENTS[foreign] else foreign


def foreign_text(text: str) -> str:
    """The text a browser sees in a <style> or <script> inside an <svg>.

    lxml and html.parser read those as raw text everywhere. In foreign
    content they are not: character references count, and so do CDATA
    sections, which SVG files wrap their stylesheets in.
    """
    parts = []
    while True:
        before, opener, rest = text.partition("<![CDATA[")
        parts.append(unescape(before))
        if not opener:
            return "".join(parts)
        inside, _, text = rest.partition("]]>")
        parts.append(inside)


@cache
def lazy_type() -> type | None:
    """The base of Django's lazy proxies, or None without Django."""
    try:
        from django.utils.functional import Promise
    except ImportError:
        return None
    return Promise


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
    round trip. A dict naming neither is left for HtmlItem to refuse.
    """
    if not isinstance(value, dict):
        return value
    cls = class_for(value)
    if cls is None:
        return value
    # A dict is a dump even when it sits inside a constructor call
    # (Fragment(children=[{...}])), so it is validated outside the
    # constructor's own pass: see build().
    token = _BUILDING.set(False)
    try:
        return cls.model_validate(value)
    finally:
        _BUILDING.reset(token)


def build(item: BaseModel, **fields: Any) -> None:
    """Hand a constructor's fields to Pydantic, as fields.

    The flag tells HtmlItem's class-restoring validator that this pass
    belongs to a constructor, whose instance already exists and cannot be
    swapped for another class.
    """
    token = _BUILDING.set(True)
    try:
        BaseModel.__init__(item, **fields)
    finally:
        _BUILDING.reset(token)


def class_for(value: dict[str, Any]) -> type[HtmlItem] | None:
    """The class a serialized item names, or None if it names none."""
    if "tag" in value:
        tag = value["tag"]
        return TAG_CLASSES.get(tag, Tag) if isinstance(tag, str) else Tag
    kind = value.get("type")
    return ITEM_CLASSES.get(kind) if isinstance(kind, str) else None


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


@cache
def discriminator(cls: type[HtmlItem]) -> str | None:
    """The ``type`` value a leaf class is known by, or None if it has none.

    ``type`` is the only thing that tells a dumped Text from a dumped
    Comment, so the leaves declare it without a default: a field with no
    default survives ``model_dump(exclude_defaults=True)``, and a dump that
    lost it could not be loaded. Constructors still do not ask for it; it is
    filled in from here.
    """
    field = cls.model_fields.get("type")
    values = getattr(field.annotation, "__args__", ()) if field else ()
    return values[0] if len(values) == 1 and isinstance(values[0], str) else None


def explicit_wrappers(html: str) -> frozenset[str]:
    """Which of <html>, <head>, and <body> the source wrote for itself.

    Read off real start tags by the stdlib tokenizer, so a mention inside a
    comment, a script, or text does not count, and neither does a custom
    element such as <body-x>. The regex only decides whether the pass is
    worth making at all.
    """
    if not WRAPPER_RE.search(html):
        return frozenset()
    found: set[str] = set()

    class Scanner(HTMLParser):
        def handle_starttag(self, tag: str, attrs: Any) -> None:
            if tag in DOCUMENT_ELEMENTS:
                found.add(tag)

    scanner = Scanner()
    scanner.feed(html)
    scanner.close()
    return frozenset(found)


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
    return isinstance(
        value,
        (
            list,
            tuple,
            set,
            frozenset,
            Iterator,
            range,
            KeysView,
            ValuesView,
            ItemsView,
        ),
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
            yield Raw(type="raw", content=child.__html__())
        elif is_collection(child):
            yield from iter_children(child)
        else:
            # str() resolves lazy objects, such as Django's gettext_lazy.
            yield Text(type="text", content=str(child))


def normalize_attr(name: str) -> str:
    """Turn a Python keyword name into its HTML attribute spelling.

    ``class_`` -> ``class``, ``data_test_id`` -> ``data-test-id``. One
    trailing underscore is dropped, so every Python keyword is reachable as
    ``keyword_``; the remaining underscores become hyphens.

    Applied where a name arrives as a Python keyword: constructors,
    with_attrs(), and the search methods. ``attrs`` itself holds HTML
    spellings and renders them as they are, so a name read out of parsed
    markup, underscores and all, goes back out unchanged.

    A lone ``_`` is itself: hyperscript keeps its code in an attribute of
    that name.
    """
    if name == "_":
        return name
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
        from bs4.element import CData, Declaration, NavigableString
        from bs4.element import Comment as SoupComment
        from bs4.element import Doctype as SoupDoctype
        from bs4.element import ProcessingInstruction as SoupInstruction
        from bs4.element import Tag as SoupTag
    except ImportError as exc:  # pragma: no cover - depends on install extras
        raise ImportError("parse() requires beautifulsoup4") from exc

    # Elements are converted shallow and their children attached from this
    # queue afterwards, so document depth is not bounded by the Python stack.
    pending: list[tuple[Any, Tag, bool, str | None]] = []

    # Everything bs4 keeps as a string that is not text on the page.
    not_text = (SoupComment, SoupDoctype, SoupInstruction, CData, Declaration)

    def convert(
        node: Any, *, verbatim: bool = False, foreign: str | None = None
    ) -> HtmlItem | None:
        if isinstance(node, SoupDoctype):
            return Doctype(type="doctype", content=str(node))
        if isinstance(node, SoupComment):
            return Comment(type="comment", content=str(node))
        # HTML has no processing instructions, CDATA sections (outside
        # foreign content), or declarations: the spec reads each as a bogus
        # comment, and so do lxml and html5lib. html.parser reports them as
        # their own string types, which would otherwise land on the page as
        # text, so they are spelled the way the other two spell them.
        if isinstance(node, SoupInstruction):
            return Comment(type="comment", content=f"?{node}")
        if isinstance(node, CData):
            return Comment(type="comment", content=f"[CDATA[{node}]]")
        if isinstance(node, Declaration):
            return Comment(type="comment", content=str(node))
        if isinstance(node, NavigableString):
            return Text(type="text", content=str(node))
        if isinstance(node, SoupTag):
            # A tokenizer accepts attribute names that cannot be written
            # back (<div a"b=1>), and rendering refuses them. Dropped here,
            # so parsing never returns a tree that cannot be rendered.
            attrs = {
                key: " ".join(value) if isinstance(value, list) else value
                for key, value in node.attrs.items()
                if ATTR_NAME_RE.match(key)
            }
            # html.parser lets a NUL through in a tag name, which could not be
            # written back. The standard replaces it, as the others do.
            name = node.name.replace("\x00", "\ufffd")
            cls = TAG_CLASSES.get(name, Tag)
            # model_construct, around every constructor: the names are
            # already HTML spellings, so normalizing them as if they were
            # Python keywords would rewrite data_x to data-x, and parsing
            # reports what a document already contains, which is nobody's
            # choice of element, so a deprecated tag here must not warn.
            item = cls.model_construct(tag=name, attrs=attrs, children=[])
            if node.name not in VOID_ELEMENTS:  # see hoist_from_voids()
                pending.append((node, item, verbatim, foreign))
            return item
        return None

    def convert_children(
        nodes: list[Any],
        *,
        verbatim: bool = False,
        root: bool = False,
        foreign: str | None = None,
    ) -> list[HtmlItem]:
        items: list[HtmlItem] = []
        nodes = hoist_from_voids(nodes)
        for index, node in enumerate(nodes):
            if not verbatim and is_blank_text(node):
                # Whitespace between two siblings is a word break, so keep one
                # space; source indentation around them is noise, so drop it.
                # An element holding nothing but spaces on one line is a word
                # break too (a<span> </span>b); with a newline in it, it is
                # an empty element that was indented.
                between = 0 < index < len(nodes) - 1
                alone = len(nodes) == 1 and not root and "\n" not in node
                if between or alone:
                    items.append(Text(type="text", content=" "))
                continue
            item = convert(node, verbatim=verbatim, foreign=foreign)
            if item is not None:
                items.append(item)
        return items

    def hoist_from_voids(nodes: list[Any]) -> list[Any]:
        """Put what a parser nested in a void element after it instead.

        lxml does not know that <wbr>, <source>, <track>, and <embed> are
        void, so it reads ``a<wbr>b`` as a <wbr> containing "b". A void
        element renders no children, and the text would be lost.
        """
        hoisted = []
        stack = list(reversed(nodes))
        while stack:
            node = stack.pop()
            hoisted.append(node)
            if isinstance(node, SoupTag) and node.name in VOID_ELEMENTS:
                stack.extend(reversed(node.contents))
        return hoisted

    def is_blank_text(node: Any) -> bool:
        is_plain_string = isinstance(node, NavigableString) and not isinstance(
            node, not_text
        )
        return is_plain_string and not str(node).strip(HTML_WHITESPACE)

    explicit = explicit_wrappers(html)

    def unwrap_implicit(items: list[HtmlItem]) -> list[HtmlItem]:
        """Drop <html>/<head>/<body> that the parser invented.

        lxml and html5lib wrap a fragment in a document skeleton, which would
        turn a parse-edit-render round trip into a rewrite. Each wrapper is
        judged on its own: one the source wrote is kept, and what the parser
        added around or inside it is still removed.
        """
        unwrapped = []
        for item in items:
            if not (isinstance(item, Tag) and item.tag in DOCUMENT_ELEMENTS):
                unwrapped.append(item)
            elif item.tag not in explicit:
                unwrapped.extend(unwrap_implicit(item.children))
            else:
                if item.tag == "html":
                    item.children = unwrap_implicit(item.children)
                unwrapped.append(item)
        return unwrapped

    def restore_svg_case(roots: list[HtmlItem]) -> None:
        """Put back the case SVG gives its element and attribute names.

        lxml and html.parser fold every name to lowercase, and a browser
        ignores the folded spelling of ``viewBox`` or ``linearGradient``.
        Inside an <svg> the standard's two tables say what each name was, as
        html5lib already applies them. An HTML integration point holds HTML
        again, so what is inside one is left as the parser reported it.
        """
        stack = [(item, False) for item in roots]
        while stack:
            item, in_svg = stack.pop()
            if not isinstance(item, Tag):
                continue
            is_svg = in_svg or item.tag == "svg"
            if is_svg:
                item.tag = _SVG_ELEMENTS.get(item.tag, item.tag)
                item.attrs = {
                    _SVG_ATTRIBUTES.get(key, key): value
                    for key, value in item.attrs.items()
                }
            # Children stay in SVG content unless this element hands it back.
            inside = item.tag == "svg" or (is_svg and item.tag not in _SVG_HTML_POINTS)
            stack.extend((child, inside) for child in item.children)

    soup = BeautifulSoup(html, parser or best_parser())
    follows_standard = soup.builder.NAME == "html5lib"
    roots = convert_children(soup.contents, root=True)
    while pending:
        soup_node, item, verbatim, foreign = pending.pop()
        name = soup_node.name
        # Verbatim is inherited: whitespace is significant in the whole
        # subtree of a <pre>, including inside the spans a syntax
        # highlighter wraps around each line, not just its direct children.
        item.children = convert_children(
            soup_node.contents,
            verbatim=verbatim or name in PRE_ELEMENTS,
            foreign=content_context(name, foreign),
        )
        if follows_standard or not item.children:
            continue
        # Two things html5lib does and the others leave undone.
        first = item.children[0]
        if name in PRE_ELEMENTS and isinstance(first, Text):
            # A newline right after the start tag is not content.
            first.content = re.sub(r"\A(?:\r\n?|\n)", "", first.content)
            if not first.content:
                del item.children[0]
        elif foreign is not None and name in RAW_TEXT_ELEMENTS:
            for child in item.children:
                if isinstance(child, Text):
                    child.content = foreign_text(child.content)
    restore_svg_case(roots)
    return unwrap_implicit(roots)


def render_attrs(attrs: dict[str, Any]) -> str:
    """Render an attribute dict, leading space included, or ``""`` if empty."""
    parts = []
    for name, value in attrs.items():
        if isinstance(value, bool) and (
            name.startswith("aria-") or name.lower() in _TRUE_FALSE_ATTRS
        ):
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
                render_class(_class_value(attrs))
                if name == "class"
                else render_style(value)
            )
            # An all-false mapping means "no classes", so drop the attribute
            # rather than emitting class="", the way False drops one outright.
            if not value:
                continue
        parts.append(f'{name}="{escape(str(value), quote=True)}"')
    return f" {' '.join(parts)}" if parts else ""


def _class_value(attrs: dict[str, Any]) -> Any:
    """Retain one-shot class iterators for subsequent reads and renders."""
    value = attrs.get("class")
    if isinstance(value, Iterator):
        value = attrs["class"] = list(value)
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

    NaN and the infinities raise ValueError: Python would write them as
    ``NaN`` and ``Infinity``, which are not JSON, and JSON.parse rejects the
    whole payload over one of them.
    """
    text = json.dumps(
        data,
        default=as_json,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )
    return text.translate(JSON_LD_ESCAPES)


def render_style(value: Any) -> str:
    """Accept a string or a {property: value} mapping for ``style``.

    Property names are normalized too, so ``{"font_size": "2rem"}`` becomes
    ``font-size: 2rem``. Custom properties are not: ``--brand_color`` and
    ``--brand-color`` are two different ones.
    """
    if not isinstance(value, dict):
        return str(value)
    return "; ".join(
        f"{name if name.startswith('--') else normalize_attr(name)}: {item}"
        for name, item in value.items()
        if item is not None and item is not False
    )


def resolve_lazy(value: Any) -> Any:
    """Django's lazy strings as the text they stand for, at any depth."""
    promise = lazy_type()
    if promise is None:
        return value
    if isinstance(value, promise):
        return str(value)
    if isinstance(value, dict):
        return {resolve_lazy(k): resolve_lazy(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [resolve_lazy(item) for item in value]
    return value


def script_swallows_end_tag(content: str) -> bool:
    """Would a browser read past the ``</script>`` that follows ``content``?

    Inside a script, ``<!--`` and then ``<script`` puts the tokenizer in a
    state where the next ``</script>`` is only more script, and so is the
    page after it. ``-->`` is the way back out. ``content`` is assumed to
    hold no ``</script`` of its own, which render_raw_text() refuses first.
    """
    start = content.find("<!--")
    while start != -1:
        # From the dashes of the opener, which may double as the closer's:
        # <!--> and <!---> are both complete.
        end = content.find("-->", start + 2)
        if end == -1:
            return SCRIPT_START_RE.search(content, start) is not None
        start = content.find("<!--", end + 3)
    return False


def tag_class(tag: str, *, name: str | None = None) -> type[Tag]:
    """Build a Tag subclass bound to one tag name, so ``Div(...)`` works.

    Defined as a subclass with a fixed ``__init__`` rather than a Pydantic
    field override, which v2 rejects on non-annotated attributes. The result
    is registered in TAG_CLASSES, so parsing knows about custom tags too.
    """
    check_tag_name(tag)
    name = name or tag.replace("-", "_").title().replace("_", "")
    cls = _element_class(tag, name, __name__)
    TAG_CLASSES[tag] = cls
    return cls


def _element_class(tag: str, name: str, module: str) -> type[Tag]:
    """The class tag_class() makes, unregistered: see django_div.svg."""

    def __init__(self, *children: Any, **attrs: Any) -> None:
        warn_element(tag)
        Tag.__init__(self, tag, *children, **attrs)

    __init__.__pydantic_base_init__ = True  # ty: ignore[missing-attribute] - see Tag.__init__

    return type(
        name,
        (Tag,),
        {
            "__init__": __init__,
            "__doc__": f"The HTML <{tag}> element.",
            "__module__": module,
        },
    )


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
    """Base for anything that can appear in an HTML tree.

    A field declared as HtmlItem, or as any class here, holds whatever
    subclass it was given: it dumps that subclass's fields, not the declared
    type's, and validates a dump back to the class it names.
    """

    # Serialize an item as what it is, not as the type a field declared.
    # Without it, a `body: HtmlItem` field dumps a Div as {}.
    model_config = ConfigDict(polymorphic_serialization=True)

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: Any) -> Any:
        # _restore_class has to run ahead of the whole model, where it may
        # answer with a finished instance of another class. A "before" model
        # validator runs inside the model and can only hand back fields, and
        # a "wrap" one costs every constructor call a trip out to Python and
        # back; a before-function around the model schema is neither.
        schema = handler(source)
        outer = core_schema.no_info_before_validator_function(
            cls._restore_class, schema
        )
        # The reference names the model for anything that points at it, so
        # it belongs on whatever is outermost.
        ref = schema.pop("ref", None)
        if ref is not None:
            outer["ref"] = ref
        return outer

    @classmethod
    def _restore_class(cls, value: Any) -> Any:
        """Validate a dumped item as the class it names, not the one asked.

        ``Tag.model_validate({"tag": "div", ...})`` and a field declared as
        ``Tag`` or ``HtmlItem`` would otherwise build the declared class and
        flatten a Div into a plain Tag. Only ever narrows: asking for Div
        gets a Div whatever the dump says. The redirect validates on default
        terms, so ``strict`` and ``context`` do not follow it.
        """
        if _BUILDING.get() or not isinstance(value, dict):
            # A constructor's own pass, whose instance already exists and
            # has had its checks, or an item that is already built.
            return value
        target = class_for(value)
        if target is None:
            if cls is HtmlItem:
                raise ValueError(
                    "not a serialized HTML item: it needs a 'tag', or a 'type' "
                    f"that is one of {', '.join(sorted(ITEM_CLASSES))}"
                )
            kind = discriminator(cls)
            if kind is not None and "type" not in value:
                # Text(content="x"): the class was asked for by name, so it
                # supplies its own discriminator. See discriminator().
                return {"type": kind, **value}
            return value
        if target is not cls and issubclass(target, cls):
            return target.model_validate(value)
        tag = value.get("tag")
        if tag is not None:
            # What Tag.__init__ refuses, for a dump that never went near it.
            check_tag_name(tag)
            if tag in VOID_ELEMENTS and value.get("children"):
                raise ValueError(f"<{tag}> is a void element and cannot have children")
        return value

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

    type: Literal["comment"]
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

    type: Literal["doctype"]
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

    type: Literal["raw"]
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
        # See content_context(). A one-item tuple on the stack puts back the
        # value from before an element that changed it.
        foreign: str | None = None
        while stack:
            node = stack.pop()
            if isinstance(node, str):
                parts.append(node)
            elif isinstance(node, tuple):
                foreign = node[0]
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
                    if node.children:
                        # Construction refuses these; the list is still open
                        # to anyone, and dropping them would hide it.
                        raise ValueError(
                            f"<{node.tag}> is a void element and cannot have children"
                        )
                    parts.append(f"<{node.tag}{attrs} />")
                elif node.is_raw_text and foreign is None:
                    parts.append(
                        f"<{node.tag}{attrs}>{node.render_raw_text()}</{node.tag}>"
                    )
                else:
                    parts.append(f"<{node.tag}{attrs}>")
                    if node.tag in PRE_ELEMENTS and node.starts_with_newline():
                        # A browser skips the first newline, so it takes two
                        # to show one.
                        parts.append("\n")
                    stack.append(f"</{node.tag}>")
                    inside = content_context(node.tag, foreign)
                    if inside != foreign:
                        stack.append((foreign,))
                        foreign = inside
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

    type: Literal["fragment"]

    def __init__(
        self,
        *items: Any,
        children: list[Any] | None = None,
        type: Literal["fragment"] = "fragment",
    ) -> None:
        if items and children is not None:
            raise TypeError("pass positional children or children=, not both")
        build(
            self,
            type=type,
            children=list(iter_children(items)) if children is None else children,
        )

    __init__.__pydantic_base_init__ = True  # ty: ignore[missing-attribute] - see Tag.__init__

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
            raise TypeError(
                "Tag() needs an element name as its first positional argument, "
                "as in Tag('div', ...)"
            )
        check_tag_name(_tag)
        items = list(iter_children(children))
        if items and _tag in VOID_ELEMENTS:
            # Rendering would drop them silently, which hides the mistake.
            raise ValueError(f"<{_tag}> is a void element and cannot have children")
        build(
            self,
            tag=_tag,
            children=items,
            attrs={normalize_attr(key): value for key, value in attrs.items()},
        )

    # Pydantic routes validation through any __init__ a model defines, which
    # would hand a dumped tree's fields to a signature that reads every
    # keyword as an attribute. This is the mark Pydantic's own __init__
    # carries; with it, validation fills the fields directly and never comes
    # through here, so a constructor call is always markup being authored.
    # tests/test_django_div.py holds Pydantic to that.
    __init__.__pydantic_base_init__ = True  # ty: ignore[missing-attribute]

    @field_validator("attrs")
    @classmethod
    def _retain_class_iterators(cls, attrs: dict[str, Any]) -> dict[str, Any]:
        # Retain values before shallow copies or serialization can consume them.
        _class_value(attrs)
        return attrs

    @field_serializer("attrs", when_used="json")
    def _resolve_lazy_attrs(self, attrs: dict[str, Any]) -> dict[str, Any]:
        # A lazy child became Text when the tree was built. A lazy attribute
        # stays lazy until it is rendered, or written out here.
        return resolve_lazy(attrs)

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
        _class_value(clone.attrs)
        return clone

    def starts_with_newline(self) -> bool:
        """Is a line break the very first thing in this element?"""
        for child in _unwrap_fragments(self.children):
            if not isinstance(child, (Text, Raw)):
                return False
            if child.content:
                return child.content[0] in "\r\n"
        return False

    def render_raw_text(self) -> str:
        """Render <script>/<style> content without HTML-escaping it.

        A child containing the element's own closing tag would break out
        and, for a <script>, run as markup. A <script> can also fail to
        close: see script_swallows_end_tag(). Both are refused rather than
        mangled.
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
        if self.tag == "script" and script_swallows_end_tag(content):
            raise ValueError(
                "<script> content cannot contain '<!--' followed by '<script' "
                "with no '-->' after them; the browser would ignore the closing "
                "tag. In a JavaScript string, write '<\\!--' instead"
            )
        return content


class Text(HtmlItem):
    """A run of text. Escaped on render."""

    type: Literal["text"]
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


class JsonScript(Script):  # noqa: F821  # ty: ignore[unresolved-reference] - generated above
    """A script holding JSON data for JavaScript to read with JSON.parse.

    Models are dumped in JSON mode with aliases and null values preserved.
    Keywords become attributes; the default type is application/json.
    Parsing or loading through Tag restores a plain Script.
    """

    def __init__(self, data: Any = None, **attrs: Any) -> None:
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

    __init__.__pydantic_base_init__ = True  # ty: ignore[missing-attribute] - see Tag.__init__


class JsonLd(Script):  # noqa: F821  # ty: ignore[unresolved-reference] - generated above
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
        Tag.__init__(
            self,
            "script",
            render_json_ld(data),
            **{"type": "application/ld+json", **attrs},
        )

    __init__.__pydantic_base_init__ = True  # ty: ignore[missing-attribute] - see Tag.__init__
