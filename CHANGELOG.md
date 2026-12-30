# Changelog

Versions are CalVer, `YYYY.M.N`: an unpadded month, and a micro that starts at
1 for each release within that month. Dates are UTC.

## Unreleased

### Changed

- The source distribution is a pax archive, which PyPI is going to require. It
  used to have GNU tar headers.

## 2026.12.2 - 2026-12-30

### Security

- `<style>`, `<script>`, and other raw text elements are escaped inside an
  `<svg>` or `<math>`, where a browser reads them as markup. With html5lib,
  `<svg><style>&lt;img onerror=...&gt;</style></svg>` parsed and rendered as a
  live tag. lxml and `html.parser` now read character references and CDATA
  sections there too.
- `to_markdown()` escapes text that Markdown would read as markup. Text such
  as `&lt;img onerror=...&gt;` came out as a live tag, which ran if the
  Markdown was rendered with HTML allowed, and `# no` became a heading.

### Added

- `django_div.svg` has a class for each of the 63 elements in SVG 2:
  `from django_div.svg import Svg, Path, LinearGradient`.
  ([#9](https://github.com/jefftriplett/django-div/issues/9))

### Changed

- `contenteditable`, `draggable`, `spellcheck`, and `writingsuggestions`
  render `True` and `False` as `"true"` and `"false"`. Bare `draggable` is not
  draggable, and leaving `spellcheck` out does not turn it off.
- The `parse`, `html5`, and `markdown` extras need beautifulsoup4 4.13 and
  lxml 6.0 or newer. Older ones read some malformed markup differently.
  ([#60](https://github.com/jefftriplett/django-div/issues/60))
- An `async` component raises a `TypeError`. It used to render the coroutine's
  `repr()`.
- `DjangoDivTemplates` leaves names ending in `.html`, `.txt`, or `.xml` to
  the other engines. `render(request, "home.html")` used to import a
  top-level module named `home`, and fail if that import did. A component
  can no longer be named `html`, `txt`, or `xml`.
- The lint hooks type-check the project with ty.
- `llms.txt`, `llms-full.txt`, and the Markdown copy of each page come from
  Zensical's `llmstxt` plugin instead of `scripts/gen_llms.py`. `llms.txt`
  now has sections and a description for every page, links between the
  Markdown pages work, and notes and warnings keep their labels. A page's
  Markdown is at `building/index.md`; `building.md` still works.
- Read the Docs builds with the Zensical version in `uv.lock`.

### Fixed

- `parse()` keeps the case of SVG element and attribute names inside an `<svg>`
  (`viewBox`, `linearGradient`) on every parser, as html5lib already did. HTML
  outside the `<svg>` and inside `<foreignObject>` is untouched.
  ([#46](https://github.com/jefftriplett/django-div/issues/46))
- A `<script>` holding `<!--` and then `<script`, with no `-->` after them,
  raises on render. A browser ignores the closing tag of such a script and
  reads the rest of the page as code.
- `parse()` keeps what follows `<wbr>`, `<source>`, `<track>`, and `<embed>`.
  lxml nests it inside them, and rendering dropped it: `super<wbr>long` lost
  its second half.
- `_` can be passed as an attribute name, for hyperscript.
  ([#51](https://github.com/jefftriplett/django-div/issues/51))
- `style` mappings leave custom properties such as `--brand_color` as written.
  ([#52](https://github.com/jefftriplett/django-div/issues/52))
- Lazy translations in attributes can be dumped to JSON.
  ([#53](https://github.com/jefftriplett/django-div/issues/53))
- Rendering a void element that was given children after it was built raises
  instead of dropping them. ([#54](https://github.com/jefftriplett/django-div/issues/54))
- `iframe`, `noembed`, `noframes`, and `xmp` are raw text elements, and are no
  longer escaped once more on every round trip.
  ([#56](https://github.com/jefftriplett/django-div/issues/56))
- A `pre` or `textarea` that starts with a newline keeps it in a browser, and
  `parse()` ignores the one HTML says to ignore.
  ([#57](https://github.com/jefftriplett/django-div/issues/57))
- `parse()` replaces a NUL in a tag name, which `html.parser` lets through.
  ([#58](https://github.com/jefftriplett/django-div/issues/58))
- `to_markdown()` has no depth limit.
  ([#59](https://github.com/jefftriplett/django-div/issues/59))
- `to_markdown()` moves spaces out of `**bold **`, keeps headings on one line,
  keeps a `<br>` in a `<pre>`, and writes a `<menu>` as a list.
  ([#55](https://github.com/jefftriplett/django-div/issues/55))
- `to_markdown()` no longer drops the text around a `<code>` in a `<pre>`, a
  list placed directly in another, or `<dl>` groups wrapped in a `<div>`.
- A component can name `csrf_token` as a parameter, or read it from its
  context, without a context processor being configured.
- A component that returns a list or a generator renders its items. It used
  to render their `repr()`, as did dict views passed as children.
- The type stub accepts `Raw(content=...)`, `Text(content=...)`,
  `Comment(content=...)`, and `Doctype()`, which used to require `type`, and
  elements as the first child of a class made by `tag_class()`.

## 2026.12.1 - 2026-12-07

### Security

- A `Comment` whose content held an odd run of hyphens, such as `--->`,
  rendered with `-->` intact, so the comment ended there and the rest of the
  content became live markup. Every hyphen followed by another now gets a
  space after it, whatever the length of the run.
  ([#22](https://github.com/jefftriplett/django-div/issues/22))
- Tag names are checked like attribute names. `Tag()`, `tag_class()`, and
  loading a dump raise on a name that could not be written back as one
  (`"p><script>"`, `"div onclick=x"`), and rendering checks again. The new
  `TAG_NAME_RE` is the rule. ([#23](https://github.com/jefftriplett/django-div/issues/23))

### Changed

- Loading a dump never goes through a constructor. A constructor's keywords
  are always attributes, so `Div(tag="v", attrs="w")` renders both instead
  of being taken for a payload, and `Div(**tree.model_dump())` no longer
  rebuilds a tree: use `Tag.model_validate()`. ([#30](https://github.com/jefftriplett/django-div/issues/30))
- `attrs` renders as it is stored. Names are normalized where they arrive
  as Python keywords (constructors, `with_attrs()`, the search methods) and
  nowhere else, so `tag.attrs["data_x"] = 1` renders `data_x`. ([#24](https://github.com/jefftriplett/django-div/issues/24))
- The leaf classes declare `type` without a default, so it survives
  `model_dump(exclude_defaults=True)`. Constructors still fill it in.
  `HtmlItem()` on its own is refused. ([#30](https://github.com/jefftriplett/django-div/issues/30))
- `to_markdown()` keeps document order inside a list item and renders its
  blocks as blocks: a second paragraph is no longer joined onto the first,
  and text after a nested list comes after it. ([#40](https://github.com/jefftriplett/django-div/issues/40))
- `DjangoDivTemplates` only treats a name as missing when it leads nowhere.
  An `ImportError` raised inside a component's own module now propagates
  instead of becoming `TemplateDoesNotExist`. ([#34](https://github.com/jefftriplett/django-div/issues/34))
- `just release` runs the lint hooks before the bump and the tests after
  it, and pushes nothing if they fail. ([#43](https://github.com/jefftriplett/django-div/issues/43))
- The release workflow no longer restores the uv cache, and both workflows
  check out without persisting credentials. ([#42](https://github.com/jefftriplett/django-div/issues/42))
- `ruff format` leaves Markdown alone, so `just ruff` and the lint hook
  agree. ([#41](https://github.com/jefftriplett/django-div/issues/41))

### Fixed

- `parse()` keeps underscores in attribute names; `data_foo` used to come
  back as `data-foo`. ([#24](https://github.com/jefftriplett/django-div/issues/24))
- `parse()` treats only HTML whitespace as blank. A non-breaking space
  between or inside elements is content and is kept. The new
  `HTML_WHITESPACE` is the set. ([#25](https://github.com/jefftriplett/django-div/issues/25))
- `parse()` keeps one space for an element holding only spaces, so
  `a<span> </span>b` no longer joins its words. ([#26](https://github.com/jefftriplett/django-div/issues/26))
- `parse()` judges `<html>`, `<head>`, and `<body>` one at a time, from real
  start tags. A mention in a comment, script, or text, or a custom element
  like `<body-x>`, no longer brings back the wrappers a parser invented.
  ([#27](https://github.com/jefftriplett/django-div/issues/27))
- `parse()` drops attribute names that cannot be rendered, rather than
  return a tree that raises on `str()`. ([#28](https://github.com/jefftriplett/django-div/issues/28))
- Under `html.parser`, processing instructions, CDATA sections, and
  declarations are comments, as they are under lxml and html5lib, instead
  of text on the page. ([#29](https://github.com/jefftriplett/django-div/issues/29))
- A dump loads back whichever defaults it leaves out. A payload with no
  `attrs` key was read as HTML attributes named `tag` and `children`.
  ([#30](https://github.com/jefftriplett/django-div/issues/30))
- `JsonLd` and `render_json_ld()` raise on `NaN` and the infinities, as
  `JsonScript` already did, instead of writing invalid JSON. ([#31](https://github.com/jefftriplett/django-div/issues/31))
- A model field declared as `Tag` or `HtmlItem` dumps the whole tree and
  validates back to the original element classes. ([#32](https://github.com/jefftriplett/django-div/issues/32))
- Loading refuses a child with an unknown `type` and children on a void
  element, both of which used to vanish on render. ([#33](https://github.com/jefftriplett/django-div/issues/33))
- `DjangoDivTemplates.get_template()` raises `TemplateDoesNotExist`, not
  `TypeError`, for names such as `../base.html`, and no longer tries to
  import a name that is not a dotted path. ([#35](https://github.com/jefftriplett/django-div/issues/35))
- A component returning `None` renders as an empty string, and one with a
  required positional-only parameter raises a `TypeError` naming it.
  ([#36](https://github.com/jefftriplett/django-div/issues/36))
- `to_markdown()` renders consecutive inline children of a container as one
  paragraph rather than one per node, and a `<br>` among them as a hard
  break. ([#37](https://github.com/jefftriplett/django-div/issues/37), [#40](https://github.com/jefftriplett/django-div/issues/40))
- `to_markdown()` counts from 1 when an `<ol start>` is not a number.
  ([#38](https://github.com/jefftriplett/django-div/issues/38))
- `to_markdown()` escapes link text, destinations, and titles where they
  would end early. ([#39](https://github.com/jefftriplett/django-div/issues/39))
- `to_markdown()` indents code blocks, quotes, and further paragraphs under
  their list item instead of falling back to HTML. ([#40](https://github.com/jefftriplett/django-div/issues/40))
- `scripts/gen_llms.py` imports `tomllib` directly. ([#44](https://github.com/jefftriplett/django-div/issues/44))

## 2026.10.1 - 2026-10-13

### Changed

- CI tests every supported Python on Django 6.1, and every supported Django
  (5.2, 6.0, 6.1) on Python 3.12. Python 3.15 jobs use the final release and
  lxml's published wheels instead of building lxml from source.
  ([#21](https://github.com/jefftriplett/django-div/pull/21))
- The README and docs list the supported Python and Django versions.
  ([#21](https://github.com/jefftriplett/django-div/pull/21))
- The home page drops the link list that duplicated the four cards, and
  moves the `llms.txt` section below the content sections.
- The API reference documents `warn_element()`, notes that
  `render_attrs()`, `render_class()`, `render_style()`, and
  `iter_children()` are internals absent from `__all__` and the type stub,
  and names the `Template` adapter in `django_div.django`.

## 2026.9.5 - 2026-09-17

### Added

- `LLMs.txt` and `LLMs-full.txt` project URLs, so PyPI links to the
  `llms.txt` and `llms-full.txt` files the docs build publishes.
  ([#20](https://github.com/jefftriplett/django-div/pull/20))

## 2026.9.4 - 2026-09-11

### Added

- Four experimental elements MDN's browser-compat-data now tracks: `camera`,
  `install`, `microphone`, and `usermedia`. 138 elements now, up from 134.
  All four raise `ExperimentalElementWarning` when built, like `geolocation`
  and `model`, and none has an MDN page yet, so their docstrings carry no
  link.
- An Open Graph metadata recipe in the cookbook, grouping the `og:` meta
  elements in a function that returns a `Fragment`.

### Changed

- The browser-compat-data snapshot moves from 8.0.12 to 8.1.1, which also
  adds `containertiming`, `containertimingignore`, `elementtiming`,
  `manifest`, and `manifestId` to the attribute tables.

## 2026.9.3 - 2026-09-09

### Added

- Search methods accept tag predicates while preserving exact attribute
  matching. `HtmlItem.transform(visitor)` copies trees for bottom-up node
  replacement, removal, and unwrapping, including fragments and deep trees.
  ([#18](https://github.com/jefftriplett/django-div/issues/18))

- `Tag.with_attrs(**attrs)` returns a shallow copy with normalized attribute
  replacements, independent attribute and child containers, and the original
  subclass preserved. ([#17](https://github.com/jefftriplett/django-div/issues/17))
- `JsonScript(data, **attrs)` embeds browser-readable JSON with script-safe
  escaping, nested Pydantic model support, and null preservation. ([#16](https://github.com/jefftriplett/django-div/issues/16))

### Fixed

- Boolean `aria-*` attributes render explicit `"true"` / `"false"` values;
  `None` still omits them. Other attributes retain their existing behavior.
  ([#14](https://github.com/jefftriplett/django-div/issues/14))
- Plain-string Django component returns are now escaped. Components that
  intentionally return HTML strings must use `Raw` or explicitly trusted
  markup; element and `__html__` results remain supported.
  ([#15](https://github.com/jefftriplett/django-div/issues/15))

## 2026.9.2 - 2026-09-05

### Fixed

- Custom tag and fragment renderers can call `super().__str__()` without
  infinite recursion, including when nested inside other containers.
  ([#11](https://github.com/jefftriplett/django-div/issues/11))
- Iterator-valued class attributes remain available across class helpers,
  repeated rendering, and copies; constructor values also serialize as lists.
  ([#12](https://github.com/jefftriplett/django-div/issues/12))
- Explicit template context takes precedence over context processors, while
  later processors still override earlier ones.
  ([#13](https://github.com/jefftriplett/django-div/issues/13))

## 2026.9.1 - 2026-09-05

### Added

- `Fragment(*items)` groups siblings without a wrapping element, with shared
  rendering, traversal, searches, text extraction, Markdown support, and JSON
  round trips. Works as a Django component result and with `as_response()`.
- `Tag.classes` and `Tag.has_class(name)` expose class tokens consistently
  across string, iterable, and mapping attributes. Attribute searches retain
  exact equality.
- `Tag.get_text(separator="", strip=False)` and the same method on fragments
  join text nodes, optionally trimming each and dropping empty nodes.

### Fixed

- Calling a void element to append children now raises instead of silently
  dropping them during rendering.
- Markdown code fences recognize language classes supplied as iterables or
  conditional mappings.
- Component context filtering excludes positional-only and variadic positional
  parameter names.

### Performance

- Partition Markdown list children in one pass without comparing subtrees.
- Cache keyword signature metadata for up to 256 ordinary function components;
  callable instances remain uncached and no rendered output is cached.

### Changed

- The attribute tests now walk every attribute name MDN tracks, for SVG as
  well as HTML, rather than the 30 global ones. That pins the "Reserved
  words" table in the docs to the real list: seven names collide with a
  Python keyword (`as`, `async`, `class`, `for`, `from`, `in`, `is`), and a
  snapshot refresh fails if that stops being true in either direction.

## 2026.8.3 - 2026-08-22

### Added

- The 20 elements MDN's browser-compat-data tracks that were missing: 18
  deprecated (`acronym`, `big`, `center`, `dir`, `fencedframe`, `font`,
  `frame`, `frameset`, `marquee`, `nobr`, `noembed`, `noframes`, `plaintext`,
  `rb`, `rtc`, `strike`, `tt`, `xmp`) and 2 experimental (`geolocation`,
  `model`). 134 elements now, up from 114.
- `DeprecatedElementWarning` and `ExperimentalElementWarning`, raised when
  markup is authored -- never when it is parsed or deserialized, so reading a
  legacy document stays quiet. `DeprecatedElementWarning` subclasses
  `DeprecationWarning`, so Python's stock filters already hide it in
  application code and surface it under pytest and `python -W`.
  `ExperimentalElementWarning` is filtered out on import; the filter is
  appended, so `-W` and any `filterwarnings` call still reach it.
- `DEPRECATED_ELEMENTS` and `EXPERIMENTAL_ELEMENTS`, for finding these
  elements by grep rather than by warning.
- `JsonLd(data, **attrs)`, a `Script` holding any Pydantic model, dict, or
  list as JSON-LD. Models are dumped by alias, since `@context` and `@type`
  can only be declared as aliases, and with `None` dropped. `None` fields drop out, since a JSON-LD null is not a value.
  The JSON is escaped per `JSON_LD_ESCAPES` so no string in it can end the
  script element or open an HTML comment: a `<script>` is raw text, so a
  description containing `</script>` would otherwise close the tag early and
  leave the rest of the payload on the page as live markup.
- `render_json_ld(data)` and `as_json(value)`, the serializer and the
  `json.dumps(..., default=...)` hook behind them, which reach nested models
  too.

### Changed

- `param` moved into `DEPRECATED_ELEMENTS`, so `Param(...)` now warns. It was
  already documented as obsolete; MDN marks it deprecated too.
- `frame` is a void element, so `Frame()` renders `<frame />`.

## 2026.8.2 - 2026-08-14

### Changed

- The license is now BSD 3-Clause, the same one Django uses. Releases up to and
  including 2026.8.1 went out under MIT.

### Fixed

- The `LICENSE` file now ships inside the wheel and the sdist. `license-files`
  was missing, so 2026.8.1 carries the license expression in its metadata but
  not the license text.

## 2026.8.1 - 2026-08-14

The first release on PyPI.

### Added

- `Tag`, `Text`, `Raw`, `Comment`, and `Doctype`, all Pydantic models, plus a
  generated class for every one of the 114 elements in the HTML living
  standard.
- Escaping by default for text children and attribute values, with `Raw` and
  the `__html__` protocol as the ways to pass trusted markup through.
- Enforced element categories: void elements refuse children, raw text
  elements skip escaping, and `pre` keeps its whitespace.
- `parse()` and `from_html()` over BeautifulSoup, with `find()`, `find_all()`,
  `iter_find()`, and `walk()` on the resulting tree.
- JSON round trips through `model_dump()` and `model_validate()`, which
  restore the original element classes.
- `django_div.markdown`, with `to_markdown()` needing no dependency and
  `from_markdown()` reading through markdown-it-py.
- `django_div.django`: a template backend that treats components as templates,
  `as_response()`, and `csrf_input()`.
- Publishing through PyPI Trusted Publishing, with no API token.
