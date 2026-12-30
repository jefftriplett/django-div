"""Documented calls a type checker has to accept: see `just typecheck`.

Checked by mypy in CI, never run by pytest.
"""

from django_div import Comment, Div, Doctype, Fragment, JsonLd, Raw, Tag, Text

Raw(content="<b>x</b>")
Text(content="x")
Comment(content="x")
Doctype()
Doctype(content="html")
Text(type="text", content="x")
Fragment("a", Div("b", class_="c"))
Tag("my-widget", "x", data_state="ready")
JsonLd({"@type": "Person"})
