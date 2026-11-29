"""Tool hooks for :class:`ExtensionConfig`."""

from __future__ import annotations

from typing import Any


class ToolHooksMixin:
    """Tool registration, classification and defaulting contributed
    by an extension.

    An extension whose tools already register through the framework's
    decorator-based ToolRegistry (``@tool(...)``) needs only
    ``tool_modules`` — the registration happens as an import side
    effect. The other three hooks are for engine call sites that used
    to hardcode a specific product's tool names or defaulting logic
    (plan phase 1).
    """

    def tool_modules(self) -> list[str]:
        """Return dotted tool modules to eagerly (re)import.

        A ``@tool`` decorator only registers a tool when its module is
        actually imported — see the eager-import note at the bottom of
        ``tool_registry.py`` for why this must happen unconditionally
        rather than only on the registry's lazy-reload path.
        """
        return []

    def tool_category_overrides(self) -> dict[str, str]:
        """Return tool-name -> :class:`ToolCategory` value overrides.

        Consulted after the engine's own built-in lookup, so an
        extension can classify tool names the engine has never heard
        of (e.g. its own code-execution proxy tools) without the
        engine naming them.
        """
        return {}

    def code_mode_tool_names(self) -> frozenset[str]:
        """Return tool names whose result is itself a finished step.

        Such a tool's success must not force-stop a workflow (more
        calls often follow) and its output should relay directly to
        the user rather than being relevance-gated as search fodder.
        Named after the first extension that needed this distinction;
        any extension with tools shaped the same way can use it.
        """
        return frozenset()

    def tool_mutation_class(self, name: str) -> str | None:
        """Classify one of this extension's tool names by mutation
        shape, for the generic fallback-message logic.

        Return ``"read_only"``, ``"mutating"``, or ``"command"``
        (neither — e.g. a shell runner), or None when this extension
        does not define *name*.
        """
        return None

    def inject_missing_tool_kwarg(
        self,
        kwargs: dict[str, Any],
        accepted_kwargs: frozenset[str],
        accepts_var_kwargs: bool,
        sig: Any,
        agent: Any,
    ) -> None:
        """Fill in a kwarg a tool call omitted, using extension logic.

        Mutates ``kwargs`` in place. A no-op by default; only an
        extension whose tools have this kind of ergonomic default
        (e.g. inferring an argument from the caller's single
        registered project) needs to override it.
        """
