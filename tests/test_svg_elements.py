"""django_div.svg: a class for every SVG element, kept apart from the HTML ones."""

import re
from pathlib import Path

import pytest

import django_div
from django_div import BUILTIN_TAGS, TAG_CLASSES, Tag, from_html, svg
from tests import compat

NAMES = sorted(svg.SVG_ELEMENTS)
SHARED = {"a", "script", "style", "title"}


def class_name(tag):
    return tag[0].upper() + tag[1:]


def test_elements_match_mdn():
    assert compat.SVG_ELEMENTS == svg.SVG_ELEMENTS, compat.SOURCE


def test_exports_are_the_elements():
    assert set(svg.__all__) == {"SVG_ELEMENTS", *map(class_name, NAMES)}


def test_html_registry_is_untouched():
    """Parsing HTML must never resolve a tag to an SVG class."""
    assert not [c for c in TAG_CLASSES.values() if c.__module__ == svg.__name__]
    assert svg.SVG_ELEMENTS & BUILTIN_TAGS == SHARED
    assert type(from_html("<a>x</a>")) is django_div.A


@pytest.mark.parametrize("tag", NAMES)
def test_builds_and_round_trips(tag):
    cls = getattr(svg, class_name(tag))
    assert cls.__module__ == "django_div.svg"
    assert cls.__doc__.endswith(f"/Web/SVG/Reference/Element/{tag}")
    tree = svg.Svg(cls("x", id="a", viewBox="0", stroke_width=2))
    expected = f'<svg><{tag} id="a" viewBox="0" stroke-width="2">x</{tag}></svg>'
    assert str(tree) == expected
    assert str(Tag.model_validate_json(tree.model_dump_json())) == expected
    copy = tree.transform(lambda item: item)
    assert isinstance(copy, svg.Svg)
    assert isinstance(copy.children[0], cls)


@pytest.mark.parametrize("name", ["Script", "Style"])
def test_script_and_style_escape_inside_svg(name):
    tree = svg.Svg(getattr(svg, name)("<img src=x onerror=alert(1)>"))
    assert "<img" not in str(tree)


def test_text_is_an_element():
    assert str(svg.Text("a < b", x=1)) == '<text x="1">a &lt; b</text>'


def test_documented_table_lists_every_element():
    page = (Path(__file__).parent.parent / "docs/svg.md").read_text()
    rows = re.findall(r"^\| `(\w+)` \| `<(\w+)>` \|$", page, re.MULTILINE)
    assert rows == [(class_name(tag), tag) for tag in NAMES]
    assert f"the {len(NAMES)} elements" in page
