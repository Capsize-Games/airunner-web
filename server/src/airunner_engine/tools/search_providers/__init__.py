"""Search provider exports used by internet tools.

Concrete providers are resolved on attribute access rather than at
import. Eagerly importing them meant that reaching the *base class* —
``from ...base_provider import BaseSearchProvider`` — pulled in
DuckDuckGo's SDK through this module, so anything downstream of the
base class failed to import wherever that optional dependency was
absent. In CI that took out the fastsearch tests, and through them the
whole test run, since pytest aborts on a collection error.

An optional backend's absence should surface when something asks for
that backend, not when something asks for the interface it implements.
``DuckDuckGoProvider`` still raises ``ImportError`` if requested
without its SDK, and the message names the missing distribution.
"""

from typing import TYPE_CHECKING, Any

from airunner_engine.tools.search_providers.base_provider import (
    BaseSearchProvider,
)

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from airunner_engine.tools.search_providers.arxiv_provider import (
        ArxivProvider,
    )
    from airunner_engine.tools.search_providers.duckduckgo_provider import (
        DuckDuckGoProvider,
    )

_LAZY_PROVIDERS = {
    "ArxivProvider": (
        "airunner_engine.tools.search_providers.arxiv_provider"
    ),
    "DuckDuckGoProvider": (
        "airunner_engine.tools.search_providers.duckduckgo_provider"
    ),
}


def __getattr__(name: str) -> Any:
    """Import a concrete provider the first time it is asked for."""
    module_path = _LAZY_PROVIDERS.get(name)
    if module_path is None:
        raise AttributeError(
            f"module {__name__!r} has no attribute {name!r}"
        )
    import importlib

    return getattr(importlib.import_module(module_path), name)


def __dir__() -> list[str]:
    """List the lazy providers alongside the eager exports."""
    return sorted({*globals(), *_LAZY_PROVIDERS})


__all__ = [
    "BaseSearchProvider",
    "ArxivProvider",
    "DuckDuckGoProvider",
]
