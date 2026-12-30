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
JsonLd({"@type": "Person"})
