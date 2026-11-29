"""Tool registration, classification and defaulting contributed by
extensions.

The engine's own tool set — the built-in ``@tool``-decorated functions
and the classification/instruction constants that were previously
hardcoded to one product's tool names — must not name a product. See
``plans/repo-separation.md`` phase 1.
"""

from __future__ import annotations

import logging
from typing import Any

from airunner_engine.extensions.loader import get_loader

logger = logging.getLogger(__name__)


def tool_modules() -> list[str]:
    """Return every tool module contributed by loaded extensions.

    Deduplicates only. The caller (``tool_registry.py``'s reload
    loop) already imports each module inside its own try/except and
    logs+skips a failure, so this does not pre-filter importability.
    """
    modules: list[str] = []
    for config in get_loader().load().values():
        for path in config.tool_modules():
            if path not in modules:
                modules.append(path)
    return modules


def tool_category(name: str) -> str | None:
    """Return the extension-contributed category for a tool name.

    Checked only after the engine's own built-in lookup misses, so an
    extension can classify tool names the engine does not define
    without ever overriding one the engine already knows.
    """
    for config in get_loader().load().values():
        try:
            category = config.tool_category_overrides().get(name)
        except Exception:
            logger.error(
                "Extension %s failed to supply tool category "
                "overrides.",
                config.name,
                exc_info=True,
            )
            continue
        if category is not None:
            return category
    return None


def is_code_mode_tool(name: str) -> bool:
    """Return True when a loaded extension claims *name* as code-mode."""
    for config in get_loader().load().values():
        try:
            if name in config.code_mode_tool_names():
                return True
        except Exception:
            logger.error(
                "Extension %s failed to supply code-mode tool names.",
                config.name,
                exc_info=True,
            )
    return False


def tool_mutation_class(name: str) -> str | None:
    """Return the extension-contributed mutation class for a tool
    name: ``"read_only"``, ``"mutating"``, ``"command"``, or None.
    """
    for config in get_loader().load().values():
        try:
            result = config.tool_mutation_class(name)
        except Exception:
            logger.error(
                "Extension %s failed to classify tool %r by "
                "mutation shape.",
                config.name,
                name,
                exc_info=True,
            )
            continue
        if result is not None:
            return result
    return None


def inject_missing_tool_kwarg(
    kwargs: dict[str, Any],
    accepted_kwargs: frozenset[str],
    accepts_var_kwargs: bool,
    sig: Any,
    agent: Any,
) -> None:
    """Run every extension's kwarg-defaulting hook, in load order.

    Each hook is responsible for checking whether the argument it
    cares about is already present in ``kwargs`` before filling it in
    — mirrors the guard the one hook this was factored out of already
    had, so two extensions defaulting the same argument name cannot
    fight over it.
    """
    for config in get_loader().load().values():
        try:
            config.inject_missing_tool_kwarg(
                kwargs, accepted_kwargs, accepts_var_kwargs, sig, agent
            )
        except Exception:
            logger.error(
                "Extension %s failed while injecting a missing tool "
                "kwarg.",
                config.name,
                exc_info=True,
            )


__all__ = [
    "tool_modules",
    "tool_category",
    "is_code_mode_tool",
    "tool_mutation_class",
    "inject_missing_tool_kwarg",
]
