"""A component module that cannot be imported, for the Django backend tests.

It stands for a real one with a dependency that is not installed: the module
is there, and an import inside it is what fails.
"""

import a_package_that_is_not_installed  # noqa: F401  # ty: ignore[import-not-found]


def home():
    return "unreachable"
