"""The SVG elements, as classes that work like the HTML ones.

    >>> from django_div.svg import Circle, Svg
    >>> print(Svg(Circle(cx=12, cy=12, r=10), viewBox="0 0 24 24"))
    <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"></circle></svg>

They live here rather than in ``django_div`` because five of the names are
taken there: ``A``, ``Script``, ``Style``, and ``Title`` are HTML elements, and
``Text`` is a run of text. For the same reason they are not in
``TAG_CLASSES``, so parsing or loading a tree gives a plain ``Tag`` for an SVG
element, or the HTML class for one of the four shared names. It renders the
same.
"""

from __future__ import annotations

from django_div import _element_class

__all__ = [
    "SVG_ELEMENTS",
    # Generated element classes are appended at the bottom of this module.
]

#: Every element SVG 2 indexes, filters and animation included, which other
#: specifications define. What SVG 1.1 had and SVG 2 dropped is left out:
#: tag_class() builds one if a document needs it.
SVG_ELEMENTS = frozenset(
    {
        "a",
        "animate",
        "animateMotion",
        "animateTransform",
        "circle",
        "clipPath",
        "defs",
        "desc",
        "ellipse",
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
        "filter",
        "foreignObject",
        "g",
        "image",
        "line",
        "linearGradient",
        "marker",
        "mask",
        "metadata",
        "mpath",
        "path",
        "pattern",
        "polygon",
        "polyline",
        "radialGradient",
        "rect",
        "script",
        "set",
        "stop",
        "style",
        "svg",
        "switch",
        "symbol",
        "text",
        "textPath",
        "title",
        "tspan",
        "use",
        "view",
    }
)

for _tag in sorted(SVG_ELEMENTS):
    # Only the first letter changes: linearGradient is LinearGradient.
    _cls = _element_class(_tag, _tag[0].upper() + _tag[1:], __name__)
    _cls.__doc__ = (
        f"The SVG <{_tag}> element.\n\n"
        f"https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Element/{_tag}"
    )
    globals()[_cls.__name__] = _cls
    __all__.append(_cls.__name__)

del _tag, _cls
