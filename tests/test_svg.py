"""Parsing inline SVG keeps the case SVG defines, on every parser backend.

lxml and html.parser fold every name to lowercase, but SVG names are
case-sensitive: a browser ignores ``viewbox`` and drops an unknown
``lineargradient`` element with its subtree. html5lib applies the HTML
standard's two tables of SVG names already; the other two have to agree.
"""

import pytest

from django_div import from_html

BACKENDS = ["lxml", "html5lib", "html.parser"]

ISSUE_EXPECTED = (
    '<svg viewBox="0 0 1 1">'
    '<linearGradient gradientUnits="x"><stop></stop></linearGradient>'
    "</svg>"
)

ISSUE_SOURCE = (
    '<svg viewBox="0 0 1 1">'
    '<linearGradient gradientUnits="x"><stop/></linearGradient>'
    "</svg>"
)

# The standard's "adjust SVG attributes" table, in SVG's spelling. Written out
# rather than imported, so the library's own copy is checked against another.
SVG_ATTRIBUTES = [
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
]

# The standard's table of SVG element names that are not all lowercase.
SVG_ELEMENTS = [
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
]


def test_default_parser_renders_the_issue_snippet():
    assert str(from_html(ISSUE_SOURCE)) == ISSUE_EXPECTED


@pytest.mark.parametrize("parser", BACKENDS)
@pytest.mark.parametrize("name", SVG_ATTRIBUTES)
def test_every_svg_attribute_name_round_trips(parser, name):
    source = f'<svg><g {name}="1"></g></svg>'
    tree = from_html(source, parser=parser)
    assert str(tree) == source
    assert tree.find("g").attrs == {name: "1"}


@pytest.mark.parametrize("parser", BACKENDS)
@pytest.mark.parametrize("name", SVG_ELEMENTS)
def test_every_svg_element_name_round_trips(parser, name):
    source = f"<svg><{name}></{name}></svg>"
    tree = from_html(source, parser=parser)
    assert str(tree) == source
    assert tree.find(name) is not None


@pytest.mark.parametrize("parser", BACKENDS)
def test_html_inside_desc_is_untouched(parser):
    source = '<svg><desc><p viewBox="1">x</p></desc></svg>'
    expected = '<svg><desc><p viewbox="1">x</p></desc></svg>'
    assert str(from_html(source, parser=parser)) == expected


@pytest.mark.parametrize("parser", BACKENDS)
def test_html_inside_foreign_object_is_untouched(parser):
    source = (
        '<svg viewBox="0 0 1 1"><foreignObject width="1">'
        '<div viewBox="1"><linearGradient gradientUnits="x">x</linearGradient></div>'
        '</foreignObject><clipPath clipPathUnits="userSpaceOnUse"></clipPath></svg>'
    )
    expected = (
        '<svg viewBox="0 0 1 1"><foreignObject width="1">'
        '<div viewbox="1"><lineargradient gradientunits="x">x</lineargradient></div>'
        '</foreignObject><clipPath clipPathUnits="userSpaceOnUse"></clipPath></svg>'
    )
    assert str(from_html(source, parser=parser)) == expected


@pytest.mark.parametrize("parser", BACKENDS)
def test_html_outside_svg_is_untouched(parser):
    source = (
        '<div viewBox="0 0 1 1"><linearGradient gradientUnits="x"></linearGradient>'
        '<svg viewBox="0 0 1 1"></svg><span viewBox="1"></span></div>'
    )
    expected = (
        '<div viewbox="0 0 1 1"><lineargradient gradientunits="x"></lineargradient>'
        '<svg viewBox="0 0 1 1"></svg><span viewbox="1"></span></div>'
    )
    assert str(from_html(source, parser=parser)) == expected


@pytest.mark.parametrize("parser", BACKENDS)
def test_issue_snippet_renders_identically(parser):
    assert str(from_html(ISSUE_SOURCE, parser=parser)) == ISSUE_EXPECTED


@pytest.mark.parametrize("parser", BACKENDS)
def test_names_outside_the_tables_are_not_invented(parser):
    source = '<svg><fooBar bazQux="1"></fooBar></svg>'
    expected = '<svg><foobar bazqux="1"></foobar></svg>'
    assert str(from_html(source, parser=parser)) == expected


@pytest.mark.parametrize("parser", BACKENDS)
def test_parsed_tree_is_searchable_by_svg_spelling(parser):
    page = from_html(ISSUE_SOURCE, parser=parser)
    assert page.find("linearGradient").attrs == {"gradientUnits": "x"}
    assert page.find("lineargradient") is None


@pytest.mark.parametrize("parser", BACKENDS)
def test_svg_inside_foreign_object_adjusts_again(parser):
    source = '<svg><foreignObject><svg viewBox="0 0 1 1"></svg></foreignObject></svg>'
    assert str(from_html(source, parser=parser)) == source
