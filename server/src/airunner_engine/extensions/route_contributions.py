"""Route specs and guards contributed by extensions.

The engine's route table holds engine routes only. Products and other
extensions contribute their own, so ``server_routes_specs.py`` never
names a product module. See ``plans/repo-separation.md`` phase 1.
"""

from __future__ import annotations

import logging

from airunner_engine.extensions.loader import get_loader

logger = logging.getLogger(__name__)


def route_specs() -> list[tuple]:
    """Return every route spec contributed by loaded extensions.

    Order follows extension load order, which follows the order of the
    ``EXTENSIONS`` setting, so a deployment controls which of two
    overlapping prefixes is registered first.
    """
    specs: list[tuple] = []
    for config in get_loader().load().values():
        try:
            specs.extend(config.route_specs())
        except Exception:
            logger.error(
                "Extension %s failed to supply route specs; its "
                "endpoints will not be served.",
                config.name,
                exc_info=True,
            )
    return specs


def rpc_modules() -> list[str]:
    """Return every RPC-handler module contributed by loaded
    extensions, deduplicated. Importing each one registers its
    ``@_rpc_register``-decorated handlers as a side effect.
    """
    modules: list[str] = []
    for config in get_loader().load().values():
        try:
            for path in config.rpc_modules():
                if path not in modules:
                    modules.append(path)
        except Exception:
            logger.error(
                "Extension %s failed to supply RPC modules; its "
                "handlers will not be registered.",
                config.name,
                exc_info=True,
            )
    return modules


def register_route_guards() -> None:
    """Run every extension's guard registration."""
    for config in get_loader().load().values():
        try:
            config.register_route_guards()
        except Exception:
            # A guard that fails to register is a security-relevant
            # failure, not a cosmetic one — never swallow it silently.
            logger.error(
                "Extension %s failed to register its route guards.",
                config.name,
                exc_info=True,
            )


__all__ = ["route_specs", "rpc_modules", "register_route_guards"]
