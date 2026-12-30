"""Generate the type stubs, __init__.pyi and svg.pyi, from the live modules.

The element classes are created at runtime (``globals()[...] = cls`` in a
loop), which type checkers cannot see, so ``from django_div import Div`` is
an unresolved import without a stub. This script writes one that declares
every generated class, plus the real functions and constants, so pyright,
ty, and mypy resolve the whole public API.

Run it after changing ``_TAGS``, ``SVG_ELEMENTS``, or the public API::

    just stub

``tests/test_stub.py`` asserts the committed stub matches this script's
output, so a stale stub fails CI.
"""

from __future__ import annotations

import sys
from pathlib import Path

import django_div
from django_div import svg

#: Everything in the stub except the generated element classes. Kept as
#: literal source so signatures stay reviewable; the sync test only guards
#: the parts that are derived (the element classes and ``__all__``).
STATIC = """\
import re
from collections.abc import Callable, Iterator
from typing import Any, Literal

from pydantic import BaseModel

__version__: str

ATTR_NAME_RE: re.Pattern[str]
BUILTIN_TAGS: frozenset[str]
DEPRECATED_ELEMENTS: frozenset[str]
DOCUMENT_ELEMENTS: frozenset[str]
EXPERIMENTAL_ELEMENTS: frozenset[str]
HTML_WHITESPACE: str
ITEM_CLASSES: dict[str, type[HtmlItem]]
JSON_LD_ESCAPES: dict[int, str]
PARSERS: tuple[str, ...]
PRE_ELEMENTS: frozenset[str]
RAW_TEXT_ELEMENTS: frozenset[str]
TAG_CLASSES: dict[str, type[_Element]]
TAG_NAME_RE: re.Pattern[str]
VOID_ELEMENTS: frozenset[str]

def _element_class(tag: str, name: str, module: str) -> type[_Element]: ...
def _unwrap_fragments(children: list[HtmlItem]) -> Iterator[HtmlItem]: ...
def as_json(value: Any) -> Any: ...
def best_parser() -> str: ...
def from_html(html: str, *, parser: str | None = None) -> Any: ...
def is_collection(value: Any) -> bool: ...
def marker() -> Callable[[str], str]: ...
def normalize_attr(name: str) -> str: ...
def parse(html: str, *, parser: str | None = None) -> list[HtmlItem]: ...
def render_json_ld(data: Any) -> str: ...
def tag_class(tag: str, *, name: str | None = None) -> type[_Element]: ...
def warn_element(tag: str) -> None: ...

class DeprecatedElementWarning(DeprecationWarning): ...
class ExperimentalElementWarning(FutureWarning): ...

class HtmlItem(BaseModel):
    def __html__(self) -> str: ...
    def render(self) -> str: ...
    def transform(
        self, visitor: Callable[[HtmlItem], HtmlItem | None]
    ) -> HtmlItem | None: ...

class Comment(HtmlItem):
    type: Literal["comment"]
    content: str
    def __init__(
        self, *, content: str, type: Literal["comment"] = "comment"
    ) -> None: ...

class Doctype(HtmlItem):
    type: Literal["doctype"]
    content: str
    def __init__(
        self, *, content: str = "html", type: Literal["doctype"] = "doctype"
    ) -> None: ...

class Raw(HtmlItem):
    type: Literal["raw"]
    content: str
    def __init__(self, *, content: str, type: Literal["raw"] = "raw") -> None: ...

class _Container(HtmlItem):
    children: list[HtmlItem]
    @property
    def text(self) -> str: ...
    def get_text(self, separator: str = "", *, strip: bool = False) -> str: ...
    def find(
        self, tag: str | Callable[[Tag], bool] | None = None, **attrs: Any
    ) -> Tag | None: ...
    def find_all(
        self, tag: str | Callable[[Tag], bool] | None = None, **attrs: Any
    ) -> list[Tag]: ...
    def iter_find(
        self, tag: str | Callable[[Tag], bool] | None = None, **attrs: Any
    ) -> Iterator[Tag]: ...
    def walk(self) -> Iterator[HtmlItem]: ...

class Fragment(_Container):
    type: Literal["fragment"]
    def __init__(
        self,
        *items: Any,
        children: list[Any] | None = None,
        type: Literal["fragment"] = "fragment",
    ) -> None: ...
    def __call__(self, *children: Any) -> Fragment: ...

class Tag(_Container):
    type: Literal["tag"]
    tag: str
    children: list[HtmlItem]
    attrs: dict[str, Any]
    def __init__(
        self, _tag: str | None = None, /, *children: Any, **attrs: Any
    ) -> None: ...
    @property
    def classes(self) -> list[str]: ...
    def has_class(self, name: str) -> bool: ...
    @property
    def is_raw_text(self) -> bool: ...
    @property
    def is_void(self) -> bool: ...
    def render_raw_text(self) -> str: ...
    def starts_with_newline(self) -> bool: ...
    def __call__(self, *children: Any) -> Tag: ...
    def with_attrs(self, /, **attrs: Any) -> Tag: ...

# Only in this stub: the constructor every class made by tag_class() has,
# which takes children first where Tag takes the element name.
class _Element(Tag):
    def __init__(self, *children: Any, **attrs: Any) -> None: ...

class Text(HtmlItem):
    type: Literal["text"]
    content: str
    def __init__(self, *, content: str, type: Literal["text"] = "text") -> None: ...
"""


def build_stub() -> str:
    """The full stub text, derived from the imported module."""
    lines = [
        '"""Type stub for django_div.',
        "",
        "Generated by scripts/gen_stub.py; regenerate with `just stub`.",
        '"""',
        "",
        STATIC,
    ]
    for tag in sorted(django_div.BUILTIN_TAGS):
        cls = django_div.TAG_CLASSES[tag]
        lines.append(
            f"\nclass {cls.__name__}(Tag):\n"
            f"    def __init__(self, *children: Any, **attrs: Any) -> None: ...\n"
        )
    # JsonLd subclasses a generated class, so it can only be declared once
    # the loop above has emitted Script.
    lines.append(
        "\nclass JsonLd(Script):\n"
        "    def __init__(self, data: Any = None, **attrs: Any) -> None: ...\n"
        "\nclass JsonScript(Script):\n"
        "    def __init__(self, data: Any = None, **attrs: Any) -> None: ...\n"
    )
    names = ",\n".join(f'    "{name}"' for name in sorted(django_div.__all__))
    lines.append(f"\n__all__ = [\n{names},\n]\n")
    return "".join(line if line.endswith("\n") else line + "\n" for line in lines)


def build_svg_stub() -> str:
    """The full text of the stub for django_div.svg."""
    names = [name for name in svg.__all__ if name != "SVG_ELEMENTS"]
    classes = "".join(
        f"\nclass {name}(Tag):\n"
        f"    def __init__(self, *children: Any, **attrs: Any) -> None: ...\n"
        for name in names
    )
    exported = "".join(f'    "{name}",\n' for name in svg.__all__)
    return (
        '"""Type stub for django_div.svg.\n\n'
        "Generated by scripts/gen_stub.py; regenerate with `just stub`.\n"
        '"""\n\n'
        "from typing import Any\n\n"
        "from django_div import Tag\n\n"
        "SVG_ELEMENTS: frozenset[str]\n"
        f"{classes}\n__all__ = [\n{exported}]\n"
    )


def main() -> None:
    package = Path(__file__).parent.parent / "src" / "django_div"
    for name, text in (
        ("__init__.pyi", build_stub()),
        ("svg.pyi", build_svg_stub()),
    ):
        (package / name).write_text(text)
        print(f"wrote {package / name}", file=sys.stderr)


if __name__ == "__main__":
    main()
