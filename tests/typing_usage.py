"""Documented calls a type checker has to accept: see `just typecheck`.

Checked by ty in the lint hooks, never run by pytest.
"""

from django_div import (
    Comment,
    Div,
    Doctype,
    Fragment,
    JsonLd,
    Raw,
    Tag,
    Text,
    tag_class,
)
from django_div.svg import LinearGradient, Svg
from django_div.svg import Text as SvgText

Raw(content="<b>x</b>")
Text(content="x")
Comment(content="x")
Doctype()
Doctype(content="html")
Text(type="text", content="x")
Fragment("a", Div("b", class_="c"))
Tag("my-widget", "x", data_state="ready")
Widget = tag_class("my-widget")
Widget(Div("x"), "tail", class_="c")
Svg(LinearGradient(id="g"), SvgText("x", x=1), viewBox="0 0 1 1")
JsonLd({"@type": "Person"})
