"""Prompt / pipeline hooks for :class:`ExtensionConfig`."""

from __future__ import annotations

from typing import Optional


class PipelineHooksMixin:
    """Per-turn context and pipeline display metadata contributed by
    an extension.

    Replaces literal product-path imports from the engine's prompt
    builder and pipeline-admin routes (plan phase 1, issue #249).
    """

    def newspaper_snapshot(self) -> Optional[str]:
        """Return a compact current-events snapshot for per-turn
        context, or None when this extension has no such source."""
        return None

    def productivity_snapshot(
        self,
        user_id: int,
        chatbot_id: Optional[int],
        omnipotent: bool,
    ) -> Optional[dict[str, list[str]]]:
        """Return task/goal/event/reminder lines for per-turn context.

        Return keys among ``tasks``, ``goals``, ``events``,
        ``reminders`` (any subset); None when this extension tracks
        none of these for the user.
        """
        return None

    def personal_knowledge_context(
        self,
        query: str,
        user_id: Optional[int],
        chatbot_id: Optional[int],
        omnipotent: bool,
    ) -> Optional[str]:
        """Return approved external personal knowledge for one query.

        This is a read-through context hook, not a second memory store. An
        extension owns the transport and must enforce its own privacy boundary;
        the engine only calls it for the system assistant's omnipotent path.
        """
        return None

    def dialogue_prompt_source(self) -> Optional[str]:
        """Return a display path for where the DIALOGUE stage's
        prompt actually lives, shown in the pipeline-admin UI."""
        return None

    def tool_only_fallback_message(
        self, effective_tools: list[str]
    ) -> Optional[str]:
        """Return a fallback reply for a tool-only completion.

        Called when the model's final turn only invoked tools and
        produced no reply text, before the engine's generic fallback
        text. Return None to defer to the engine default.
        """
        return None

    def system_prompt_canaries(self) -> list[str]:
        """Return distinctive substrings from this extension's own
        system prompt content, for output-leak detection.

        These are "canary" phrases: if one ever appears verbatim in a
        model's output, the system prompt has leaked. Only an
        extension that writes its own system prompt text can supply
        them — the engine has no product-specific prompt content to
        scan for.
        """
        return []

    def embedding_provider(self):
        """Return this extension's embedding provider singleton.

        Must satisfy the duck-typed interface ``pgvector_store.py``
        expects (``embed_documents``/``embed_query``); None when this
        extension supplies no embedding provider.
        """
        return None

    def rp_mode_enabled(self) -> bool:
        """Return True when this extension's chatbots are in-character
        roleplay personas rather than a generic assistant.

        Drives the identity-disclosure split in ``identity_parts.py``
        (RP bots deflect identity questions in character; a plain
        assistant does not) and the richer ``CHARACTER_IDENTITY_TEMPLATE``
        block. False by default: a deployment with no such extension
        gets the generic assistant identity.
        """
        return False

    def system_bot_topic_change_rule(self) -> Optional[str]:
        """Return the system bot's topic-change compliance directive,
        or None when this extension has no system bot of its own."""
        return None

    def system_bot_core_rules(self) -> Optional[str]:
        """Return the system bot's core behavioral rules, or None."""
        return None

    def system_bot_style(self) -> Optional[str]:
        """Return the system bot's full style block (core rules plus
        voice and few-shot examples), or None."""
        return None

    def rp_style(
        self, name: str, allow_narrative_text: bool
    ) -> Optional[str]:
        """Return this extension's in-character RP style block for a
        chatbot named *name*, or None to use the engine default."""
        return None
