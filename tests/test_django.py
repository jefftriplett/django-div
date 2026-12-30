"""Tests for the Django integration."""

import pytest
from django.http import HttpResponse
from django.template import TemplateDoesNotExist
from django.template.loader import get_template, render_to_string
from django.test import RequestFactory
from django.utils.safestring import SafeString, mark_safe
from django.utils.translation import gettext_lazy

from django_div import H1, Div, Form, P
from django_div.django import as_response, csrf_input, render_component


@pytest.fixture
def request_():
    return RequestFactory().get("/somewhere/")


# --- interop with Django's escaping and lazy objects ------------------------


def test_safestring_children_are_not_escaped():
    assert str(Div(mark_safe("<b>bold</b>"))) == "<div><b>bold</b></div>"


def test_unsafe_strings_are_still_escaped():
    assert str(Div("<b>bold</b>")) == "<div>&lt;b&gt;bold&lt;/b&gt;</div>"


def test_lazy_translations_render_as_one_string():
    # A lazy proxy is iterable, so a naive flatten yields one Text per char.
    assert str(Div(gettext_lazy("Hello & bye"))) == "<div>Hello &amp; bye</div>"


def test_render_returns_a_safestring():
    rendered = Div("hi").render()
    assert isinstance(rendered, SafeString)


def test_tags_are_safe_in_django_templates():
    from django.template import Context, Engine

    engine = Engine(libraries={})
    template = engine.from_string("{{ item }}")
    output = template.render(Context({"item": Div("a & b")}))
    assert output == "<div>a &amp; b</div>"


# --- view helpers -----------------------------------------------------------


def test_as_response():
    response = as_response(Div(H1("Hi")))
    assert isinstance(response, HttpResponse)
    assert response.status_code == 200
    assert response.content == b"<div><h1>Hi</h1></div>"


def test_as_response_passes_kwargs():
    response = as_response(Div("nope"), status=404, content_type="text/html")
    assert response.status_code == 404


def test_csrf_input(request_):
    form = Form(csrf_input(request_), method="post")
    rendered = str(form)
    assert rendered.startswith('<form method="post">')
    assert 'name="csrfmiddlewaretoken"' in rendered
    assert "&lt;input" not in rendered, "the token markup must not be escaped"


# --- the template backend ---------------------------------------------------


def test_get_template_resolves_a_dotted_path():
    template = get_template("tests.components.home")
    assert template.render({"title": "Hi"}) == '<div class="page"><h1>Hi</h1></div>'


def test_render_to_string():
    assert render_to_string("tests.components.greet", {"name": "Jeff"}) == (
        "<p>Hello, Jeff</p>"
    )


def test_component_only_receives_what_it_declares(request_):
    # 'request' is in the context but greet() does not accept it.
    assert render_to_string("tests.components.greet", request=request_) == (
        "<p>Hello, world</p>"
    )


def test_component_can_take_the_request(request_):
    assert render_to_string("tests.components.shows_request", request=request_) == (
        "<span>/somewhere/</span>"
    )


def test_context_processors_run(request_):
    template = get_template("tests.components.shows_request")
    assert "/somewhere/" in template.render({}, request=request_)


def test_rendered_output_is_safe():
    assert isinstance(render_to_string("tests.components.greet"), SafeString)


def test_component_returning_a_plain_string():
    assert render_to_string("tests.components.returns_a_string") == "just text"


def test_missing_module_raises_template_does_not_exist():
    with pytest.raises(TemplateDoesNotExist):
        get_template("tests.nope.missing")


def test_missing_attribute_raises_template_does_not_exist():
    with pytest.raises(TemplateDoesNotExist):
        get_template("tests.components.missing")


def test_bare_name_raises_template_does_not_exist():
    with pytest.raises(TemplateDoesNotExist):
        get_template("nodots")


def test_non_callable_raises_template_does_not_exist():
    with pytest.raises(TemplateDoesNotExist):
        get_template("tests.components.not_callable")


def test_from_string_is_refused():
    from django.template import engines

    with pytest.raises(NotImplementedError, match="dotted path"):
        engines["django_div"].from_string("<p>hi</p>")


def test_render_component_passes_everything_to_var_keyword():
    def component(**context):
        return P(str(sorted(context)))

    assert render_component(component, context={"b": 1, "a": 2}) == (
        "<p>[&#x27;a&#x27;, &#x27;b&#x27;]</p>"
    )


def test_fragment_component_and_response():
    from django_div import Fragment

    assert render_to_string("tests.components.siblings") == "<h1>Title</h1><p>Body</p>"
    assert as_response(Fragment(P("a"), P("b"))).content == b"<p>a</p><p>b</p>"
    assert isinstance(Fragment(P("a")).render(), SafeString)


def test_function_signature_is_reused(monkeypatch):
    import inspect

    from django_div.django import _function_parameters

    calls = []
    original = inspect.signature

    def signature(component):
        calls.append(component)
        return original(component)

    def component(*, title="default"):
        return P(title)

    _function_parameters.cache_clear()
    monkeypatch.setattr(inspect, "signature", signature)
    assert render_component(component, context={"title": "a", "extra": 1}) == "<p>a</p>"
    assert render_component(component, context={"title": "b"}) == "<p>b</p>"
    assert render_component(component, context={}) == "<p>default</p>"
    assert calls == [component]


def test_unhashable_callable_uses_current_signature():
    import inspect

    class Component:
        __hash__ = None
        __signature__ = inspect.Signature(
            [inspect.Parameter("first", inspect.Parameter.KEYWORD_ONLY)]
        )

        def __call__(self, **kwargs):
            return P(",".join(kwargs))

    component = Component()
    context = {"first": 1, "second": 2}
    assert render_component(component, context=context) == "<p>first</p>"
    component.__signature__ = inspect.Signature(
        [inspect.Parameter("second", inspect.Parameter.KEYWORD_ONLY)]
    )
    assert render_component(component, context=context) == "<p>second</p>"


def test_component_filters_variadic_and_positional_only_names():
    def component(title="default", /, *args, name="world"):
        return P(f"{title}:{name}")

    assert (
        render_component(
            component, context={"title": "ignored", "args": [], "name": "Jeff"}
        )
        == "<p>default:Jeff</p>"
    )


def test_component_without_inspectable_signature():
    class Component:
        @property
        def __signature__(self):
            raise ValueError("unavailable")

        def __call__(self, **kwargs):
            return P(kwargs["title"])

    assert render_component(Component(), context={"title": "hi"}) == "<p>hi</p>"


def test_explicit_context_overrides_processors(request_):
    from types import SimpleNamespace

    from django_div.django import Template

    seen = {}

    def component(**context):
        seen.update(context)
        return Div(context["title"])

    backend = SimpleNamespace(
        context_processors=[
            lambda request: {"title": "first", "extra": "first"},
            lambda request: {"title": "second", "extra": "second"},
        ]
    )
    template = Template(component, backend)  # ty: ignore[invalid-argument-type]
    context = {"title": "view", "request": "explicit request"}
    assert template.render(context, request_) == "<div>view</div>"
    assert seen.pop("csrf_token"), "supplied without a context processor"
    assert seen == {**context, "extra": "second"}
    assert context == {"title": "view", "request": "explicit request"}
    seen.clear()
    assert template.render({}, request_) == "<div>second</div>"
    assert seen["request"] is request_


@pytest.mark.parametrize("backend", [False, True])
def test_component_return_escaping(backend):
    from django_div import Raw

    class SafeMarkup:
        def __html__(self):
            return "<b>trusted</b>"

    cases = [
        ("<b>untrusted & text</b>", "&lt;b&gt;untrusted &amp; text&lt;/b&gt;"),
        (mark_safe("<b>trusted</b>"), "<b>trusted</b>"),
        (SafeMarkup(), "<b>trusted</b>"),
        (Raw(content="<b>trusted</b>"), "<b>trusted</b>"),
        (P("<unsafe>"), "<p>&lt;unsafe&gt;</p>"),
        (gettext_lazy("<lazy>"), "&lt;lazy&gt;"),
    ]
    for content, expected in cases:
        if backend:
            rendered = render_to_string(
                "tests.components.returns_content", {"content": content}
            )
            assert isinstance(rendered, SafeString)
        else:
            rendered = render_component(lambda: content, context={})
        assert rendered == expected


# --- template lookup that should fall through, and lookup that should not ---


@pytest.mark.parametrize(
    "name",
    [
        "../base.html",
        "./base.html",
        "admin/base.html",
        ".hidden",
        "tests..components.home",
        "tests.components.",
        "tests.components.home ",
        "tests.1x.home",
        "",
    ],
)
def test_names_that_are_not_dotted_paths_do_not_exist(name):
    # Most names reaching this engine are file paths meant for the next
    # one. "../base.html" used to reach import_module and raise TypeError,
    # which stops Django from ever asking that next engine.
    from django.template import engines

    with pytest.raises(TemplateDoesNotExist):
        engines["django_div"].get_template(name)


def test_a_broken_import_inside_a_component_module_is_not_hidden():
    # The module exists; a dependency it imports does not. Reporting that as
    # a missing template would send the reader after the wrong name.
    with pytest.raises(ModuleNotFoundError, match="a_package_that_is_not_installed"):
        get_template("tests.broken_components.home")


def test_a_missing_parent_package_is_still_a_missing_template():
    with pytest.raises(TemplateDoesNotExist):
        get_template("no_such_package.components.home")
    with pytest.raises(TemplateDoesNotExist):
        get_template("tests.no_such_package.components.home")


# --- what a component may return and ask for ---------------------------------


def test_component_returning_none_renders_nothing():
    assert render_to_string("tests.components.returns_nothing") == ""


def test_required_positional_only_parameter_is_named_in_the_error():
    with pytest.raises(TypeError, match=r"needs_a_positional\(\).*'title'"):
        render_to_string("tests.components.needs_a_positional", {"title": "x"})


@pytest.mark.parametrize("name", ["bystander.html", "bystander.txt", "bystander.xml"])
def test_file_names_do_not_import_a_module(name, tmp_path, monkeypatch):
    from django.template import engines

    (tmp_path / "bystander.py").write_text("raise RuntimeError('imported')")
    monkeypatch.syspath_prepend(tmp_path)
    with pytest.raises(TemplateDoesNotExist):
        engines["django_div"].get_template(name)


def test_component_receives_the_csrf_token(request_):
    from django_div import Input
    from django_div.django import DjangoDivTemplates, Template

    backend = DjangoDivTemplates(
        {"NAME": "bare", "DIRS": [], "APP_DIRS": False, "OPTIONS": {}}
    )
    template = Template(lambda csrf_token: Input(value=csrf_token), backend)
    rendered = template.render({}, request_)
    assert request_.META["CSRF_COOKIE"]
    assert 'value=""' not in rendered and "NOTPROVIDED" not in rendered
    assert template.render({"csrf_token": "mine"}, request_) == (
        '<input value="mine" />'
    )


@pytest.mark.parametrize(
    "result",
    [
        lambda: [P("a"), "<b>"],
        lambda: (item for item in (P("a"), None, "<b>")),
    ],
)
def test_component_returning_siblings(result):
    assert render_component(lambda: result(), context={}) == "<p>a</p>&lt;b&gt;"


def test_async_component_is_refused():
    async def page():
        return P("a")

    with pytest.raises(TypeError, match=r"page\(\) is async"):
        render_component(page, context={})


def test_lazy_attributes_dump_to_json():
    from django.utils.translation import override

    from django_div import Tag

    tree = Div(
        P(title=gettext_lazy("Yes")),
        title=gettext_lazy("Yes"),
        class_=[gettext_lazy("Yes"), "b"],
        style={"content": gettext_lazy("Yes")},
        data_n=1,
    )
    restored = Tag.model_validate_json(tree.model_dump_json())
    assert str(restored) == str(tree)
    assert restored.attrs["data-n"] == 1
    # The tree itself stays lazy, in Python dumps too.
    assert not isinstance(tree.attrs["title"], str)
    assert not isinstance(tree.model_dump()["attrs"]["title"], str)
    with override("de"):
        assert '"title":"Ja"' in tree.model_dump_json()
