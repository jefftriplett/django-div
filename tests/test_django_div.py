import pytest

from django_div import (
    RAW_TEXT_ELEMENTS,
    VOID_ELEMENTS,
    A,
    Br,
    Comment,
    Del,
    Div,
    Fragment,
    Img,
    Input,
    Li,
    P,
    Raw,
    Script,
    Span,
    Style,
    Tag,
    Text,
    Ul,
    best_parser,
    from_html,
    normalize_attr,
    parse,
    tag_class,
)


def test_nesting_and_attrs():
    assert (
        str(Div(P("Hello, World!"), A("Click", href="/x"), class_="card"))
        == '<div class="card"><p>Hello, World!</p><a href="/x">Click</a></div>'
    )


def test_void_tags_self_close():
    assert str(Br()) == "<br />"
    assert str(Img(src="a.png", alt="A cat")) == '<img src="a.png" alt="A cat" />'


def test_generic_tag_still_works():
    assert str(Tag("div", Tag("p", "hi"))) == "<div><p>hi</p></div>"


def test_text_is_escaped():
    assert str(Div("<script>alert(1)</script>")) == (
        "<div>&lt;script&gt;alert(1)&lt;/script&gt;</div>"
    )


def test_attr_values_are_escaped():
    assert (
        str(Div(title='he said "hi"')) == '<div title="he said &quot;hi&quot;"></div>'
    )


def test_raw_passes_through():
    assert str(Div(Raw(content="<b>bold</b>"))) == "<div><b>bold</b></div>"


def test_comment():
    assert str(Comment(content="note")) == "<!--note-->"


@pytest.mark.parametrize(
    "python_name,html_name",
    [
        ("class_", "class"),
        ("for_", "for"),
        ("data_test_id", "data-test-id"),
        ("aria_label", "aria-label"),
        ("hx_get", "hx-get"),
        ("http_equiv", "http-equiv"),
        ("style", "style"),
    ],
)
def test_normalize_attr(python_name, html_name):
    assert normalize_attr(python_name) == html_name


def test_boolean_attrs():
    assert str(Input(disabled=True, type="text")) == '<input disabled type="text" />'
    assert str(Input(disabled=False)) == "<input />"
    assert str(Input(disabled=None)) == "<input />"


def test_class_accepts_list_and_dict():
    assert str(Div(class_=["a", "b"])) == '<div class="a b"></div>'
    assert str(Div(class_={"on": True, "off": False})) == '<div class="on"></div>'


def test_none_and_false_children_are_dropped():
    user = None
    assert str(Div("hi", user and P("name"), False)) == "<div>hi</div>"


def test_iterable_children_are_flattened():
    assert str(Ul(Li(n) for n in range(3))) == "<ul><li>0</li><li>1</li><li>2</li></ul>"
    assert str(Div([Span("a"), Span("b")])) == "<div><span>a</span><span>b</span></div>"


def test_call_appends_children():
    card = Div(class_="card")
    assert str(card(P("body"))) == '<div class="card"><p>body</p></div>'
    assert str(card) == '<div class="card"></div>', "original must be unchanged"


def test_html_protocol():
    assert Div("hi").__html__() == "<div>hi</div>"
    assert Div("hi").render() == "<div>hi</div>"


def test_subclasses_keep_their_type_as_children():
    div = Div(P("x"))
    assert isinstance(div.children[0], P)


def test_attrs_are_normalized_at_construction():
    assert Div(class_="card", data_id="1").attrs == {"class": "card", "data-id": "1"}


def test_model_dump_keeps_nested_subclass_fields():
    # Without SerializeAsAny, pydantic v2 dumps children as empty dicts.
    assert Div(P("x"), class_="card").model_dump() == {
        "type": "tag",
        "tag": "div",
        "attrs": {"class": "card"},
        "children": [
            {
                "type": "tag",
                "tag": "p",
                "attrs": {},
                "children": [{"type": "text", "content": "x"}],
            },
        ],
    }


def test_model_validate_restores_the_tree():
    tree = Div(P("hi"), Img(src="x.png"), Comment(content="c"), class_="card")
    restored = Tag.model_validate(tree.model_dump())
    assert str(restored) == str(tree)
    assert isinstance(restored.children[0], P)
    assert isinstance(restored.children[2], Comment)


def test_model_dump_json_round_trips():
    tree = from_html("<div class='a'><p>hi <b>there</b></p><br /></div>")
    assert str(Tag.model_validate_json(tree.model_dump_json())) == str(tree)


def test_from_html_roundtrip():
    html = '<div id="a" class="my-class"><p>Hello</p><img src="x.png" /></div>'
    assert str(from_html(html)) == html


def test_from_html_text_and_nesting():
    parsed = from_html("<div>hi <b>there</b></div>")
    assert isinstance(parsed, Tag)
    assert parsed.tag == "div"
    assert str(parsed) == "<div>hi <b>there</b></div>"


def test_from_html_multiple_roots():
    roots = from_html("<p>a</p><p>b</p>")
    assert isinstance(roots, list)
    assert [str(r) for r in roots] == ["<p>a</p>", "<p>b</p>"]


def test_from_html_returns_typed_tags():
    page = from_html("<div><p>hi</p></div>")
    assert isinstance(page, Div)
    assert isinstance(page.children[0], P)


def test_from_html_keeps_word_breaks_between_inline_tags():
    assert str(from_html("<p><b>a</b> <b>b</b></p>")) == "<p><b>a</b> <b>b</b></p>"


def test_from_html_drops_layout_indentation():
    html = """
    <div>
        <p>hi</p>
    </div>
    """
    assert str(from_html(html)) == "<div><p>hi</p></div>"


def test_from_html_collapses_indentation_between_siblings():
    html = """
    <div>
        <p>one</p>
        <p>two</p>
    </div>
    """
    assert str(from_html(html)) == "<div><p>one</p> <p>two</p></div>"


def test_from_html_keeps_doctype_and_comments():
    html = "<!DOCTYPE html><!--note--><p>hi</p>"
    assert "".join(str(item) for item in parse(html)) == html


def test_find_and_find_all():
    page = from_html(
        '<div><a href="/a" class="x">A</a><span><a href="/b">B</a></span></div>'
    )
    assert [a.attrs["href"] for a in page.find_all("a")] == ["/a", "/b"]
    assert page.find("a", class_="x").text == "A"
    assert page.find("nope") is None


def test_text_property():
    assert from_html("<div>hi <b>there</b>!</div>").text == "hi there!"


def test_walk_yields_every_node():
    page = from_html("<div><p>hi</p></div>")
    assert [type(item).__name__ for item in page.walk()] == ["Div", "P", "Text"]


def test_edit_parsed_tree_and_rerender():
    page = from_html('<div><a href="/x" target="_blank">Click</a></div>')
    for link in page.find_all("a", target="_blank"):
        link.attrs["rel"] = "noopener"
    assert str(page) == (
        '<div><a href="/x" target="_blank" rel="noopener">Click</a></div>'
    )


def test_text_model_direct():
    assert str(Text(content="a & b")) == "a &amp; b"


def test_script_content_is_not_escaped():
    # Escaping would change what the JavaScript means.
    assert str(Script("if (a < b && c) { x() }")) == (
        "<script>if (a < b && c) { x() }</script>"
    )


def test_style_content_is_not_escaped():
    assert str(Style("a > b { color: red }")) == "<style>a > b { color: red }</style>"


def test_script_roundtrips_through_parsing():
    html = "<script>if (a < b) { x() }</script>"
    assert str(from_html(html)) == html


def test_raw_text_refuses_to_be_broken_out_of():
    tag = Script("</script><script>alert(1)</script>")
    with pytest.raises(ValueError, match="would end the element"):
        str(tag)


def test_ordinary_tags_still_escape():
    assert str(P("a < b")) == "<p>a &lt; b</p>"


def test_pre_preserves_whitespace():
    html = "<pre>line1\n  line2\n</pre>"
    assert str(from_html(html)) == html


def test_pre_preserves_whitespace_between_children():
    html = "<pre><b>a</b>\n\n<b>b</b></pre>"
    assert str(from_html(html)) == html


def test_pre_preserves_whitespace_inside_nested_spans():
    """Verbatim is inherited by the whole <pre> subtree.

    Syntax highlighters wrap each code line in a <span>; the newlines live
    between and inside those spans, not as direct <pre> children, and used
    to be collapsed like ordinary inter-tag whitespace.
    """
    html = "<pre><code><span>line1</span>\n<span>  line2</span>\n</code></pre>"
    assert str(from_html(html)) == html


def test_textarea_preserves_whitespace():
    html = "<textarea>  keep  </textarea>"
    assert str(from_html(html)) == html


def test_void_tags_reject_children():
    with pytest.raises(ValueError, match="void element"):
        Br("nope")
    with pytest.raises(ValueError, match="void element"):
        Img("nope", src="a.png")


def test_style_accepts_a_mapping():
    assert str(Div(style={"color": "red", "font_size": "2rem"})) == (
        '<div style="color: red; font-size: 2rem"></div>'
    )


def test_style_string_still_works():
    assert str(Div(style="color: red")) == '<div style="color: red"></div>'


def test_del_element_exists():
    assert str(Del("gone")) == "<del>gone</del>"


def test_best_parser_prefers_lxml_when_installed():
    assert best_parser() == "lxml"


def test_default_parser_closes_implicit_paragraphs():
    # The stdlib parser nests these instead, which is wrong.
    assert [str(item) for item in parse("<p>one<p>two")] == ["<p>one</p>", "<p>two</p>"]


def test_explicit_parser_is_honored():
    assert str(from_html("<p>hi</p>", parser="html.parser")) == "<p>hi</p>"


def test_public_functions_take_at_most_one_positional_argument():
    """Everything after the first argument is keyword-only.

    Named arguments read better at the call site and can be reordered or
    added without breaking anyone. Tag constructors follow the same rule by
    a different route: their positionals are variadic children, so anything
    named is an attribute. See test_tags.py for that half.
    """
    import inspect

    import django_div

    positional = (
        inspect.Parameter.POSITIONAL_ONLY,
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
    )
    offenders = {}
    for name in django_div.__all__:
        value = getattr(django_div, name)
        if not inspect.isfunction(value):
            continue
        parameters = inspect.signature(value).parameters.values()
        count = sum(1 for p in parameters if p.kind in positional)
        if count > 1:
            offenders[name] = count
    assert not offenders


def test_empty_class_mapping_drops_the_attribute():
    # class="" is noise; an all-false mapping means no classes at all.
    assert str(Div(class_={"active": False})) == "<div></div>"
    assert str(Div(class_=[])) == "<div></div>"
    assert str(Div(class_="")) == "<div></div>"


def test_empty_style_mapping_drops_the_attribute():
    assert str(Div(style={})) == "<div></div>"


def test_partly_true_class_mapping_still_renders():
    assert str(Div(class_={"btn": True, "active": False})) == '<div class="btn"></div>'


# --- regression tests: deep trees, clones, attribute-name safety ------------


def build_deep(depth):
    root = tip = Div()
    for _ in range(depth):
        new = Div()
        tip.children.append(new)
        tip = new
    return root


def test_deep_trees_render_walk_and_search():
    # Recursive implementations overflowed the Python stack around ~1000.
    deep = build_deep(3000)
    assert str(deep).count("<div>") == 3001
    assert sum(1 for _ in deep.walk()) == 3001
    assert deep.text == ""
    assert deep.find("p") is None


def test_deep_documents_parse():
    depth = 2500
    page = from_html("<i>" * depth + "x" + "</i>" * depth, parser="html.parser")
    assert sum(1 for _ in page.walk()) == depth + 1


def test_call_clone_does_not_share_attrs():
    card = Div(class_="card")
    clone = card(P("x"))
    clone.attrs["id"] = "mutated"
    assert card.attrs == {"class": "card"}, "the original must be untouched"


def test_attrs_named_tag_and_attrs_together_are_attributes():
    # Both at once used to be mistaken for a Pydantic validation payload.
    assert str(Tag("div", tag="v", attrs="w")) == '<div tag="v" attrs="w"></div>'


def test_malformed_attribute_names_are_refused():
    # Values are escaped; names cannot be, so a crafted name could smuggle
    # a second attribute (e.g. an onload handler) into the output.
    evil = Div(**{'x="y" onload="alert(1)': "z"})
    with pytest.raises(ValueError, match="invalid attribute name"):
        str(evil)


def test_ordinary_attribute_names_pass_validation():
    assert str(Div(data_x="1", aria_label="ok", hx_get="/x")) == (
        '<div data-x="1" aria-label="ok" hx-get="/x"></div>'
    )


def test_iter_find_is_lazy():
    tree = Div(P("hit"), P("later"))
    found = tree.iter_find("p")
    assert next(found).text == "hit"


def test_comment_cannot_break_out():
    # HTML5 reads <!--> and <!---> as complete comments, so content starting
    # with > or -> would leave the rest parsing as live markup.
    assert str(Comment(content="><script>alert(1)</script>")) == (
        "<!-- ><script>alert(1)</script>-->"
    )
    assert str(Comment(content="-><b>x</b>")) == "<!-- -><b>x</b>-->"


def test_comment_trailing_dash_is_padded():
    # <!--x---> is invalid comment syntax; a space keeps it well-formed.
    assert str(Comment(content="x-")) == "<!--x- -->"


def test_ordinary_comments_are_untouched():
    assert str(Comment(content="a note")) == "<!--a note-->"


def test_comment_double_dash_is_neutralized():
    # -- inside a comment would end it early.
    assert str(Comment(content="a--b")) == "<!--a- -b-->"
    assert str(Comment(content="a----b")) == "<!--a- - - -b-->"


@pytest.mark.parametrize(
    "content",
    [
        "--->x<script>alert(1)</script>",
        "---",
        "a--->b",
        "a---->b",
        "----->",
        "--!>x",
        "-" * 9 + ">",
    ],
)
def test_comment_hyphen_runs_cannot_end_the_comment(content):
    # str.replace("--", "- -") pairs hyphens from the left, so an odd run
    # kept its last hyphen against the ">" and "--->" rendered as "- -->".
    rendered = str(Comment(content=content))
    inner = rendered.removeprefix("<!--").removesuffix("-->")
    assert "--" not in inner
    assert "-->" not in inner
    assert "--!>" not in inner


@pytest.mark.parametrize("parser", ["lxml", "html5lib", "html.parser"])
def test_comment_with_a_hyphen_run_parses_back_as_one_comment(parser):
    rendered = str(Comment(content="--->x<script>alert(1)</script>"))
    items = parse(rendered, parser=parser)
    assert [type(item) for item in items] == [Comment]


# --- tag names ---------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "div onclick=alert(1)",
        "p><script>alert(1)</script",
        "a/b",
        "a\tb",
        "a\nb",
        "a\x00b",
        "",
        " div",
        "1a",
        "-a",
        "<div",
        "!--",
    ],
)
def test_malformed_tag_names_are_refused(name):
    # A tag name cannot be escaped, so one holding a space or ">" would
    # close its own tag and write attributes or elements into the output.
    with pytest.raises(ValueError, match="invalid tag name"):
        Tag(name, "x")


@pytest.mark.parametrize(
    "name", ["div", "h1", "my-card", "svg:rect", "foreignObject", "DIV", "x-é"]
)
def test_ordinary_tag_names_pass_validation(name):
    assert str(Tag(name, "x")) == f"<{name}>x</{name}>"


def test_tag_class_refuses_a_malformed_name():
    from django_div import TAG_CLASSES, tag_class

    with pytest.raises(ValueError, match="invalid tag name"):
        tag_class("x onload=alert(1)")
    assert "x onload=alert(1)" not in TAG_CLASSES


def test_tag_name_is_checked_again_on_render():
    # tag is a plain field: assignment and model_construct both set it
    # without any validation, so rendering has to check too.
    evil = "p><script>alert(1)</script"
    assigned = Div("x")
    assigned.tag = evil
    with pytest.raises(ValueError, match="invalid tag name"):
        str(assigned)

    constructed = Tag.model_construct(tag=evil, attrs={}, children=[])
    with pytest.raises(ValueError, match="invalid tag name"):
        str(constructed)

    child = Tag("span")
    nested = Div(child)
    child.tag = evil
    with pytest.raises(ValueError, match="invalid tag name"):
        str(nested)


def test_comment_content_is_not_html_escaped():
    # A comment is not an escaping context; the syntax rules above are the
    # defense, not entity escaping.
    assert str(Comment(content="<b> & </b>")) == "<!--<b> & </b>-->"


def test_comment_edge_content_survives_json_round_trip():
    tree = Div(Comment(content=">--x-"))
    restored = Tag.model_validate_json(tree.model_dump_json())
    assert str(restored) == str(tree)
    comment = restored.children[0]
    assert isinstance(comment, Comment)
    assert comment.content == ">--x-", "content stored verbatim"


# --- doctypes ----------------------------------------------------------------


def test_doctype_defaults_to_html5():
    from django_div import Doctype

    assert str(Doctype()) == "<!DOCTYPE html>"


def test_doctype_carries_legacy_identifiers():
    from django_div import Doctype

    legacy = 'html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN"'
    assert str(Doctype(content=legacy)) == f"<!DOCTYPE {legacy}>"


def test_doctype_refuses_early_close():
    from django_div import Doctype

    with pytest.raises(ValueError, match="end the declaration"):
        str(Doctype(content="html><script>alert(1)</script>"))


def test_doctype_parses_as_doctype():
    from django_div import Doctype

    items = parse("<!DOCTYPE html><p>hi</p>")
    assert isinstance(items[0], Doctype)
    assert items[0].content == "html"


def test_full_document_round_trips():
    html = (
        "<!DOCTYPE html><html><head><title>T</title></head>"
        "<body><p>hi</p></body></html>"
    )
    assert "".join(str(item) for item in parse(html)) == html


def test_doctype_survives_json_round_trip():
    from django_div import Doctype, HtmlItem

    restored = HtmlItem  # noqa: F841 - imported for clarity below
    dumped = Doctype().model_dump()
    assert dumped == {"type": "doctype", "content": "html"}
    from django_div import ITEM_CLASSES

    assert isinstance(ITEM_CLASSES["doctype"](**dumped), Doctype)


# --- version ----------------------------------------------------------------


def test_version_is_calver():
    """YYYY.M.N: month and micro unpadded, micro 1-based within the month."""
    import re

    import django_div

    assert re.fullmatch(r"20\d\d\.([1-9]|1[0-2])\.[1-9]\d*", django_div.__version__)


def test_version_matches_pyproject():
    """The version lives in two places until it is single-sourced (#2)."""
    import pathlib

    import django_div

    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        import tomli as tomllib

    pyproject = pathlib.Path(__file__).parent.parent / "pyproject.toml"
    project = tomllib.loads(pyproject.read_text())["project"]
    assert project["version"] == django_div.__version__


@pytest.mark.parametrize("factory", [Input, Br, Img])
def test_call_refuses_void_children_without_changing_original(factory):
    original = factory()
    with pytest.raises(ValueError, match="void element"):
        original([None, (child for child in ["lost"])])
    assert original.children == []
    assert original(None, False, []).children == []


@pytest.mark.parametrize(
    "value",
    [
        "card active",
        ["card", "active"],
        ("card", "active"),
        {"card": True, "active": True, "off": False},
    ],
)
def test_class_tokens_match_rendered_classes(value):
    element = Div(class_=value)
    assert element.classes == ["card", "active"]
    assert element.has_class("card")
    assert not element.has_class("car")
    assert not element.has_class("card active")
    assert not element.has_class("off")
    assert element.classes == from_html(str(element)).classes


@pytest.mark.parametrize("value", [None, False, True, "", [], {}])
def test_missing_or_empty_class_tokens(value):
    assert Div(class_=value).classes == []
    assert not Div(class_=value).has_class("")


def test_class_helpers_follow_attribute_edits_and_keep_exact_search():
    child = P(class_="card active")
    parent = Div(child)
    assert parent.find(class_="card") is None
    assert parent.find(class_="card active") is child
    child.attrs["class"] = {"changed": True}
    assert child.has_class("changed")
    assert not child.has_class("card")


def test_get_text_options_preserve_existing_text_behavior():
    tree = Div(
        "  Title ",
        P(" Body ", Span(" inline ")),
        "   ",
        Comment(content="omit"),
        Raw(content="<b>omit</b>"),
    )
    assert tree.get_text() == tree.text == "  Title  Body  inline    "
    assert tree.get_text("|", strip=True) == "Title|Body|inline"
    assert tree.get_text(strip=True) == "TitleBodyinline"
    assert tree.get_text("|") == "  Title | Body | inline |   "
    assert Div().get_text(" ", strip=True) == ""


@pytest.mark.parametrize("first", ["classes", "has_class", "render"])
@pytest.mark.parametrize("assign", [False, True])
def test_iterator_classes_remain_available(first, assign):
    values = (name for name in ["card", None, "active"])
    element = Div() if assign else Div(class_=values)
    if assign:
        element.attrs["class"] = values
    if first == "classes":
        assert element.classes == ["card", "active"]
    elif first == "has_class":
        assert element.has_class("card")
    else:
        assert str(element) == '<div class="card active"></div>'
    for _ in range(2):
        assert element.classes == ["card", "active"]
        assert element.has_class("active")
        assert str(element) == '<div class="card active"></div>'


def test_iterator_classes_survive_copy_and_json_round_trip():
    original = Div(class_=iter(["card", "active"]))
    clone = original("child")
    assert clone.has_class("card")
    assert original.classes == ["card", "active"]
    restored = Tag.model_validate_json(original.model_dump_json())
    assert restored.classes == original.classes


# --- attribute variants ----------------------------------------------------


def test_with_attrs_replaces_and_normalizes_without_changing_original():
    original = Div("Save", class_="btn", title="Save changes", data_id="old")
    variant = original.with_attrs(
        class_="btn primary", title=None, data_id="new", aria_expanded=False
    )
    assert str(variant) == (
        '<div class="btn primary" data-id="new" aria-expanded="false">Save</div>'
    )
    assert str(original) == (
        '<div class="btn" title="Save changes" data-id="old">Save</div>'
    )
    assert type(variant) is Div
    assert variant.children[0] is original.children[0]
    variant.attrs["id"] = "variant"
    variant.children.append(P("Extra"))
    assert "id" not in original.attrs
    assert len(original.children) == 1


def test_with_attrs_preserves_subclass_without_reconstructing():
    class Card(Div):
        def __init__(self, heading):
            super().__init__(P(heading), class_="card")

    original = Card("Hello")
    variant = original.with_attrs(id="greeting")
    assert type(variant) is Card
    assert str(variant) == '<div class="card" id="greeting"><p>Hello</p></div>'
    assert "id" not in original.attrs


def test_with_attrs_is_shallow_even_with_no_updates():
    original = Div(P("Hello"), style={"color": "red"})
    variant = original.with_attrs()
    assert variant is not original
    assert variant.attrs is not original.attrs
    assert variant.children is not original.children
    assert variant.children[0] is original.children[0]
    assert variant.attrs["style"] is original.attrs["style"]


def test_with_attrs_retains_class_generators_for_render_and_serialization():
    original = Div(class_="old")
    variant = original.with_attrs(class_=(name for name in ["new", "active"]))
    assert variant.classes == ["new", "active"]
    assert str(variant) == str(variant) == '<div class="new active"></div>'
    assert str(Tag.model_validate_json(variant.model_dump_json())) == str(variant)
    assert original.classes == ["old"]


def test_with_attrs_preserves_void_and_attribute_rendering_rules():
    original = Input(disabled=True)
    variant = original.with_attrs(disabled=False, title='<"value">')
    assert str(variant) == '<input title="&lt;&quot;value&quot;&gt;" />'
    assert str(original) == "<input disabled />"
    with pytest.raises(ValueError, match="invalid attribute name"):
        str(original.with_attrs(**{"bad name": "value"}))


def test_with_attrs_all_keywords_are_attributes():
    variant = Div().with_attrs(self="a", attrs="b", children="c", tag="d")
    assert str(variant) == '<div self="a" attrs="b" children="c" tag="d"></div>'


# --- parsing fidelity ---------------------------------------------------------

ALL_PARSERS = pytest.mark.parametrize("parser", ["lxml", "html5lib", "html.parser"])


@ALL_PARSERS
def test_parsed_attribute_names_keep_their_underscores(parser):
    # normalize_attr is for Python keyword spellings; a name read out of
    # markup is already an HTML spelling and has to come back unchanged.
    source = '<div data_foo="1" x_="2" _="3">a</div>'
    tree = from_html(source, parser=parser)
    assert tree.attrs == {"data_foo": "1", "x_": "2", "_": "3"}
    assert str(tree) == source


def test_attrs_hold_html_spellings_and_render_as_they_are():
    tree = Div("x")
    tree.attrs["data_foo"] = "1"
    assert str(tree) == '<div data_foo="1">x</div>'
    # Keywords are still Python spellings, wherever one is accepted.
    assert str(tree.with_attrs(data_bar="2")) == (
        '<div data_foo="1" data-bar="2">x</div>'
    )
    assert Div(tree).find("div", data_foo="1") is None
    assert Div(Div(data_foo="1")).find("div", data_foo="1") is not None


@ALL_PARSERS
def test_a_non_breaking_space_is_content_not_whitespace(parser):
    # str.strip() takes U+00A0; HTML whitespace does not include it.
    assert str(from_html("<p>&nbsp;</p>", parser=parser)) == "<p>\xa0</p>"
    assert str(from_html("<p><b>x</b>&nbsp;<b>y</b></p>", parser=parser)) == (
        "<p><b>x</b>\xa0<b>y</b></p>"
    )
    assert str(from_html("<p>\u2003</p>", parser=parser)) == "<p>\u2003</p>"


@ALL_PARSERS
def test_a_space_alone_in_an_element_is_a_word_break(parser):
    tree = from_html("<p>a<span> </span>b</p>", parser=parser)
    assert str(tree) == "<p>a<span> </span>b</p>"
    assert tree.text == "a b"
    # Several collapse to one, as between siblings.
    assert str(from_html("<p>a<i>  \t </i>b</p>", parser=parser)) == (
        "<p>a<i> </i>b</p>"
    )


@ALL_PARSERS
def test_an_indented_empty_element_stays_empty(parser):
    # With a newline in it, the whitespace is source layout, not a space
    # someone typed between two words.
    assert str(from_html("<ul>\n</ul>", parser=parser)) == "<ul></ul>"
    assert str(from_html("<div>\n    </div>", parser=parser)) == "<div></div>"
    # And a blank document is still no items, not one space.
    assert parse("   ", parser=parser) == []


@ALL_PARSERS
@pytest.mark.parametrize(
    "source",
    [
        "<p>hi</p><!-- <html> -->",
        "<p>the &lt;body&gt; tag</p><script>var s = '<html>';</script>",
        "<body-x><p>hi</p></body-x>",
        "<head-line>x</head-line>",
    ],
)
def test_a_mention_of_a_wrapper_is_not_a_wrapper(parser, source):
    # Only a real start tag in the source asks for <html>/<head>/<body>.
    rendered = "".join(str(item) for item in parse(source, parser=parser))
    assert rendered == source


@ALL_PARSERS
def test_only_the_wrappers_the_source_wrote_are_kept(parser):
    body = '<body class="x"><p>hi</p></body>'
    assert [str(item) for item in parse(body, parser=parser)] == [body]

    html = '<html lang="en"><p>hi</p></html>'
    assert [str(item) for item in parse(html, parser=parser)] == [html]

    document = (
        "<!DOCTYPE html><html><head><title>t</title></head>"
        "<body><p>hi</p></body></html>"
    )
    assert "".join(str(i) for i in parse(document, parser=parser)) == document


@ALL_PARSERS
def test_wrapper_tags_are_matched_whatever_their_case(parser):
    (tree,) = parse("<BODY><p>hi</p></BODY>", parser=parser)
    assert str(tree) == "<body><p>hi</p></body>"


@ALL_PARSERS
def test_unrenderable_attribute_names_are_dropped_on_parse(parser):
    # Tokenizers accept a"b as an attribute name; it cannot be written back,
    # so keeping it would return a tree that raises on render.
    tree = from_html('<div a"b=1 id="k" c\'d>x</div>', parser=parser)
    assert tree.attrs == {"id": "k"}
    assert str(tree) == '<div id="k">x</div>'


@ALL_PARSERS
def test_processing_instructions_and_cdata_are_comments(parser):
    # HTML has neither; the spec reads both as bogus comments. html.parser
    # reports them as string types of their own, which used to become text.
    items = parse("<p>a</p><?php echo 1 ?><![CDATA[x<y]]>", parser=parser)
    assert [type(item) for item in items] == [P, Comment, Comment]
    comments = [item.content for item in items if isinstance(item, Comment)]
    assert comments == ["?php echo 1 ?", "[CDATA[x<y]]"]


def test_a_declaration_is_a_comment_under_html_parser():
    items = parse("<p>a</p><!ELEMENT br EMPTY>", parser="html.parser")
    assert [type(item) for item in items] == [P, Comment]
    assert isinstance(items[1], Comment)
    assert items[1].content == "ELEMENT br EMPTY"


@ALL_PARSERS
def test_parsing_does_not_validate_or_warn(parser):
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        tree = from_html("<center><br></center>", parser=parser)
    assert str(tree) == "<center><br /></center>"


# --- dumps and loads ------------------------------------------------------------


def full_tree():
    from django_div import Doctype, Fragment

    return Div(
        P("x", Comment(content="c"), Raw(content="<b>r</b>"), Fragment("f", Br())),
        Doctype(),
        Img(src="a.png"),
    )


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"exclude_defaults": True},
        {"exclude_unset": True},
        {"exclude_none": True},
        {"mode": "json"},
    ],
)
def test_a_dump_loads_back_whichever_fields_it_leaves_out(options):
    # An empty attrs is a default, so exclude_defaults drops it, and a
    # payload with no attrs key used to be read as HTML attributes.
    tree = full_tree()
    restored = Tag.model_validate(tree.model_dump(**options))
    assert str(restored) == str(tree)
    assert restored == tree
    assert [type(item) for item in restored.walk()] == [
        type(item) for item in tree.walk()
    ]


def test_leaves_always_dump_their_discriminator():
    # type is all that tells a Text from a Comment, so it has no default
    # for exclude_defaults to drop.
    assert Text(content="x").model_dump(exclude_defaults=True) == {
        "type": "text",
        "content": "x",
    }
    assert Comment(content="x").model_dump(exclude_unset=True) == {
        "type": "comment",
        "content": "x",
    }


def test_a_hand_written_payload_needs_no_attrs_key():
    payload = {
        "tag": "div",
        "children": [{"tag": "p", "children": [{"type": "text", "content": "x"}]}],
    }
    restored = Tag.model_validate(payload)
    assert str(restored) == "<div><p>x</p></div>"
    assert isinstance(restored, Div)
    assert isinstance(restored.children[0], P)


def test_validation_never_goes_through_a_constructor():
    # Pydantic routes validation through any __init__ a model defines unless
    # the function is marked as the base one. If a Pydantic release stops
    # honoring that mark, these fields arrive as attributes and this fails.
    restored = Div.model_validate({"tag": "div", "attrs": {"id": "a"}})
    assert restored.attrs == {"id": "a"}
    assert str(restored) == '<div id="a"></div>'


def test_constructor_keywords_are_always_attributes():
    # There is no payload to mistake them for any more, on any class.
    assert str(Div(tag="v", attrs="w")) == '<div tag="v" attrs="w"></div>'
    assert str(Div(tag="v", attrs="w", children="c", type="t")) == (
        '<div tag="v" attrs="w" children="c" type="t"></div>'
    )
    assert str(Script(tag="v", attrs="w")) == '<script tag="v" attrs="w"></script>'


def test_loading_a_dump_does_not_warn_about_the_elements_in_it():
    import warnings

    from django_div import Center

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        dump = Center("x").model_dump()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert isinstance(Tag.model_validate(dump), Center)


def test_fields_typed_as_items_keep_the_tree():
    from pydantic import BaseModel

    from django_div import HtmlItem

    class Page(BaseModel):
        body: Tag
        extra: HtmlItem
        parts: list[HtmlItem]

    page = Page(
        body=Div(P("x"), class_="a"),
        extra=P("y"),
        parts=[Text(content="t"), Comment(content="c"), Span("s")],
    )
    dump = page.model_dump()
    assert dump["extra"]["tag"] == "p", "dumped as what it is, not as HtmlItem"
    assert dump["parts"][0] == {"type": "text", "content": "t"}

    for restored in (
        Page.model_validate(dump),
        Page.model_validate_json(page.model_dump_json()),
    ):
        assert isinstance(restored.body, Div)
        assert isinstance(restored.body.children[0], P)
        assert isinstance(restored.extra, P)
        assert [type(part) for part in restored.parts] == [Text, Comment, Span]
        assert restored == page


def test_a_class_asked_for_by_name_is_the_class_returned():
    # Restoring only narrows. Asking for Div gets a Div, whatever the tag.
    assert type(Div.model_validate({"tag": "span"})) is Div
    assert type(Tag.model_validate({"tag": "span"})) is Span
    assert type(Tag.model_validate({"tag": "no-such-element"})) is Tag
    # And the generic constructor still builds a generic Tag.
    assert type(Tag("div")) is Tag


def test_item_field_refuses_a_tag_where_a_leaf_was_declared():
    from pydantic import BaseModel, ValidationError

    class Note(BaseModel):
        text: Text

    with pytest.raises(ValidationError):
        Note.model_validate({"text": {"tag": "div"}})


def test_an_unknown_child_type_is_refused():
    from pydantic import ValidationError

    # Used to validate down to an empty HtmlItem and vanish on render.
    with pytest.raises(ValidationError, match="not a serialized HTML item"):
        Tag.model_validate({"tag": "div", "children": [{"type": "bogus"}]})
    with pytest.raises(ValidationError, match="not a serialized HTML item"):
        Tag.model_validate({"tag": "div", "children": [{}]})


def test_a_void_element_refuses_children_from_a_dump_too():
    from pydantic import ValidationError

    child = {"type": "text", "content": "x"}
    with pytest.raises(ValidationError, match="void element"):
        Tag.model_validate({"tag": "br", "children": [child]})
    with pytest.raises(ValidationError, match="void element"):
        Tag.model_validate(
            {"tag": "div", "children": [{"tag": "img", "children": [child]}]}
        )
    assert str(Tag.model_validate({"tag": "br", "children": []})) == "<br />"


def test_a_malformed_tag_name_in_a_dump_is_refused():
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="invalid tag name"):
        Tag.model_validate({"tag": "p><script>alert(1)</script"})
    with pytest.raises(ValidationError, match="invalid tag name"):
        Tag.model_validate({"tag": "div", "children": [{"tag": "a b"}]})
    with pytest.raises(ValidationError):
        Tag.model_validate({"tag": ["div"]})


def test_dict_children_of_a_fragment_are_read_as_dumps():
    from pydantic import ValidationError

    from django_div import Fragment

    child = {"type": "text", "content": "x"}
    fragment = Fragment(children=[{"tag": "p", "children": [child]}])
    assert str(fragment) == "<p>x</p>"
    assert isinstance(fragment.children[0], P)
    with pytest.raises(ValidationError, match="void element"):
        Fragment(children=[{"tag": "br", "children": [child]}])


def test_trees_copy_and_pickle():
    import copy
    import pickle

    tree = full_tree()
    assert pickle.loads(pickle.dumps(tree)) == tree
    assert copy.deepcopy(tree) == tree


@pytest.mark.parametrize(
    "content",
    [
        "var a = '<!--<script>'",
        "<!-- <SCRIPT src=x",
        "<!-- a --><!-- <script/",
        "<!--><!--<script>",
    ],
)
def test_script_that_would_swallow_the_page_is_refused(content):
    with pytest.raises(ValueError, match="ignore the closing"):
        str(Script(content))


@pytest.mark.parametrize(
    "content",
    [
        "<!-- hide\nx()\n// -->",
        "<!-- <script> -->",
        "<!--><script>",
        "<!---><script>",
        "<script>",
        "<!-- <scripted>",
        "<!--<script",
        r"var a = '<\!--<script>'",
    ],
)
def test_script_that_closes_normally_still_renders(content):
    page = str(Div(Script(content), P("after")))
    parsed = from_html(page, parser="html5lib")
    assert parsed.find("p").text == "after"
    assert parsed.find("script").text == content


def test_style_has_no_such_state():
    assert str(Style("<!--<script>")) == "<style><!--<script></style>"


def test_dict_views_flatten():
    items = {"a": Li("x"), "b": Li("y")}
    assert str(Ul(items.values())) == "<ul><li>x</li><li>y</li></ul>"
    assert str(Div(items.keys())) == "<div>ab</div>"


def test_hyperscript_attribute():
    tag = Div(**{"_": "on click"})
    assert str(tag) == '<div _="on click"></div>'
    assert str(from_html(str(tag))) == str(tag)
    assert Div(tag).find(_="on click") is tag


def test_style_leaves_custom_properties_as_written():
    style = {"--brand_color": "red", "--a-b": 1, "font_size": "2rem"}
    assert str(Div(style=style)) == (
        '<div style="--brand_color: red; --a-b: 1; font-size: 2rem"></div>'
    )


def test_void_element_given_children_later_refuses_to_render():
    tag = Br()
    tag.children.append(Text(content="lost"))
    with pytest.raises(ValueError, match="void element"):
        str(Div(tag))


@ALL_PARSERS
@pytest.mark.parametrize("void", sorted(VOID_ELEMENTS - {"frame", "col"}))
def test_parsing_keeps_what_follows_a_void_element(parser, void):
    # <frame> and <col> are dropped or moved outside their own parents.
    page = Fragment(
        *parse(f"<div>a<{void}>b <i>c</i><{void}> d</div><p>e</p>", parser=parser)
    )
    assert page.text == "ab c de"
    assert len(page.find_all(void)) == 2
    assert not any(tag.children for tag in page.find_all(void))
    assert str(Fragment(*parse(str(page), parser=parser))) == str(page)


@ALL_PARSERS
def test_parsing_sources_stay_siblings(parser):
    html = (
        '<picture><source srcset="a" /><source srcset="b" /><img src="c" /></picture>'
    )
    assert str(from_html(html, parser=parser)) == html


# --- raw text, and where it is not raw ---------------------------------------

LIVE = "<img src=x onerror=alert(1)>"
FOREIGN = [
    "<svg><{0}>&lt;img src=x onerror=alert(1)&gt;</{0}></svg>",
    "<math><{0}>&lt;img src=x onerror=alert(1)&gt;</{0}></math>",
    "<svg><g><{0}>&lt;img src=x onerror=alert(1)&gt;</{0}></g></svg>",
    "<math><annotation-xml><{0}>&lt;img src=x onerror=alert(1)&gt;</{0}>"
    "</annotation-xml></math>",
    "<math><mi><mglyph><{0}>&lt;img src=x onerror=alert(1)&gt;</{0}>"
    "</mglyph></mi></math>",
]


@ALL_PARSERS
@pytest.mark.parametrize("html", FOREIGN)
@pytest.mark.parametrize("tag", sorted(RAW_TEXT_ELEMENTS))
def test_escaped_text_in_foreign_content_never_comes_back_live(parser, html, tag):
    source = html.format(tag)
    assert from_html(source, parser="html5lib").find("img") is None
    rendered = str(from_html(source, parser=parser))
    assert from_html(rendered, parser="html5lib").find("img") is None
    assert str(from_html(rendered, parser=parser)) == rendered


def test_raw_text_elements_built_inside_svg_are_escaped():
    svg = tag_class("svg")
    escaped = "&lt;img src=x onerror=alert(1)&gt;"
    assert str(svg(Style(LIVE))) == f"<svg><style>{escaped}</style></svg>"
    # Back in HTML, inside the svg and after it.
    html = Div(svg(Tag("foreignObject", Style("a > b"))), Style("a > b"))
    assert str(html).count("<style>a > b</style>") == 2


@ALL_PARSERS
def test_stylesheets_in_svg_mean_the_same_after_a_round_trip(parser):
    for css in ("a > b", "a &gt; b", "<![CDATA[a > b]]>"):
        tree = from_html(f"<svg><style>{css}</style></svg>", parser=parser)
        assert tree.text == "a > b"
        assert str(tree) == "<svg><style>a &gt; b</style></svg>"


@ALL_PARSERS
@pytest.mark.parametrize("tag", ["iframe", "noembed", "noframes", "xmp"])
def test_raw_text_is_stable_over_round_trips(parser, tag):
    html = f"<{tag}>a &lt; b</{tag}>"
    once = str(from_html(html, parser=parser))
    assert str(from_html(once, parser=parser)) == once
    with pytest.raises(ValueError, match="would end the element"):
        str(Tag(tag, f"</{tag}>"))


@ALL_PARSERS
@pytest.mark.parametrize("tag", ["pre", "textarea"])
def test_leading_newlines_survive(parser, tag):
    for text in ("foo", "\nfoo", "\n\nfoo", "\n"):
        tree = Tag(tag, text)
        assert from_html(str(tree), parser="html5lib").text == text
        assert from_html(str(tree), parser=parser).text == text
    assert from_html(f"<{tag}>\nfoo</{tag}>", parser=parser).text == "foo"
    assert str(Tag(tag, Fragment("", "\na"))) == f"<{tag}>\n\na</{tag}>"


def test_a_newline_inside_a_child_of_pre_is_left_alone():
    assert str(Tag("pre", Span("\na"))) == "<pre><span>\na</span></pre>"


@ALL_PARSERS
def test_a_nul_in_a_tag_name_still_renders(parser):
    tree = Fragment(*parse("<div\x00a>x</div\x00a>", parser=parser))
    assert "x" in str(tree)
