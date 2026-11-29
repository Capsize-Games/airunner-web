"""PII masking feature flag.

The framework default is off (opt-in).  A project turns it on
through its own settings overlay, and a deployment can override
either way with ``AIRUNNER_PII_MASKING_ENABLED``.

Reading the flag only from ``os.environ`` was the bug this module now
avoids: the project overlay writes into the settings store and never
into the process environment, so the overlay had no effect and masking
stayed off in a deployment that believed it was on.  Nothing failed
visibly — prompt text simply reached the provider unmasked.

An explicit environment variable wins over the project's value, which
inverts the store's usual "project overlay last" precedence on purpose:
the overlay is the project's default, while the env var is an
operator's deliberate decision about a specific deployment.

The flag is read per call rather than frozen at import, so the value
does not depend on whether this module happened to be imported before
or after settings resolution.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

ENV_VAR = "AIRUNNER_PII_MASKING_ENABLED"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_FALSY = frozenset({"0", "false", "no", "off"})


def _env_override() -> bool | None:
    """Return the env var's boolean value, or ``None`` if unset/unclear."""
    raw = os.environ.get(ENV_VAR)
    if raw is None:
        return None
    value = raw.strip().lower()
    if value in _TRUTHY:
        return True
    if value in _FALSY:
        return False
    logger.warning(
        "Ignoring unrecognised %s value; falling back to settings", ENV_VAR
    )
    return None


def _settings_value() -> bool:
    """Return the flag from the settings store (default → project)."""
    try:
        from airunner_engine.conf import settings

        return bool(getattr(settings, ENV_VAR, False))
    except Exception:
        # Settings are unavailable in some standalone import paths
        # (tooling, migrations).  Masking off is the framework default.
        return False


def pii_masking_enabled() -> bool:
    """Return whether PII is masked before text leaves for a provider."""
    override = _env_override()
    if override is not None:
        return override
    return _settings_value()


def log_masking_state() -> None:
    """Log whether masking is active, so a silent regression is visible.

    State only — never any masked or unmasked content.
    """
    if pii_masking_enabled():
        logger.info("PII masking is ENABLED for LLM egress")
    else:
        logger.warning(
            "PII masking is DISABLED — prompt text reaches the model "
            "provider unmasked (set %s=1 to enable)",
            ENV_VAR,
        )


__all__ = ["pii_masking_enabled", "log_masking_state", "ENV_VAR"]
