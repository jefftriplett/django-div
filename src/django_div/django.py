"""Django integration: components as templates, plus view helpers.

Register the backend alongside your usual template engines::

    TEMPLATES = [
        {"BACKEND": "django_div.django.DjangoDivTemplates", "OPTIONS": {}},
        {"BACKEND": "django.template.backends.django.DjangoTemplates", ...},
    ]

Then a component is a callable, usually returning an HtmlItem, addressed by its
dotted path, and ordinary Django views render it::

    # myapp/components.py
    def home(title, **context):
        return Div(H1(title), class_="page")

    # myapp/views.py
    def home_view(request):
        return render(request, "myapp.components.home", {"title": "Hi"})

Nothing here is imported by ``django_div`` itself, so Django stays optional.
"""

from __future__ import annotations

import inspect
from functools import lru_cache
from importlib import import_module
from typing import Any

from django.http import HttpResponse
from django.template import TemplateDoesNotExist
from django.template.backends.base import BaseEngine
from django.template.backends.utils import csrf_token_lazy
from django.utils.html import conditional_escape
from django.utils.module_loading import import_string
from django.utils.safestring import mark_safe

from django_div import Fragment, HtmlItem, Raw, is_collection

#: Endings that mean a file. "home.html" is also a dotted path, to ``html``
#: in a module ``home``, and reading it as one would import a stranger.
_FILE_SUFFIXES = (".html", ".txt", ".xml")

__all__ = [
    "Component",
    "DjangoDivTemplates",
    "as_response",
    "csrf_input",
    "render_component",
]

#: A component is any callable that returns something renderable.
Component = Any


def as_response(item: HtmlItem, **kwargs: Any) -> HttpResponse:
    """Render an item straight into an HttpResponse.

    For views that build their own markup and skip the template layer::

        def index(request):
            return as_response(Div(H1("Hi")))
    """
    return HttpResponse(item.render(), **kwargs)


def csrf_input(request: Any) -> Raw:
    """The hidden CSRF field, for use inside a Form(...).

    Django's own token machinery produces the markup, so this stays correct
    if that changes.
    """
    from django.template.context_processors import csrf
    from django.utils.html import format_html

    token = csrf(request)["csrf_token"]
    return Raw(
        content=str(
            format_html(
                '<input type="hidden" name="csrfmiddlewaretoken" value="{}">',
                token,
            )
        )
    )


def _component_parameters(component: Component) -> frozenset[str] | None:
    """Accepted keyword names, or None when the whole context is needed."""
    try:
        signature = inspect.signature(component)
    except (TypeError, ValueError):
        return None
    for name, parameter in signature.parameters.items():
        if (
            parameter.kind is inspect.Parameter.POSITIONAL_ONLY
            and parameter.default is inspect.Parameter.empty
        ):
            # A context is passed by name, so nothing can ever fill this.
            # Said here, naming the component, rather than left to surface
            # as a missing-argument error from inside the call.
            label = getattr(component, "__qualname__", None) or repr(component)
            raise TypeError(
                f"component {label}() requires the positional-only parameter "
                f"{name!r}, which a template context cannot fill; make it an "
                f"ordinary parameter or give it a default"
            )
    if any(
        parameter.kind is inspect.Parameter.VAR_KEYWORD
        for parameter in signature.parameters.values()
    ):
        return None
    return frozenset(
        name
        for name, parameter in signature.parameters.items()
        if parameter.kind
        in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
    )


@lru_cache(maxsize=256)
def _function_parameters(component: Component) -> frozenset[str] | None:
    return _component_parameters(component)


def render_component(component: Component, *, context: dict[str, Any]) -> str:
    """Call a component with the parts of the context it asks for.

    A component declaring ``**kwargs`` receives the whole context; one that
    names its parameters receives only those, so Django's context
    processors can add ``user``, ``perms``, and friends without breaking
    every component signature. Plain returns are escaped; HtmlItem results
    and objects implementing __html__ retain their trusted markup; a list or
    generator renders as siblings; and None renders as nothing, the way a
    None child does.
    """
    # Cache ordinary functions only: callable instances can be unhashable or
    # expose a signature that changes with their state.
    parameters = (
        _function_parameters(component)
        if inspect.isfunction(component)
        else _component_parameters(component)
    )
    accepted = (
        context
        if parameters is None
        else {name: value for name, value in context.items() if name in parameters}
    )

    result = component(**accepted)
    if result is None:
        return ""
    if inspect.isawaitable(result) or inspect.isasyncgen(result):
        if inspect.iscoroutine(result):
            result.close()  # or Python warns that it was never awaited
        label = getattr(component, "__qualname__", None) or repr(component)
        raise TypeError(
            f"component {label}() is async, and templates render synchronously; "
            f"await what it needs in the view and pass that in the context"
        )
    if is_collection(result):
        # Siblings with no wrapper, by the rules children follow.
        result = Fragment(result)
    return (
        result.render() if isinstance(result, HtmlItem) else conditional_escape(result)
    )


class Template:
    """Adapts a component to the template object Django expects back."""

    def __init__(self, component: Component, backend: DjangoDivTemplates) -> None:
        self.component = component
        self.backend = backend
        self.origin = getattr(component, "__module__", "django_div")

    def render(self, context: dict[str, Any] | None = None, request: Any = None) -> str:
        merged = {}
        if request is not None:
            merged["request"] = request
            # Django's own backends supply this one whatever the settings say.
            merged["csrf_token"] = csrf_token_lazy(request)
            for processor in self.backend.context_processors:
                merged.update(processor(request))
        merged.update(context or {})
        return mark_safe(render_component(self.component, context=merged))


class DjangoDivTemplates(BaseEngine):
    """A template backend whose templates are Python callables.

    Template names are dotted paths to a component, so
    ``render(request, "myapp.components.home")`` calls ``home()`` and
    renders what it returns.
    """

    # Where Django's app-dirs machinery would look; unused, since components
    # are addressed by import path rather than by file.
    app_dirname = "components"

    def __init__(self, params: dict[str, Any]) -> None:
        params = params.copy()
        options = params.pop("OPTIONS").copy()
        self.context_processors = [
            import_string(path) for path in options.pop("context_processors", [])
        ]
        if options:
            raise ValueError(f"Unknown options: {', '.join(sorted(options))}")
        super().__init__(params)

    def from_string(self, template_code: str) -> Template:
        raise NotImplementedError(
            "django_div components are Python callables, not template source; "
            "reference one by its dotted path instead"
        )

    def get_template(self, template_name: str) -> Template:
        # Django asks every engine in turn, so most names that arrive here
        # are file paths meant for another one ("admin/base.html",
        # "../base.html"). Anything that is not a dotted path of identifiers
        # is answered without an import: import_module would read a leading
        # dot as a relative import and raise TypeError, which is not the
        # exception that sends Django on to the next engine.
        # A bare file name ("home.html") is spelled like a dotted path, so it
        # is told apart by its suffix.
        parts = template_name.split(".")
        is_file = template_name.endswith(_FILE_SUFFIXES)
        if is_file or len(parts) < 2 or not all(part.isidentifier() for part in parts):
            raise TemplateDoesNotExist(template_name, backend=self)
        module_path, attribute = ".".join(parts[:-1]), parts[-1]
        try:
            module = import_module(module_path)
        except ModuleNotFoundError as exc:
            # Only the module the name points at being absent means "no such
            # template". A missing dependency inside that module is a broken
            # component, and reporting it as a wrong template name hides the
            # one line of the traceback that says what to install.
            missing = exc.name or ""
            if module_path != missing and not module_path.startswith(f"{missing}."):
                raise
            raise TemplateDoesNotExist(template_name, backend=self) from exc
        component = getattr(module, attribute, None)
        if not callable(component):
            raise TemplateDoesNotExist(template_name, backend=self)
        return Template(component, self)
