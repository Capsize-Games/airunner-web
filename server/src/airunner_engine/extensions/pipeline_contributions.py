"""Per-turn context and pipeline metadata contributed by extensions.

The engine's prompt builder and pipeline-admin routes must not import
a product's models or configuration by literal path. See
``plans/repo-separation.md`` phase 1 (issue #249).
"""

from __future__ import annotations

import logging
from typing import Optional

from airunner_engine.extensions.loader import get_loader

logger = logging.getLogger(__name__)


def newspaper_snapshot() -> Optional[str]:
    """Return the first extension-contributed news snapshot."""
    for config in get_loader().load().values():
        try:
            snapshot = config.newspaper_snapshot()
        except Exception:
            logger.error(
                "Extension %s failed to build a newspaper snapshot.",
                config.name,
                exc_info=True,
            )
            continue
        if snapshot:
            return snapshot
    return None


def productivity_snapshot(
    user_id: int,
    chatbot_id: Optional[int],
    omnipotent: bool,
) -> dict[str, list[str]]:
    """Return the merged task/goal/event/reminder lines for the user.

    Merges every extension's contribution rather than stopping at the
    first, since more than one extension could each track one kind of
    item (e.g. tasks from one, calendar events from another).
    """
    merged: dict[str, list[str]] = {}
    for config in get_loader().load().values():
        try:
            snapshot = config.productivity_snapshot(
                user_id, chatbot_id, omnipotent
            )
        except Exception:
            logger.error(
                "Extension %s failed to build a productivity "
                "snapshot.",
                config.name,
                exc_info=True,
            )
            continue
        for key, lines in (snapshot or {}).items():
            if lines:
                merged.setdefault(key, []).extend(lines)
    return merged


def personal_knowledge_context(
    query: str,
    user_id: Optional[int],
    chatbot_id: Optional[int],
    omnipotent: bool,
) -> Optional[str]:
    """Return the first extension-contributed approved personal context."""
    for config in get_loader().load().values():
        try:
            context = config.personal_knowledge_context(
                query, user_id, chatbot_id, omnipotent
            )
        except Exception:
            logger.exception(
                "Extension %s failed to build personal knowledge context.",
                config.name,
            )
            continue
        if context:
            return context
    return None


def dialogue_prompt_source() -> Optional[str]:
    """Return the first extension-contributed DIALOGUE prompt source."""
    for config in get_loader().load().values():
        try:
            source = config.dialogue_prompt_source()
        except Exception:
            logger.error(
                "Extension %s failed to supply a dialogue prompt "
                "source.",
                config.name,
                exc_info=True,
            )
            continue
        if source:
            return source
    return None


def system_prompt_canaries() -> list[str]:
    """Return every extension's system-prompt canary phrases, merged."""
    canaries: list[str] = []
    for config in get_loader().load().values():
        try:
            canaries.extend(config.system_prompt_canaries())
        except Exception:
            logger.error(
                "Extension %s failed to supply system-prompt "
                "canaries.",
                config.name,
                exc_info=True,
            )
    return canaries


def embedding_provider():
    """Return the first extension-contributed embedding provider."""
    for config in get_loader().load().values():
        try:
            provider = config.embedding_provider()
        except Exception:
            logger.error(
                "Extension %s failed to supply an embedding "
                "provider.",
                config.name,
                exc_info=True,
            )
            continue
        if provider is not None:
            return provider
    return None


def rp_mode_enabled() -> bool:
    """Return True if any loaded extension runs in-character
    roleplay personas rather than a generic assistant."""
    for config in get_loader().load().values():
        try:
            if config.rp_mode_enabled():
                return True
        except Exception:
            logger.error(
                "Extension %s failed to report rp_mode_enabled.",
                config.name,
                exc_info=True,
            )
    return False


def system_bot_topic_change_rule() -> Optional[str]:
    """Return the first extension-contributed system-bot topic-change
    directive."""
    for config in get_loader().load().values():
        try:
            rule = config.system_bot_topic_change_rule()
        except Exception:
            logger.error(
                "Extension %s failed to supply a system-bot "
                "topic-change rule.",
                config.name,
                exc_info=True,
            )
            continue
        if rule:
            return rule
    return None


def system_bot_core_rules() -> Optional[str]:
    """Return the first extension-contributed system-bot core rules."""
    for config in get_loader().load().values():
        try:
            rules = config.system_bot_core_rules()
        except Exception:
            logger.error(
                "Extension %s failed to supply system-bot core rules.",
                config.name,
                exc_info=True,
            )
            continue
        if rules:
            return rules
    return None


def system_bot_style() -> Optional[str]:
    """Return the first extension-contributed system-bot style block."""
    for config in get_loader().load().values():
        try:
            style = config.system_bot_style()
        except Exception:
            logger.error(
                "Extension %s failed to supply a system-bot style "
                "block.",
                config.name,
                exc_info=True,
            )
            continue
        if style:
            return style
    return None


def rp_style(name: str, allow_narrative_text: bool) -> Optional[str]:
    """Return the first extension-contributed in-character RP style."""
    for config in get_loader().load().values():
        try:
            style = config.rp_style(name, allow_narrative_text)
        except Exception:
            logger.error(
                "Extension %s failed to supply an RP style block.",
                config.name,
                exc_info=True,
            )
            continue
        if style:
            return style
    return None


def tool_only_fallback_message(effective_tools: list[str]) -> Optional[str]:
    """Return the first extension-contributed tool-only fallback."""
    for config in get_loader().load().values():
        try:
            message = config.tool_only_fallback_message(effective_tools)
        except Exception:
            logger.error(
                "Extension %s failed to supply a tool-only fallback "
                "message.",
                config.name,
                exc_info=True,
            )
            continue
        if message:
            return message
    return None


__all__ = [
    "newspaper_snapshot",
    "productivity_snapshot",
    "dialogue_prompt_source",
    "tool_only_fallback_message",
    "system_prompt_canaries",
    "embedding_provider",
    "rp_mode_enabled",
    "system_bot_topic_change_rule",
    "system_bot_core_rules",
    "system_bot_style",
    "rp_style",
]
