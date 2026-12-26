"""An installed extension whose import fails."""

import a_module_that_is_not_installed  # ty: ignore[unresolved-import]


def register(registry) -> None:
    a_module_that_is_not_installed.register(registry)  # never reached
