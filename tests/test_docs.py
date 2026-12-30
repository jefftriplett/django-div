"""Repository facts the docs state, checked against their real source.

The docs make claims about packaging, tooling, and CI that live outside the
library. Each one is cheap to check, so drift fails here rather than being
found by a reader.
"""

import pathlib
import re
import tomllib

ROOT = pathlib.Path(__file__).parent.parent


def read(name):
    return (ROOT / name).read_text()


def test_documented_versions_match_pyproject():
    """The supported Python and Django versions track the classifiers."""
    project = tomllib.loads(read("pyproject.toml"))["project"]
    floor = project["requires-python"].lstrip(">=")

    def versions(prefix):
        return [
            c.removeprefix(prefix)
            for c in project["classifiers"]
            if re.fullmatch(re.escape(prefix) + r"\d+\.\d+", c)
        ]

    pythons = versions("Programming Language :: Python :: ")
    djangos = versions("Framework :: Django :: ")
    assert pythons[0] == floor
    claim = (
        f"supports Python {pythons[0]} through {pythons[-1]}"
        f", including the free-threaded\nbuilds"
        f", and Django {', '.join(djangos[:-1])}, and {djangos[-1]}."
    )
    for name in ("docs/index.md", "README.md"):
        assert claim in read(name), name


def test_documented_just_recipes_match_the_justfile():
    """Every recipe is in the contributing table, and the table invents none."""
    # A recipe is a line-initial name, with or without just's @ quiet prefix.
    recipes = set(
        re.findall(r"^@?([a-z][\w-]*)[^:\n]*:", read("justfile"), re.MULTILINE)
    )
    recipes.discard("_default")
    page = read("docs/contributing.md")
    documented = set(re.findall(r"`just ([\w-]+)`", page))
    assert recipes - documented == set(), "undocumented recipes"
    assert documented - recipes == set(), "documented recipes that do not exist"


def test_documented_ci_python_versions_match_the_workflow():
    workflow = read(".github/workflows/test.yml")
    matrix = re.search(r"python-version: \[(.+?)\]", workflow)
    assert matrix is not None
    page = read("docs/contributing.md")
    for version in re.findall(r'"([\d.t]+)"', matrix[1]):
        assert version in page, version


def test_documented_extras_match_pyproject():
    metadata = tomllib.loads(read("pyproject.toml"))
    extras = set(metadata["project"]["optional-dependencies"])
    for name in ("docs/index.md", "README.md"):
        page = read(name)
        for extra in extras:
            assert f"django-div[{extra}]" in page, f"{name}: {extra}"


def read_changelog_versions():
    """Version headings in CHANGELOG.md, newest first, as (version, date)."""
    body = read("CHANGELOG.md")
    return re.findall(r"^## (\d+\.\d+\.\d+) - (\d{4}-\d{2}-\d{2})$", body, re.MULTILINE)


def test_changelog_covers_the_current_version():
    """A bump without a changelog entry fails before the release publishes."""
    metadata = tomllib.loads(read("pyproject.toml"))
    version = metadata["project"]["version"]
    assert version in [v for v, _ in read_changelog_versions()], version


def test_changelog_keeps_an_unreleased_section():
    assert "\n## Unreleased\n" in read("CHANGELOG.md")


def test_changelog_versions_are_newest_first():
    versions = [
        tuple(int(part) for part in v.split(".")) for v, _ in read_changelog_versions()
    ]
    assert versions == sorted(versions, reverse=True)


def test_every_page_is_in_the_nav_and_in_llms_txt():
    """llms.txt lists only the pages its sections name, so none may be missed."""
    project = tomllib.loads(read("zensical.toml"))["project"]
    pages = sorted(path.name for path in (ROOT / "docs").glob("*.md"))

    def nav_pages(entries):
        for entry in entries:
            for value in entry.values():
                if isinstance(value, list):
                    yield from nav_pages(value)
                else:
                    yield value

    sections = project["plugins"]["llmstxt"]["sections"].values()
    listed = [page for entries in sections for entry in entries for page in entry]
    assert sorted(nav_pages(project["nav"])) == pages
    assert sorted(listed) == pages


def test_dependency_groups_stay_readable_by_bumpver():
    """Its TOML parser fails on a list holding both strings and tables."""
    groups = tomllib.loads(read("pyproject.toml"))["dependency-groups"]
    for name, group in groups.items():
        assert all(isinstance(entry, str) for entry in group), name
    assert set(groups["docs"]) <= set(groups["dev"])
