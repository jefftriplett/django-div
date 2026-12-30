# Building HTML

Every HTML element has a class, named after the tag with a capital letter:
`Div`, `P`, `H1`, `Textarea`. The set covers all 138 elements MDN tracks --
the 113 current ones in the
[WHATWG living standard](https://html.spec.whatwg.org/multipage/indices.html#elements-3)
plus 19 deprecated and 6 experimental, which warn when you build one --
each documented on [MDN](https://developer.mozilla.org/en-US/docs/Web/HTML/Element).
Children are positional arguments, attributes are keyword arguments.

```python
from django_div import A, Div, H1, P

Div(
    H1("Welcome"),
    P("A paragraph with ", A("a link", href="/docs"), "."),
    class_="page",
)
```

```html
<div class="page"><h1>Welcome</h1><p>A paragraph with <a href="/docs">a link</a>.</p></div>
```

Rendering happens on `str()`, so `print(tag)`, f-strings, and
`"".join(...)` all work directly.

## Attributes

Python spellings are translated to HTML ones: a trailing underscore is
dropped, and remaining underscores become hyphens. A lone `_`, which
hyperscript uses, is left alone.

| Python | HTML |
| --- | --- |
| `class_="card"` | `class="card"` |
| `for_="email"` | `for="email"` |
| `data_test_id="hero"` | `data-test-id="hero"` |
| `aria_label="Close"` | `aria-label="Close"` |
| `hx_get="/rows"` | `hx-get="/rows"` |
| `http_equiv="refresh"` | `http-equiv="refresh"` |

### Reserved words

The trailing underscore also covers every Python keyword. Add one underscore
to the end of the keyword, and the rule removes it again on render.

| Python | HTML | Where it applies |
| --- | --- | --- |
| `class_` | `class` | every element |
| `for_` | `for` | `<label>`, `<output>` |
| `as_` | `as` | `<link>` |
| `async_` | `async` | `<script>` |
| `is_` | `is` | custom elements |
| `in_` | `in` | SVG filters |
| `from_` | `from` | SVG `<animate>` |

Soft keywords need no underscore. Python accepts `type`, `match`, and `case`
as argument names, so write `Input(type="checkbox")` directly.

An attribute name that is not a Python identifier cannot be a keyword
argument. Pass a dictionary instead, and the name goes through unchanged:

```python
Div(**{"hx-on:click": "alert(1)", "@click": "open = true"})
```

There is no exception table. The rule above derives every attribute name on
its own, and the seven rows above are the complete list: `tests/test_attributes.py`
checks them against every attribute name MDN tracks, for HTML and SVG both.

### Boolean attributes

For most attributes, `True` renders the attribute bare.
`False` and `None` drop it entirely, which
means you can pass a flag straight through.

```python
Input(type="checkbox", checked=is_selected, disabled=False)
```

```html
<input type="checkbox" checked />
```

ARIA attributes use explicit string values: `aria_expanded=False` renders
`aria-expanded="false"`, and `aria_pressed=True` renders
`aria-pressed="true"`. `None` still omits the attribute. This applies to
both Python spellings and literal `aria-*` keys.

`contenteditable`, `draggable`, `spellcheck`, and `writingsuggestions` do the
same, because HTML gives them the values `true` and `false` rather than making
them boolean attributes: `spellcheck=False` renders `spellcheck="false"`.

### `class` and `style` take structures

`class` accepts a string, any iterable, or a mapping of name to condition:

```python
Div(class_="btn")                            # class="btn"
Div(class_=["btn", "btn-primary"])           # class="btn btn-primary"
Div(class_={"btn": True, "is-active": False})  # class="btn"
```

`style` accepts a string or a mapping, with property names normalized the
same way as attributes. Custom properties (`--brand_color`) are left as written:

```python
Div(style={"color": "red", "font_size": "2rem"})
```

```html
<div style="color: red; font-size: 2rem"></div>
```

## Children

Anything that isn't already an element is converted to escaped text.

```python
P("a < b")        # <p>a &lt; b</p>
P(42)             # <p>42</p>
```

### Conditionals

`None` and `False` children are dropped, so `and`/`or` expressions work
inline without a temporary variable.

```python
Div(
    H1(title),
    user and P(f"Signed in as {user.name}"),
    error or None,
)
```

### Collections flatten

Lists, tuples, sets, ranges, dict views, and any iterator are flattened, so
comprehensions and generators splat in without unpacking.

```python
Ul(Li(item) for item in items)
Div([Span("a"), Span("b")])
```

!!! note "Why a whitelist and not `Iterable`"

    Strings are iterable, and so are Django's lazy translation proxies.
    Flattening everything iterable would turn `Div(gettext_lazy("Hi"))` into
    one text node per character. `is_collection()` names the types that
    actually mean "a group of children".

### Building in stages

Calling a tag returns a **copy** with the extra children appended, leaving
the original untouched. That makes a configured element reusable as a
prototype.

```python
card = Div(class_="card")

card(H1("First"))     # <div class="card"><h1>First</h1></div>
card(H1("Second"))    # <div class="card"><h1>Second</h1></div>
card                  # <div class="card"></div>
```

Use `with_attrs()` to derive a variant with replacement attributes:

```python
base = Button("Save", class_="btn", title="Save changes")
primary = base.with_attrs(class_="btn primary", disabled=True, title=None)
# <button class="btn primary" disabled>Save</button>
```

The original stays unchanged. Names normalize just as in constructors
(`class_` → `class`, `data_id` → `data-id`). Supplied values replace existing
ones, including the entire class value; unspecified attributes remain.
`None` omits an attribute when rendered. `False` follows the normal boolean
rules, so `aria_expanded=False` still renders `aria-expanded="false"`.

The copy keeps its subclass and has an independent attribute dictionary and
child list. Existing child objects and nested attribute values are shared,
matching the shallow-copy behavior of calling a tag.

## Escaping

Text children and attribute values are escaped. This is not opt-in, so
untrusted content is safe by default.

```python
Div("<script>alert(1)</script>")
# <div>&lt;script&gt;alert(1)&lt;/script&gt;</div>

Div(title='he said "hi"')
# <div title="he said &quot;hi&quot;"></div>
```

To emit markup you have already vetted, wrap it in `Raw`:

```python
from django_div import Raw

Div(Raw(content="<b>bold</b>"))   # <div><b>bold</b></div>
```

!!! danger "Raw is a loaded gun"

    `Raw` bypasses escaping completely. Never build one from user input.

Anything implementing the `__html__` protocol (a Django `SafeString`, a
`markupsafe.Markup`, a rendered form) is trusted and passes through
unescaped, so interop with other libraries needs no special handling.

### Comments

`Comment` renders an HTML comment. A comment is not an escaping context, so
its content is not HTML-escaped. Instead the three comment-syntax rules are
neutralized on render, because each one would otherwise let content escape
the comment:

```python
Comment(content="note")    # <!--note-->
Comment(content="a--b")    # <!--a- -b-->
Comment(content="a--->b")  # <!--a- - ->b-->
Comment(content=">boom")   # <!-- >boom-->
Comment(content="x-")      # <!--x- -->
```

- `--` inside a comment would end it early, so it becomes `- -`. Every
  hyphen followed by another gets a space after it, so a run of any length
  is broken up, not just an even one.
- HTML5 reads `<!-->` and `<!--->` as *complete* comments, so a leading `>`
  or `->` would leave the rest of the content parsing as live markup. For
  untrusted content, that is script execution. A space is padded in front.
- A trailing `-` would produce the invalid `<!--x--->`; a space is padded.

The padding is the whole defense: unlike a `<script>` break-out, a space
changes nothing about what a comment means, so there is no reason to raise.
Content that hits a rule comes back slightly altered on a round trip;
ordinary comments are untouched.

## Element categories

Three groups of elements behave differently, and django-div enforces the
difference rather than leaving it to you.

### Void elements

`br`, `img`, `input`, `hr`, and friends self-close and cannot have children.
Passing children raises instead of silently dropping them, and so does
rendering one whose `children` list was changed afterwards.

```python
Br()                          # <br />
Img(src="a.png", alt="A cat") # <img src="a.png" alt="A cat" />

Br("text")
# ValueError: <br> is a void element and cannot have children
```

### Raw text elements

`script` and `style` hold code, not text, so their content is **not**
escaped. Neither is that of `iframe`, `noembed`, `noframes`, and `xmp`, where a
browser shows `&lt;` as it is written. Escaping it would change what the code means: `if (a < b)` is not
`if (a &lt; b)`.

```python
Script("if (a < b) { go() }")   # <script>if (a < b) { go() }</script>
Style("a > b { color: red }")   # <style>a > b { color: red }</style>
```

Content containing the element's own closing tag would break out of the element, and for
a `<script>`, the rest would run as markup. django-div refuses rather than
mangling it:

```python
str(Script("</script><script>alert(1)</script>"))
# ValueError: <script> content cannot contain '</script'; it would end the element
```

A script can also fail to close. After `<!--` and then `<script`, with no
`-->` to follow, a browser reads the closing tag as more script, and the rest
of the page with it. That is refused too. In a JavaScript string, write
`<\!--`, which means the same thing:

```python
str(Script("var a = '<!--<script>'"))     # ValueError
str(Script(r"var a = '<\!--<script>'"))   # renders
```

Inside an `<svg>` or `<math>`, a browser reads these elements as ordinary
markup. Their content is escaped there, and it means the same code:

```python
from django_div.svg import Svg

Svg(Style("a > b { fill: red }"))
# <svg><style>a &gt; b { fill: red }</style></svg>
```

!!! warning "Interpolating into a script"

    Never build a `Script` from untrusted input. The closing-tag check stops
    the most obvious break-out, not every JavaScript injection. To pass data
    to the browser, render it as JSON into a `data-` attribute or a
    `<script type="application/json">` block instead.

### Preformatted elements

`pre` and `textarea` have significant whitespace. This only affects parsing (see
[Parsing HTML](parsing.md)), since building preserves exactly what you
pass. A browser skips one newline right after the start tag, so content that
begins with one is rendered with another in front of it.

## Elements not in the list

`Tag` takes the name as its first argument, and handles anything, including
custom elements and web components:

```python
from django_div import Tag

Tag("my-widget", "hi", data_state="ready")
# <my-widget data-state="ready">hi</my-widget>
```

To get a reusable class instead, use `tag_class()`. It registers the result,
so parsing will produce that class too:

```python
from django_div import tag_class

MyWidget = tag_class("my-widget")
MyWidget("hi", data_state="ready")
```
