"""An installed extension whose import fails."""

import a_module_that_is_not_installed  # noqa: F401  # ty: ignore[unresolved-import]


def register(registry) -> None:
    raise AssertionError("never reached")
