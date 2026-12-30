# SVG

`django_div.svg` has a class for every element in SVG 2. They take children
and attributes the way the HTML classes do:

```python
from django_div.svg import Circle, LinearGradient, Stop, Svg

Svg(
    LinearGradient(Stop(offset="0", stop_color="red"), id="fade"),
    Circle(cx=12, cy=12, r=10, fill="url(#fade)"),
    viewBox="0 0 24 24",
)
```

Class names keep SVG's capitals and add one at the front, so
`<linearGradient>` is `LinearGradient` and `<tspan>` is `Tspan`. SVG
attribute names are case-sensitive: write `viewBox`, not `viewbox`. An
underscore still becomes a hyphen, so `stop_color` is `stop-color`.

## Names shared with HTML

Five names mean something else in `django_div`: `A`, `Script`, `Style`, and
`Title` are HTML elements there, and `Text` is a run of text. When you need
both, import the module or rename the class:

```python
from django_div import A, svg

A(svg.Svg(svg.Title("Home"), svg.Text("Go", x=0, y=12)), href="/")
```

The rendered tag is the same either way, so an HTML `Title` inside an `Svg`
is not a bug, only harder to read.

## Parsing

Parsing keeps the case of SVG names, on every parser: see
[Inline SVG](parsing.md#inline-svg). A parsed or loaded SVG element is a plain
`Tag`, not one of these classes, and the four shared names give the HTML class.
Search by name, and compare rendered markup rather than objects:

```python
from django_div import from_html

page = from_html('<svg><linearGradient id="fade"></linearGradient></svg>')
page.find("linearGradient")
```

## All SVG elements

These are the 63 elements in the SVG 2 index, also available as
`SVG_ELEMENTS`. Those that SVG 2 dropped, such as `<font>` and `<glyph>`, are
left out. `tag_class()` or `Tag("glyph")` builds one.

| Class | Element |
| --- | --- |
| `A` | `<a>` |
| `Animate` | `<animate>` |
| `AnimateMotion` | `<animateMotion>` |
| `AnimateTransform` | `<animateTransform>` |
| `Circle` | `<circle>` |
| `ClipPath` | `<clipPath>` |
| `Defs` | `<defs>` |
| `Desc` | `<desc>` |
| `Ellipse` | `<ellipse>` |
| `FeBlend` | `<feBlend>` |
| `FeColorMatrix` | `<feColorMatrix>` |
| `FeComponentTransfer` | `<feComponentTransfer>` |
| `FeComposite` | `<feComposite>` |
| `FeConvolveMatrix` | `<feConvolveMatrix>` |
| `FeDiffuseLighting` | `<feDiffuseLighting>` |
| `FeDisplacementMap` | `<feDisplacementMap>` |
| `FeDistantLight` | `<feDistantLight>` |
| `FeDropShadow` | `<feDropShadow>` |
| `FeFlood` | `<feFlood>` |
| `FeFuncA` | `<feFuncA>` |
| `FeFuncB` | `<feFuncB>` |
| `FeFuncG` | `<feFuncG>` |
| `FeFuncR` | `<feFuncR>` |
| `FeGaussianBlur` | `<feGaussianBlur>` |
| `FeImage` | `<feImage>` |
| `FeMerge` | `<feMerge>` |
| `FeMergeNode` | `<feMergeNode>` |
| `FeMorphology` | `<feMorphology>` |
| `FeOffset` | `<feOffset>` |
| `FePointLight` | `<fePointLight>` |
| `FeSpecularLighting` | `<feSpecularLighting>` |
| `FeSpotLight` | `<feSpotLight>` |
| `FeTile` | `<feTile>` |
| `FeTurbulence` | `<feTurbulence>` |
| `Filter` | `<filter>` |
| `ForeignObject` | `<foreignObject>` |
| `G` | `<g>` |
| `Image` | `<image>` |
| `Line` | `<line>` |
| `LinearGradient` | `<linearGradient>` |
| `Marker` | `<marker>` |
| `Mask` | `<mask>` |
| `Metadata` | `<metadata>` |
| `Mpath` | `<mpath>` |
| `Path` | `<path>` |
| `Pattern` | `<pattern>` |
| `Polygon` | `<polygon>` |
| `Polyline` | `<polyline>` |
| `RadialGradient` | `<radialGradient>` |
| `Rect` | `<rect>` |
| `Script` | `<script>` |
| `Set` | `<set>` |
| `Stop` | `<stop>` |
| `Style` | `<style>` |
| `Svg` | `<svg>` |
| `Switch` | `<switch>` |
| `Symbol` | `<symbol>` |
| `Text` | `<text>` |
| `TextPath` | `<textPath>` |
| `Title` | `<title>` |
| `Tspan` | `<tspan>` |
| `Use` | `<use>` |
| `View` | `<view>` |
