@_default:
	just --list

@bootstrap:
	uv sync

@build:
	uv build

@bump *ARGS:
	uv tool run bumpver update --allow-dirty {{ ARGS }}

@bump-dry *ARGS:
	just bump --dry {{ ARGS }}

# refresh the MDN browser-compat-data snapshot the tests check against
@compat *ARGS:
	uv run python scripts/gen_compat.py {{ ARGS }}

@docs:
	uv run zensical serve

@docs-build:
	uv run zensical build --clean --strict
	uv run python scripts/gen_llms.py site

@example:
	uv run --with rich --with typer python examples/example.py

# install the prek git hooks so lint runs on commit
@install-hooks:
	uv run prek install

@lint:
	uv run prek run --all-files

@lock:
	uv lock

# bump the CalVer version, relock, test, and push the tag; CI publishes to PyPI
release *ARGS:
	#!/usr/bin/env bash
	set -euo pipefail
	just lint
	just bump {{ ARGS }}
	just lock
	version="$(grep -m1 '^current_version' pyproject.toml | cut -d'"' -f2)"
	# After the bump, because the changelog check reads the new version, and
	# before the push, because a tag that fails in CI is public and unpublished.
	if ! just test; then
		echo "tests failed on $version: nothing was pushed." >&2
		echo "undo the bump with: git tag -d $version && git reset --hard HEAD~1" >&2
		exit 1
	fi
	git add uv.lock
	git commit --amend --no-edit
	git tag -d "$version"
	git tag -a "$version" -m "$version"
	git push --follow-tags

# lint without prek, straight through ruff
@ruff:
	-uv run ruff check --fix
	-uv run ruff format

# regenerate the type stub after changing the public API
@stub:
	uv run python scripts/gen_stub.py

@test *ARGS:
	uv run pytest {{ ARGS }}

# type-check a caller's use of the public API against the stub
@typecheck:
	uv run --with 'mypy==2.5.0' mypy --strict tests/typing_usage.py

@update-hooks:
	uv run prek auto-update
