"""Discovery of a deployment's billing provider from settings.

An extension that owns billing registers its provider directly with
:func:`set_billing_provider`.  A deployment that ships its own
implementation without publishing an extension names it in the
``BILLING_PROVIDER`` setting (``AIRUNNER_BILLING_PROVIDER``) instead;
this module resolves that dotted path.

A path that cannot be imported, or that names a module with no
``get_billing_provider()`` factory, falls back rather than breaking
boot — a missing billing module must not stop the server, or a
self-hosted install could not start at all.
"""

from __future__ import annotations

import importlib
import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from airunner_engine.billing.provider import BillingProvider

logger = logging.getLogger(__name__)


def configured_path() -> str:
    """Return the dotted path in the BILLING_PROVIDER setting, if any."""
    from airunner_engine.conf import settings

    return str(settings.get("BILLING_PROVIDER", "") or "").strip()


def resolve_configured_provider() -> "BillingProvider | None":
    """Return the provider named by BILLING_PROVIDER, or ``None``.

    ``None`` means "nothing configured, or configured unusably" — the
    caller then falls back to the unlimited default.
    """
    dotted = configured_path()
    if not dotted:
        return None
    module = _import_configured(dotted)
    if module is None:
        return None
    factory = getattr(module, "get_billing_provider", None)
    if not callable(factory):
        logger.warning(
            "BILLING_PROVIDER %r has no get_billing_provider() factory "
            "— falling back to the unlimited billing provider",
            dotted,
        )
        return None
    return factory()


def _import_configured(dotted: str):
    """Import *dotted*, logging and returning ``None`` on failure."""
    try:
        return importlib.import_module(dotted)
    except ImportError:
        logger.warning(
            "BILLING_PROVIDER %r could not be imported — falling back "
            "to the unlimited billing provider",
            dotted,
        )
        return None


__all__ = [
    "configured_path",
    "resolve_configured_provider",
]
