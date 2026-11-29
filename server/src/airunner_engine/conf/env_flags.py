"""Tri-state feature flags: env override, settings, default.

Resolution order (the ``AIRUNNER_SIGNUP_MODE`` pattern):

1. The process environment — a deployment's explicit choice always
   wins, so a hosted deployment can re-enable what a project overlay
   turned off.
2. The settings store — framework defaults from
   ``default_settings`` overlaid by the active project's
   ``conf/settings.py``, so a product can ship a different default
   without framework code naming the product.
3. The caller's *default* when neither layer sets the flag.

``LazySettings`` applies the project overlay *after* environment
variables in its own store, which is why these helpers read the
environment directly instead of trusting the store alone.

Offline master gate (PKG S3 / EGRESS F-flags): an explicit
``AIRUNNER_OFFLINE_MODE=1`` forces every egress flag in
:data:`OFFLINE_GATED_FLAGS` off and makes
:data:`is_offline_mode` true for the service-consent, fetch, and
product-routing layers built on this module. Unlike the
airunnerdesktop/services copy (offline unless ``=0``), the engine
default is online: a hosted deployment with the gate unset keeps
byte-for-byte current behaviour, and only an explicit on-value
engages the Local Node posture.
"""

from __future__ import annotations

import os

_TRUE = frozenset({"1", "true", "yes", "on"})
_FALSE = frozenset({"0", "false", "no", "off"})

#: Env-flag names the offline master gate forces off. Each entry
#: is an egress surface catalogued in EGRESS_INVENTORY §9: the
#: catalog beacon and pricing fetches (F-1) and GeoIP (F-6). The
#: per-service consent keys (F-3/F-5/F-10) live in
#: ``downloads.policy`` and consult :func:`is_offline_mode` there.
OFFLINE_GATED_FLAGS = frozenset(
    {
        "AIRUNNER_CATALOG_SYNC_ENABLED",
        "AIRUNNER_PRICING_FETCH_ENABLED",
        "AIRUNNER_GEOIP_ENABLED",
    }
)

_HF_OFFLINE_ENVS = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")


def _parse_bool(value: object) -> bool | None:
    """Return the boolean *value* names, or ``None`` if unusable."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in _TRUE:
            return True
        if lowered in _FALSE:
            return False
    return None


def _settings_value(name: str) -> object:
    """Return one settings-store value, or ``None`` when absent.

    A flag read must never crash the pricing/auth/catalog paths
    that consult it: a settings layer that cannot be imported or
    resolved degrades to the caller's default instead.
    """
    try:
        from airunner_engine.conf import settings

        return settings.get(name)
    except (ImportError, OSError, RuntimeError, ValueError):
        return None


def is_offline_mode() -> bool:
    """Return whether the offline master gate is engaged.

    Off by default (hosted parity): only an explicit on-value for
    ``AIRUNNER_OFFLINE_MODE`` in the environment or the settings
    overlay engages the gate. Engaging it also exports the
    Hugging Face offline envs (F-4) so library loaders that never
    consult this module still resolve local files only.
    """
    parsed = _parse_bool(os.environ.get("AIRUNNER_OFFLINE_MODE"))
    if parsed is None:
        parsed = _parse_bool(
            _settings_value("AIRUNNER_OFFLINE_MODE")
        )
    offline = parsed is True
    if offline:
        for name in _HF_OFFLINE_ENVS:
            os.environ.setdefault(name, "1")
    return offline


def flag_enabled(name: str, default: bool) -> bool:
    """Return whether boolean flag *name* is enabled.

    A gated egress flag is hard-off while the offline master gate
    is engaged, whatever the env, overlay, or *default* says.
    """
    if name in OFFLINE_GATED_FLAGS and is_offline_mode():
        return False
    parsed = _parse_bool(os.environ.get(name))
    if parsed is not None:
        return parsed
    parsed = _parse_bool(_settings_value(name))
    return default if parsed is None else parsed


def string_setting(name: str, default: str) -> str:
    """Return string setting *name* under the same resolution."""
    env_value = (os.environ.get(name) or "").strip()
    if env_value:
        return env_value
    stored = _settings_value(name)
    if isinstance(stored, str) and stored.strip():
        return stored.strip()
    return default


__all__ = [
    "OFFLINE_GATED_FLAGS",
    "flag_enabled",
    "is_offline_mode",
    "string_setting",
]
